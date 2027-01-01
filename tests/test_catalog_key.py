"""The pinned catalogue key verifies a catalogue served by the deployed bms-firmware-api (1 Jan 2027)."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import fw_contrib  # noqa: E402


class PinnedCatalogKey(unittest.TestCase):
    def setUp(self):
        self.keys = fw_contrib.trusted_catalog_keys()
        self.body = json.loads((ROOT / "tests" / "data" / "live_catalog_2027-01.json").read_text(encoding="utf-8"))

    def test_key_is_pinned(self):
        self.assertIn("catalog-2027-01", self.keys)

    def test_live_catalogue_verifies(self):
        self.assertEqual(fw_contrib.check_signature(self.body, self.keys), "signed")

    def test_changed_catalogue_is_refused(self):
        bad = copy.deepcopy(self.body)
        bad["entries"] = [{"sha256": "0" * 64, "status": "verified"}]
        with self.assertRaises(fw_contrib.CatalogError):
            fw_contrib.check_signature(bad, self.keys)

    def test_unsigned_catalogue_is_refused_once_a_key_is_pinned(self):
        bare = {k: v for k, v in self.body.items() if k != "signature"}
        with self.assertRaises(fw_contrib.CatalogError):
            fw_contrib.check_signature(bare, self.keys)


if __name__ == "__main__":
    unittest.main()
