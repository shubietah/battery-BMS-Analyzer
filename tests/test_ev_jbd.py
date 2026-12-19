"""Documented JBD Protocol V4 status fixture and corruption tests (software only)."""
import sys
import struct
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ev_jbd


class JbdBasicTests(unittest.TestCase):
    def test_documented_example(self):
        raw = bytes.fromhex(
            "DD 03 00 1B 17 00 00 00 02 D0 03 E8 00 00 20 78 "
            "00 00 00 00 00 00 10 48 03 0F 02 0B 76 0B 82 FB FF 77")
        result = ev_jbd.decode_basic(raw)
        self.assertEqual(result["soc_pct"], 72)
        self.assertEqual(result["group_count"], 15)
        self.assertEqual(result["pack_voltage_v"], 58.88)
        self.assertEqual(result["temps_c"], (20.3, 21.5))
        self.assertEqual(result["current_a"], 0)
        self.assertEqual(result["protection_bits"], 0)

    def test_signed_current_and_active_fault(self):
        words = (1480, 0xfc18, 620, 1000, 16, 0, 0, 0, 2)
        p = struct.pack(">9H", *words)+bytes([0x10, 62, 3, 4, 1])+struct.pack(">H", 2981)
        result = ev_jbd.decode_basic(ev_jbd.frame(3, p))
        self.assertAlmostEqual(result["current_a"], -10)
        self.assertEqual(result["temps_c"], (25.0,))
        self.assertIn("cell undervoltage", result["protection_flags"])

    def test_bad_packets(self):
        p = struct.pack(">9H", *(0,)*9)+bytes([0x10, 62, 3, 4, 0])
        good = ev_jbd.frame(3, p)
        variants = [good[:-1], good[:-3]+b"00", good.replace(bytes([3,0,len(p)]),
                  bytes([4,0,len(p)]), 1), good[:5]+b"X"+good[6:],
                  ev_jbd.frame(3,p[:-1]), ev_jbd.frame(3,p[:-1]+bytes([1]))]
        for raw in variants[:-1]:
            with self.subTest(raw=raw.hex()):
                with self.assertRaises(ValueError):
                    ev_jbd.decode_basic(raw)

    def test_unsupported_response_and_missing_sensor(self):
        with self.assertRaises(ValueError):
            ev_jbd.frame(0xe1, b"")
        p = struct.pack(">9H", *(0,)*9)+bytes([0x10, 62, 3, 4, 1])
        with self.assertRaises(ValueError):
            ev_jbd.decode_basic(ev_jbd.frame(3, p))


if __name__ == "__main__":
    unittest.main()
