import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import os as _os
_os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")  # tests use the internal simulated pack; the UI never offers it
from workshop_help import ALL, GUIDE, WIRING, build_topics, filter_topics
import bms_profiles as p


class WorkshopHelpTest(unittest.TestCase):
    def setUp(self):
        self.topics = build_topics({p.DEFAULT: "bq40z50"}, "CONNECTOR ORIGINAL",
                                   "SERVICE ORIGINAL", "DYSON ORIGINAL",
                                   {"boards": {"uno": {"version": 4, "file": "uno.hex",
                                                       "sha256": "example", "tool": "avrdude"}}})

    def test_every_controller_has_a_guide(self):
        for group, models in p.GROUPS.items():
            actual = [t.title for t in self.topics if t.section == "Families · " + group]
            self.assertEqual(actual, list(models))
        for topic in self.topics:
            if topic.section.startswith("Families"):
                self.assertIn("Available connection options:", topic.body)
                self.assertIn("Recommended route", topic.body)

    def test_all_adapters_and_wiring_are_included(self):
        drivers = {t.title for t in self.topics if t.section == "Adapters & drivers"}
        wiring = {t.title for t in self.topics if t.section == "Pinouts & wiring"}
        self.assertTrue(set(GUIDE) <= drivers)
        self.assertTrue(set(WIRING) <= wiring)
        self.assertIn("CMSIS-DAP / DAPLink — SWD programmer", drivers)
        self.assertIn("Raspberry Pi Pico / Pico 2 — Debug Probe", drivers)

    def test_search_and_category(self):
        self.assertEqual(filter_topics(self.topics, ALL, "does-not-exist-987"), [])
        self.assertTrue(filter_topics(self.topics, ALL, "mcp2221 sbs"))
        matches = filter_topics(self.topics, "Families · Dyson", "PICkit")
        self.assertTrue(matches)
        self.assertTrue(all(t.section == "Families · Dyson" for t in matches))
        self.assertEqual(filter_topics(self.topics), self.topics)

    def test_preserves_notes_and_manifest(self):
        for text in ("CONNECTOR ORIGINAL", "SERVICE ORIGINAL", "DYSON ORIGINAL", "uno.hex", "example"):
            self.assertTrue(any(text in t.body for t in self.topics), text)

    def test_service_is_profile_specific(self):
        default = next(t for t in self.topics if t.title == p.DEFAULT)
        generic = next(t for t in self.topics if t.title == "SANYO pack (SBS)")
        self.assertIn("Documented service route", default.body)
        self.assertNotIn("Documented service route", generic.body)
        self.assertIn("No general unseal", generic.body)

    def test_offline_and_reference_routes(self):
        offline = next(t for t in self.topics if t.title == "BQ28Z610")
        self.assertIn("I²C-specific profile", offline.body)
        self.assertEqual(offline.target, "profile_frame")
        hilti = next(t for t in self.topics if t.title == "Hilti Nuron")
        self.assertIn("dedicated BMS profiles", hilti.body)
        self.assertIn("No general unseal", hilti.body)


if __name__ == "__main__":
    unittest.main()
