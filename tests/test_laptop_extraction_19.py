"""1.9 laptop extraction: ACPI completeness, classification (never battery firmware), hints. Synthetic tables only."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import host_firmware as hf  # noqa: E402


def table(sig, body):
    raw = bytearray(sig + struct.pack("<I", 36 + len(body)) + b"\x02\x00" + b"SHUBIE" + b"SYNTHTBL" + b"\x01\x00\x00\x00"
                    + b"INTL" + b"\x01\x00\x00\x00" + body)
    raw[9] = (-sum(raw)) & 0xFF
    return bytes(raw)


DSDT = table(b"DSDT", b"\x5b\x82" + hf.PNP0C0A + b"_BIX_BST\x5b\x80ECOR\x03" + b"bq40z50 fuel gauge")
SSDT = table(b"SSDT", b"\x00" * 20)


class Extraction(unittest.TestCase):
    def test_header_checks(self):
        self.assertTrue(hf.table_check("DSDT", DSDT)["complete"])
        bad = bytearray(DSDT)
        bad[-1] ^= 1
        self.assertFalse(hf.table_check("DSDT", bytes(bad))["checksum_ok"])
        self.assertIn("declared", hf.table_check("DSDT", DSDT[:-3])["problem"])
        self.assertFalse(hf.table_check("X", b"abc")["complete"])

    def test_completeness_states(self):
        self.assertEqual(hf.completeness({}, [])["state"], "none")
        self.assertEqual(hf.completeness({"DSDT": DSDT, "SSDT1": SSDT}, [])["state"], "complete")
        self.assertEqual(hf.completeness({"DSDT": DSDT}, ["SSDT2: needs root"])["state"], "partial")
        self.assertEqual(hf.completeness({"SSDT1": SSDT}, [])["state"], "partial")

    def test_extract_manifest_never_calls_acpi_battery_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = hf.extract(tmp, [], tables_reader=lambda: ({"DSDT": DSDT, "SSDT1": SSDT}, []),
                              include_ec=True, ec_reader=lambda: (bytes(range(256)), None))
            m = json.loads((Path(tmp) / "manifest.json").read_text())
            self.assertEqual(m["completeness"]["state"], "complete")
            self.assertTrue(all(f["battery_firmware"] is False and f["flashable"] is False for f in m["files"]))
            self.assertEqual({f["category"] for f in m["files"]}, {"acpi_reference", "ec_ram_snapshot"})
            self.assertIn("BQ40Z", " ".join(m["controller_hints"]))
            self.assertIn("not an identification", text)
            scan = (Path(tmp) / "acpi-battery-scan.txt").read_text()
            self.assertIn("Completeness: complete", scan)

    def test_acpi_never_eligible_for_sharing(self):
        import os
        os.environ.setdefault("APPDATA", tempfile.mkdtemp())
        import fw_contrib
        a = fw_contrib.assess(DSDT, {"kind": "acpi_reference", "manufacturer": "X", "battery_model": "Y",
                                     "licence": "MIT", "source_url": "https://x.org"})
        self.assertFalse(a["eligible"])


if __name__ == "__main__":
    unittest.main()
