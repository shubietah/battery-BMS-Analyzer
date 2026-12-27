"""No-hardware tests for the e-bike support matrix and demo."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ebike_bms

class EbikeSupportTests(unittest.TestCase):
    def test_supported_read_only_protocols_are_explicit(self):
        rows = {r.name: r for r in ebike_bms.FAMILIES}
        self.assertEqual(rows["JBD / Xiaoxiang"].protocol, "JBD / Xiaoxiang • 04")
        self.assertEqual(rows["Daly Smart BMS"].protocol, "Daly • 95 (host 40)")
        self.assertEqual(rows["JK PB"].protocol, "JK PB • Modbus 1200")
        for name in ("ANT BMS", "Seplos", "PACE", "Generic / OEM e-bike BMS"):
            self.assertTrue("not implemented" in rows[name].state.lower() or "discovery" in rows[name].state.lower())
    def test_report_discloses_validation_pending(self):
        report = ebike_bms.support_report()
        self.assertIn("PENDING", report)
        self.assertIn("BLE: not implemented", report)
        self.assertIn("no generic CAN polling", report.lower())
    def test_synthetic_13s_demo_is_not_live_data(self):
        sample = ebike_bms.demo_sample()
        self.assertEqual(len(sample.cells), 13)
        self.assertEqual(sample.voltage, sum(sample.cells) / 1000.0)
        report = ebike_bms.demo_report()
        self.assertIn("SYNTHETIC DEMO", report)
        self.assertIn("no physical BMS connected", report)
        self.assertIn("cannot be saved as a hardware baseline", report)

if __name__ == "__main__":
    unittest.main()
