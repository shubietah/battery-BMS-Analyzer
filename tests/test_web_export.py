"""tools/export_web.py: the data the website gets from this app. Run: python -I tests/test_web_export.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import bms_core  # noqa: E402
import export_web  # noqa: E402
import site_patch  # noqa: E402


class WebExport(unittest.TestCase):
    def setUp(self):
        self.d = export_web.export()

    def test_version_and_download(self):
        self.assertEqual(self.d["version"], open(os.path.join(ROOT, "VERSION")).read().strip())
        self.assertTrue(self.d["download"].endswith("/battery-BMS-Analyzer/releases"))

    def test_every_service_chip_exported(self):
        self.assertEqual([c["id"] for c in self.d["service"]], list(bms_core.SVC))

    def test_only_published_defaults(self):
        for c in self.d["service"]:
            if bms_core.SVC[c["id"]].get("needs_keys"):
                self.assertIsNone(c["default_unseal"], c["id"])
                self.assertIsNone(c["default_full"], c["id"])
            else:
                self.assertEqual(c["default_unseal"], "0414 3672", c["id"])
        txt = json.dumps(self.d).upper()
        self.assertNotIn("0123456789ABCDEF", txt)
        self.assertNotIn("FDC3", txt)

    def test_reference_rows_and_makita_once(self):
        fams = [r["family"] for r in self.d["reference"]]
        self.assertTrue(any("bq28z620" in f for f in fams))
        self.assertFalse(any(f.startswith("Makita LXT") for f in fams))
        self.assertIn("Makita XGT", fams)
        self.assertIn("Hilti Nuron", fams)
        self.assertEqual(len(self.d["tool_packs"]), 16)
        self.assertIn("D9 96 A5", self.d["makita"]["steps"])
        self.assertIn("00 00 7F 00", self.d["dyson"]["steps"])

    def test_js_block_and_site_patch(self):
        js = export_web.as_js(self.d)
        self.assertTrue(js.startswith("/*BMS_APP_BEGIN*/") and js.endswith("/*BMS_APP_END*/"))
        self.assertNotIn("</", js)
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(t + "/kb-ref")
            open(t + "/kb-ref/studio-bms.js", "w").write("a\n/*BMS_APP_BEGIN*/ old /*BMS_APP_END*/\nb\n")
            open(t + "/kb-ref/fwstudio.js", "w").write('const V="2612184",X=1;')
            open(t + "/tool_versions.js", "w").write('var V={ecu: "1.2.0",\n bms: "0.0.1"};')
            open(t + "/site_config.js", "w").write('{"tools": [\n  {\n   "id": "bms",\n   "shot": "x",\n   "name": "Battery BMS Analyzer",\n   "ver": "1.2.0",\n   "d": "y"\n  }]}')
            open(t + "/block.js", "w").write(js)
            site_patch.main(t, t + "/block.js", "9.8.7")
            s = open(t + "/kb-ref/studio-bms.js").read()
            self.assertTrue(s.startswith("a\n/*BMS_APP_BEGIN*/") and s.endswith("/*BMS_APP_END*/\nb\n"))
            self.assertIn('bms: "9.8.7"', open(t + "/tool_versions.js").read())
            self.assertNotIn('"2612184"', open(t + "/kb-ref/fwstudio.js").read())
            self.assertIn('"ver": "9.8.7"', open(t + "/site_config.js").read())
            with self.assertRaises(SystemExit):
                site_patch.main(t, t + "/block.js", "latest")

    def test_cli(self):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "export_web.py")],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out)["version"], self.d["version"])


if __name__ == "__main__":
    unittest.main()
