"""Exercise Ctrl+C cleanup through the real checker and its existing browser."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest
from urllib.parse import urlsplit

from check_chemistry import Browser, CANCEL_KEY_PREFIX


class CheckerCleanup(unittest.TestCase):
    def test_interruption_terminates_worker(self):
        browser = Browser(9333)
        process = None
        cancel_keys = []

        def workers():
            return [target for target in browser.call("Target.getTargets")["targetInfos"]
                    if target["type"] == "worker" and urlsplit(target["url"]).path.endswith("/show-molecule-worker.js")]

        try:
            self.assertEqual([], workers(), "Wait for existing molecular work to finish")
            browser.call("Target.setAutoAttach", {
                "autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True,
            })
            process = subprocess.Popen([
                sys.executable, "-B", str(Path(__file__).with_name("check_chemistry.py")),
                "--port", "9333", "--smiles", "CCOC",
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            owner = CANCEL_KEY_PREFIX + str(process.pid) + "_"

            def owned_workers():
                return [target for target in workers() if urlsplit(target["url"]).fragment.startswith(owner)]

            deadline = time.monotonic() + 8
            while not owned_workers():
                if process.poll() is not None or time.monotonic() > deadline:
                    self.fail("Checker did not start its molecular worker")
                time.sleep(.02)
            # Retain only this run's cancellation handles for teardown if a
            # regression leaves the paused worker behind; never reload the page.
            cancel_keys = [urlsplit(target["url"]).fragment for target in owned_workers()]
            process.send_signal(signal.SIGINT)
            _, stderr = process.communicate(timeout=5)
            self.assertNotEqual(0, process.returncode, stderr)
            deadline = time.monotonic() + 2
            while owned_workers() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertEqual([], owned_workers(), "Interrupted checker left its worker alive")
            self.assertEqual(browser.url, browser.evaluate("location.href"))
        finally:
            try:
                if process is not None and process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate(timeout=5)
            finally:
                try:
                    for key in cancel_keys:
                        browser.evaluate("globalThis[" + json.dumps(key) + "]?.()")
                finally:
                    try:
                        browser.call("Target.setAutoAttach", {
                            "autoAttach": False, "waitForDebuggerOnStart": False, "flatten": True,
                        })
                    finally:
                        browser.close()
