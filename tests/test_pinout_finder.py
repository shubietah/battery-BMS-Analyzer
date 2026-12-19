#!/usr/bin/env python3
"""Live pinout finder (read-only). Run: python3 -I tests/test_pinout_finder.py   (no GUI, no hardware)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
os.environ["FWSTUDIO_BMS_FAKE"] = "1"

import pinout_finder as pf
import bms_adapters as adapters
import bms_pinout as pin


class Fixed:
    """Adapter answering every word read with one value (or raising)."""
    def __init__(self, value=None):
        self.value, self.writes = value, []

    def read_word(self, cmd):
        if self.value is None:
            raise IOError("NACK")
        return self.value

    def write_mac_word(self, w):
        self.writes.append(w)


class Pads(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(pf.classify_pad(0.0, 12.4)[0], "gnd")
        self.assertEqual(pf.classify_pad(12.3, 12.4)[0], "pack+")
        self.assertEqual(pf.classify_pad(3.3, 12.4)[0], "bus")
        self.assertEqual(pf.classify_pad(5.0, 12.4)[0], "bus")
        self.assertEqual(pf.classify_pad(1.2, 12.4)[0], "sense")
        self.assertEqual(pf.classify_pad(8.0, 12.4)[0], "high")
        self.assertEqual(pf.classify_pad(-0.5)[0], "check")
        # a 1-cell 3.7 V pack: pack+ is not separated from bus level, so it is not called pack+
        self.assertEqual(pf.classify_pad(3.7, 3.7)[0], "bus")

    def test_parse(self):
        self.assertEqual(pf.parse_pads("1=0, 3=3.3; 4=3.3V, 9=12.4"), {1: 0.0, 3: 3.3, 4: 3.3, 9: 12.4})
        for bad in ("", "1:0", "x=3", "1=0,1=3", "0=3"):
            with self.assertRaises(ValueError):
                pf.parse_pads(bad)

    def test_pairs_only_bus_pads_known_first(self):
        pads = {1: 0.0, 2: 1.1, 3: 3.3, 4: 3.3, 5: 3.2, 9: 12.4}
        known = [pin.parse_pinout("-1,T2,C4,D5,+9")]
        c = pf.bus_pairs(pads, 12.4, known)
        self.assertEqual(len(c), 6)                         # 3 bus pads -> 6 ordered pairs
        self.assertEqual((c[0]["sda"], c[0]["scl"]), (5, 4))
        self.assertTrue(c[0]["known"])
        self.assertFalse(c[1]["known"])
        for x in c:
            self.assertEqual(x["gnd"], 1)
            self.assertNotIn(x["sda"], (1, 2, 9))
            self.assertNotIn(x["scl"], (1, 2, 9))
        self.assertEqual(pf.bus_pairs({1: 0, 9: 12.4}, 12.4), [])

    def test_pinout_text(self):
        pads = {1: 0.0, 2: 1.1, 3: 3.3, 4: 3.3, 5: 3.2, 9: 12.4}
        txt = pf.pinout_text({"sda": 5, "scl": 4}, pads, 12.4)
        self.assertEqual(txt, "-1,T2,?3,C4,D5,+9")
        self.assertEqual(pin.parse_pinout(txt)["map"][5], "D")   # round-trips through the database parser


class Finder(unittest.TestCase):
    CANDS = [{"sda": 3, "scl": 4, "gnd": 1, "known": False}, {"sda": 4, "scl": 3, "gnd": 1, "known": False}]

    def test_locks_on_simulated_pack_without_writes(self):
        sim = adapters.SimAdapter()
        f = pf.Finder(sim, self.CANDS)
        r1 = f.step()
        self.assertEqual(r1["state"], "searching")
        r2 = f.step()
        self.assertEqual(r2["state"], "locked")
        self.assertEqual(r2["locked"]["candidate"]["sda"], 3)
        self.assertEqual(r2["tried"]["sda"], 3)
        self.assertEqual(r2["locked"]["chip"]["device"], "SIM-4S1P")
        self.assertEqual(sim.writes, [])

    def test_no_ack_advances_after_dwell(self):
        f = pf.Finder(Fixed(None), self.CANDS, dwell=3)
        states = [f.step() for _ in range(3)]
        self.assertEqual([s["state"] for s in states], ["no_ack"] * 3)
        self.assertTrue(states[-1]["moved"])
        self.assertEqual((states[-1]["tried"]["sda"], states[-1]["candidate"]["sda"]), (3, 4))
        self.assertEqual(f.candidate["sda"], 4)
        for _ in range(3):
            f.step()
        self.assertEqual(f.candidate["sda"], 3)          # wraps round and keeps scanning

    def test_bus_states(self):
        self.assertEqual(pf.Finder(Fixed(0xFFFF), self.CANDS).step()["state"], "bus_high")
        f = pf.Finder(Fixed(0), self.CANDS, dwell=1)
        r = f.step()
        self.assertEqual(r["state"], "bus_low")
        self.assertFalse(r["moved"])                     # held-low: stop, do not suggest the next pair
        self.assertEqual(pf.Finder(Fixed(1234), self.CANDS).step()["state"], "implausible")

    def test_noise(self):
        vals = iter([12000, 2982, 50, 4000, 0x21, 12000, 2982, 50, 9, 9])
        class Flaky(Fixed):
            def read_word(self, cmd):
                return next(vals)
        f = pf.Finder(Flaky(), self.CANDS)
        self.assertEqual(f.step()["state"], "searching")
        self.assertEqual(f.step()["state"], "noise")

    def test_read_only(self):
        fx = Fixed(0x1234)
        ro = pf.ReadOnly(fx)
        self.assertEqual(ro.read_word(9), 0x1234)
        for name in ("write_mac_word", "write_word", "write_input_block", "i2c_write_altmac"):
            with self.assertRaises(PermissionError):
                getattr(ro, name)
        self.assertEqual(fx.writes, [])

    def test_plausible(self):
        self.assertTrue(pf.plausible({0x09: 12000, 0x08: 2982, 0x0D: 50, 0x18: 4000}))
        self.assertFalse(pf.plausible({0x09: 70000, 0x08: 2982}))
        self.assertFalse(pf.plausible({0x09: 12000, 0x08: 100, 0x0D: 200}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
