"""Exercise user-visible acceptance and keyboard behavior in the existing browser."""
import unittest
from urllib.parse import urlencode, urlsplit, urlunsplit

from check_chemistry import Browser


class Viewer(unittest.TestCase):
    def setUp(self):
        self.browser = Browser(9333)
        self.addCleanup(self.browser.close)
        self.original_url = self.browser.url
        self.original_draft = self.browser.evaluate('document.querySelector("input").value')
        self.assertEqual("false", self.browser.evaluate(
            'document.querySelector("#structure").getAttribute("aria-busy")'),
            "Wait for ongoing molecular work to finish")
        self.browser.call("Page.enable")
        self.browser.call("Page.setLifecycleEventsEnabled", {"enabled": True})
        self.addCleanup(self.restore_page)

    def load(self, url):
        receive = self.browser.receive
        loaded = set()

        def observe():
            message = receive()
            if message.get("method") == "Page.lifecycleEvent" and message["params"]["name"] == "load":
                loaded.add(message["params"]["loaderId"])
            return message

        self.browser.receive = observe
        try:
            result = self.browser.call("Page.navigate", {"url": url})
            self.assertNotIn("errorText", result)
            if result.get("loaderId"):
                while result["loaderId"] not in loaded:
                    self.browser.receive()
            self.wait_idle()
        finally:
            self.browser.receive = receive

    def wait_idle(self):
        self.browser.evaluate('''new Promise((resolve,reject)=>{
          const end=Date.now()+35000;
          function poll(){
            if(document.querySelector('#structure')?.getAttribute('aria-busy')==='false')return resolve(true);
            if(Date.now()>end)return reject(new Error('Viewer did not finish rendering'));
            setTimeout(poll,25);
          }
          poll();
        })''')

    def open_molecule(self, smiles, view):
        original = urlsplit(self.original_url)
        self.load(urlunsplit((original.scheme, original.netloc, original.path,
                              urlencode({"smiles": smiles, "view": view}), "")))
        self.assertEqual("", self.browser.evaluate('document.querySelector("#status").textContent'))
        self.assertFalse(self.browser.evaluate('document.querySelector("#structure").hidden'))

    def type_smiles(self, smiles):
        self.browser.evaluate('document.querySelector("input").focus();document.querySelector("input").select();void 0')
        self.browser.call("Input.insertText", {"text": smiles})

    def press(self, key, code, modifiers=0):
        for phase in ["keyDown", "keyUp"]:
            params = {"type": phase, "key": key, "code": code, "modifiers": modifiers}
            if key == "Enter":
                params.update(windowsVirtualKeyCode=13, text="\r")
            elif key == "Escape":
                params["windowsVirtualKeyCode"] = 27
            self.browser.call("Input.dispatchKeyEvent", params)

    def restore_page(self):
        self.load(self.original_url)
        if self.browser.evaluate('document.querySelector("input").value') != self.original_draft:
            self.type_smiles(self.original_draft)

    def test_invalid_2d_smiles_preserves_the_committed_structure(self):
        self.open_molecule("CCO", "2d")
        before_url = self.browser.evaluate("location.href")
        before_image = self.browser.evaluate('document.querySelector("#canvas").toDataURL()')
        self.type_smiles("C1")
        self.press("Enter", "Enter")
        self.wait_idle()
        self.assertEqual("C1", self.browser.evaluate('document.querySelector("input").value'))
        self.assertEqual("true", self.browser.evaluate('document.querySelector("input").getAttribute("aria-invalid")'))
        self.assertTrue(self.browser.evaluate('document.querySelector("#status").textContent'))
        self.assertEqual(before_url, self.browser.evaluate("location.href"))
        self.assertEqual(before_image, self.browser.evaluate('document.querySelector("#canvas").toDataURL()'))

    def test_2d_reading_accepts_charged_smiles(self):
        for smiles in ["[Na+]", "[NH4+].[Cl-]"]:
            with self.subTest(smiles=smiles):
                self.open_molecule(smiles, "2d")
                self.assertEqual(smiles, self.browser.evaluate('document.querySelector("input").value'))

    def test_only_plain_escape_clears_atom_selection(self):
        self.open_molecule("CCO", "3d")
        styles = 'document.querySelector("#viewer-3d canvas")._3dmol_viewer.getModel().selectedAtoms({}).map(a=>a.style)'
        baseline_styles = self.browser.evaluate(styles)
        self.browser.evaluate('document.querySelector("#viewer-3d").focus();void 0')
        self.press("]", "BracketRight")
        selected = self.browser.evaluate('(()=>{const i=document.querySelector("input");return [i.selectionStart,i.selectionEnd]})()')
        self.assertLess(selected[0], selected[1])
        selected_styles = self.browser.evaluate(styles)
        self.assertNotEqual(baseline_styles, selected_styles)
        for modifier in [1, 2, 4, 8]:
            with self.subTest(modifier=modifier):
                self.browser.evaluate('document.body.dataset.qaEscape="pending";document.addEventListener("keydown",e=>document.body.dataset.qaEscape=String(e.defaultPrevented),{once:true});void 0')
                self.press("Escape", "Escape", modifier)
                self.assertEqual("false", self.browser.evaluate('document.body.dataset.qaEscape'))
                self.assertEqual(selected, self.browser.evaluate('(()=>{const i=document.querySelector("input");return [i.selectionStart,i.selectionEnd]})()'))
                self.assertEqual(selected_styles, self.browser.evaluate(styles))
        self.press("Escape", "Escape")
        cleared = self.browser.evaluate('(()=>{const i=document.querySelector("input");return [i.selectionStart,i.selectionEnd]})()')
        self.assertEqual(cleared[0], cleared[1])
        self.assertEqual(baseline_styles, self.browser.evaluate(styles))
