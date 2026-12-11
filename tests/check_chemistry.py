#!/usr/bin/env python3
"""Check the real browser worker against RDKit; keep the existing browser open."""
import argparse
import base64
import json
import os
from pathlib import Path
import socket
import struct
import sys
import urllib.parse
import urllib.request
import uuid

from rdkit import Chem

CANCEL_KEY_PREFIX = "kemukleChemistryCheck_"

FIXTURES = [
    "COc1cccc(OC)c1-c1ccccc1P1CC[Si](C)(C)CC1",
    "CCO", "c1ccccc1", "N[C@@H](C)C(=O)O", "F[C@](Cl)(Br)I",
    "[H]OC([2H])(Cl)Br", "[13CH3:42][C@@H:5](O)F", "[NH4+].[Cl-]",
    "C%99CCCCC%99", "[1H]OC", "F/C=C/F", "F/C=C\\F", "c1ncc[nH]1",
    "[H][H]", "O", "[Na+]",
]


class Browser:
    def __init__(self, port):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
            pages = json.load(response)
        page = next((p for p in pages if p["type"] == "page" and urllib.parse.urlsplit(p["url"]).path.endswith("/show.html")), None)
        if page is None:
            raise RuntimeError("Open show.html over HTTP in the browser before running this check")
        self.url = page["url"]
        endpoint = urllib.parse.urlsplit(page["webSocketDebuggerUrl"])
        self.connection = socket.create_connection((endpoint.hostname, endpoint.port), timeout=120)
        key = base64.b64encode(os.urandom(16)).decode()
        self.connection.sendall((f"GET {endpoint.path} HTTP/1.1\r\nHost: {endpoint.netloc}\r\n"
                                 "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                                 f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        response = b""
        while not response.endswith(b"\r\n\r\n"):
            response += self.read(1)
        if not response.startswith(b"HTTP/1.1 101 "):
            raise RuntimeError("Browser debug connection failed: " + response.decode())
        self.sequence = 0

    def read(self, count):
        data = b""
        while len(data) < count:
            chunk = self.connection.recv(count - len(data))
            if not chunk:
                raise EOFError("Browser debug connection closed")
            data += chunk
        return data

    def send(self, data, opcode=1):
        mask = os.urandom(4)
        count = len(data)
        header = bytes([0x80 | opcode, 0x80 | count]) if count < 126 else (
            bytes([0x80 | opcode, 254]) + struct.pack("!H", count) if count < 65536
            else bytes([0x80 | opcode, 255]) + struct.pack("!Q", count))
        self.connection.sendall(header + mask + bytes(value ^ mask[index % 4] for index, value in enumerate(data)))

    def receive(self):
        chunks = []
        while True:
            first, second = self.read(2)
            count = second & 127
            if count == 126:
                count = struct.unpack("!H", self.read(2))[0]
            elif count == 127:
                count = struct.unpack("!Q", self.read(8))[0]
            mask = self.read(4) if second & 128 else None
            data = self.read(count)
            if mask:
                data = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
            opcode = first & 15
            if opcode == 8:
                raise EOFError("Browser debug connection closed")
            if opcode == 9:
                self.send(data, opcode=10)
                continue
            if opcode not in (0, 1):
                continue
            chunks.append(data)
            if first & 128:
                return json.loads(b"".join(chunks))

    def call(self, method, params=None):
        self.sequence += 1
        self.send(json.dumps({"id": self.sequence, "method": method, "params": params or {}}).encode())
        while True:
            response = self.receive()
            if response.get("id") != self.sequence:
                continue
            if "error" in response:
                raise RuntimeError(response["error"])
            return response["result"]

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def close(self):
        self.connection.close()


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def verify(item):
    if "error" in item:
        raise AssertionError((item["error"], item.get("details")))
    parser = Chem.SmilesParserParams()
    parser.removeHs = False
    expected = Chem.MolFromSmiles(item["smiles"], parser)
    actual = Chem.MolFromMolBlock(item["molfile"], removeHs=False)
    require(expected is not None and actual is not None, "Independent molecule parsing failed")
    sources = item["atomSources"]
    require(actual.GetNumAtoms() == len(sources), "Serialized atom count changed")
    for index, atom in enumerate(expected.GetAtoms()):
        atom.SetAtomMapNum(index + 1)
    mapped = {}
    for atom, source in zip(actual.GetAtoms(), sources):
        index = source["token"]
        if source["hydrogen"]:
            require(atom.GetAtomicNum() == 1, "A generated H maps to another element")
            atom.SetAtomMapNum(0)
        else:
            require(index not in mapped, "Duplicate source atom")
            original = expected.GetAtomWithIdx(index)
            require((atom.GetAtomicNum(), atom.GetIsotope(), atom.GetFormalCharge()) == (
                original.GetAtomicNum(), original.GetIsotope(), original.GetFormalCharge()), "Source atom identity changed")
            atom.SetAtomMapNum(index + 1)
            mapped[index] = atom
    require(set(mapped) == set(range(expected.GetNumAtoms())), "Source atom missing from model")
    for atom, source in zip(actual.GetAtoms(), sources):
        if source["hydrogen"]:
            require(len(atom.GetNeighbors()) == 1 and atom.GetNeighbors()[0].GetAtomMapNum() == source["token"] + 1, "Generated H maps to the wrong parent")
    # Unspecified input stereocenters may acquire a configuration in a conformer.
    # Keep every specified atom/bond configuration in the independent comparison.
    for index, atom in mapped.items():
        if expected.GetAtomWithIdx(index).GetChiralTag() == Chem.ChiralType.CHI_UNSPECIFIED:
            atom.SetChiralTag(Chem.ChiralType.CHI_UNSPECIFIED)
    for bond in actual.GetBonds():
        a, b = bond.GetBeginAtom().GetAtomMapNum(), bond.GetEndAtom().GetAtomMapNum()
        if a and b:
            original = expected.GetBondBetweenAtoms(a - 1, b - 1)
            require(original is not None, "Source connectivity changed")
            if original.GetStereo() == Chem.BondStereo.STEREONONE:
                bond.SetStereo(Chem.BondStereo.STEREONONE)
    expected_smiles = Chem.MolToSmiles(Chem.RemoveHs(expected))
    actual_smiles = Chem.MolToSmiles(Chem.RemoveHs(actual))
    require(expected_smiles == actual_smiles, (expected_smiles, actual_smiles))
    return {"input": item["smiles"], "expected": expected_smiles, "actual": actual_smiles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9333)
    parser.add_argument("--output", type=Path, help="Save raw worker output and independent comparisons")
    parser.add_argument("--smiles", nargs="+", help="Check only these SMILES instead of the default fixtures")
    args = parser.parse_args()
    browser = Browser(args.port)
    cancel_key = CANCEL_KEY_PREFIX + str(os.getpid()) + "_" + uuid.uuid4().hex
    raw = []
    results = []
    try:
        for smiles in args.smiles or FIXTURES:
            expression = """(async () => {
              const { smiles, cancelKey } = PAYLOAD;
              const result = await new Promise((resolve) => {
                const url = new URL('./show-3d-worker.js', location.href);
                url.hash = cancelKey;
                const worker = new Worker(url, { type: 'module' });
                const finish = (result) => {
                  clearTimeout(timeout);
                  worker.onmessage = null;
                  worker.onerror = null;
                  worker.terminate();
                  delete globalThis[cancelKey];
                  resolve(result);
                };
                const timeout = setTimeout(() => finish({ error: 'timeout', details: 'Worker timed out' }), 35000);
                globalThis[cancelKey] = () => finish({ error: 'cancelled', details: 'Checker interrupted' });
                worker.onmessage = ({ data }) => finish(data);
                worker.onerror = (error) => finish({ error: 'worker-load', details: error.message });
                worker.postMessage(smiles);
              });
              return { smiles, ...result };
            })()""".replace("PAYLOAD", json.dumps({"smiles": smiles, "cancelKey": cancel_key}))
            item = browser.evaluate(expression)
            raw.append(item)
            try:
                result = {"passed": True, **verify(item)}
            except Exception as error:
                result = {"passed": False, "input": smiles, "error": repr(error)}
            results.append(result)
            print(("PASS " if result["passed"] else "FAIL ") + smiles, flush=True)
            if not result["passed"]:
                print(result["error"], flush=True)
    except BaseException:
        browser.connection.settimeout(5)
        try:
            browser.evaluate("globalThis[" + json.dumps(cancel_key) + "]?.()")
        except Exception as cleanup_error:
            print("Could not cancel the checker worker: " + str(cleanup_error), file=sys.stderr)
        raise
    finally:
        browser.close()
        if args.output:
            args.output.write_text(json.dumps({"page": browser.url, "worker_output": raw, "checks": results}, indent=2))
    return 0 if all(result["passed"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
