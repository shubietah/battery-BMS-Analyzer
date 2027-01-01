"""Static checks of web/firmware-library.html (shared with the desktop API). Browser run is a separate step."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
PAGE = (ROOT / "web" / "firmware-library.html").read_text(encoding="utf-8")


class WebLibrary(unittest.TestCase):
    def test_same_api_as_desktop(self):
        import fw_contrib
        self.assertIn("const API='%s'" % fw_contrib.API_BASE, PAGE)

    def test_csp_limits_network_to_the_api(self):
        csp = re.search(r'Content-Security-Policy" content="([^"]+)"', PAGE).group(1)
        self.assertIn("connect-src https://bms-firmware-api.shubietah.workers.dev", csp)
        self.assertIn("default-src 'none'", csp)
        self.assertIn("form-action 'none'", csp)

    def test_consent_not_prechecked_and_form_hidden(self):
        box = re.search(r'<input type="checkbox" id="agree"[^>]*>', PAGE).group(0)
        self.assertNotIn("checked", box)
        self.assertRegex(PAGE, r'<form id="contribute"[^>]*hidden')

    def test_no_html_injection_sinks_and_no_cookies(self):
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(sink, PAGE)
        self.assertNotIn("credentials:'include'", PAGE)
        self.assertEqual(PAGE.count("credentials:'omit'"), 3)

    def test_notice_points(self):
        for phrase in ("indefinitely", "SHA-256", "cannot be deleted", "stop sharing", "open licence",
                       "never authorizes programming", "Nothing personal"):
            self.assertIn(phrase.lower(), PAGE.lower(), phrase)

    def test_client_side_checks_match_server_lists(self):
        import fw_contrib
        for lic in fw_contrib.OPEN_LICENCES:
            self.assertIn("'%s'" % lic, PAGE)
        self.assertIn("4194304", PAGE)

    def test_worker_and_desktop_policies_agree(self):
        import fw_contrib
        js = (ROOT / "cloud" / "firmware-api" / "src" / "index.js").read_text(encoding="utf-8")
        lic = re.search(r"OPEN_LICENCES = \[(.*?)\];", js, re.S).group(1)
        kinds = re.search(r"UPLOAD_KINDS = \[(.*?)\];", js, re.S).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', lic), list(fw_contrib.OPEN_LICENCES))
        self.assertEqual(re.findall(r'"([^"]+)"', kinds), list(fw_contrib.UPLOAD_KINDS))


if __name__ == "__main__":
    unittest.main()
