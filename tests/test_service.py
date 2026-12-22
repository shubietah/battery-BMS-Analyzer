#!/usr/bin/env python3
"""Cell-replacement service: TI unseal -> PF clear -> reset -> reseal -> test, and Makita clear errors.
Run: python3 -I tests/test_service.py   (no GUI, no hardware)"""
import hashlib
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
os.environ["FWSTUDIO_BMS_FAKE"] = "1"

import bms_core as core
import bms_service as svc
import bms_adapters as adapters
import bms_obi as obi


class IndividualService(unittest.TestCase):
    def test_all_documented_chips(self):
        import manual_service as manual
        for chip in core.SVC:
            with self.subTest(chip=chip):
                a=adapters.SimAdapter(swapped=chip in ("bq30z554","bq78z100"),hmac=chip=="bq30z554")
                keys=({"unseal_key":a.DEMO_HMAC_KEY,"full_key":a.DEMO_HMAC_KEY} if chip=="bq30z554" else
                      {"unseal":[0x1234,0x5678],"full":[0xFFFF,0xFFFF]})
                self.assertTrue(manual.supported("sim",chip,a))
                self.assertEqual(manual.individual(a,chip,"status")["sec"],3)
                manual.individual(a,chip,"unseal",keys,sleep=lambda _:None)
                manual.individual(a,chip,"fullaccess",keys,sleep=lambda _:None)
                with self.assertRaises(ValueError):
                    manual.individual(a,chip,"pfclear",keys)
                self.assertEqual(manual.individual(a,chip,"pfclear",keys,repair_confirmed=True)["pf"],0)
                self.assertEqual(manual.individual(a,chip,"seal",keys)["sec"],3)
    def test_hmac_bad_key_no_retry_or_restart(self):
        import manual_service as manual
        a=adapters.SimAdapter(swapped=True,hmac=True)
        with self.assertRaises(ValueError):
            manual.individual(a,"bq30z554","unseal",{"unseal_key":bytes(16)},sleep=lambda _:None)
        self.assertNotIn(core.SVC["bq30z554"]["reset"],a.writes)


class SecMaps(unittest.TestCase):
    def test_bq40_family(self):
        for chip in ("bq40z50", "bq4050", "bq40z80", "bq78350", None):
            self.assertEqual(core.decode_sec(0x0300, chip)[1], "SEALED")
            self.assertEqual(core.decode_sec(0x0200, chip)[1], "UNSEALED")
            self.assertEqual(core.decode_sec(0x0100, chip)[1], "FULL ACCESS")

    def test_bq30z554_is_swapped(self):
        # SLUUA79 10.40: 0,1 = Unsealed, 1,0 = Full Access
        self.assertEqual(core.decode_sec(0x0100, "bq30z554"), (2, "UNSEALED"))
        self.assertEqual(core.decode_sec(0x0200, "bq30z554"), (1, "FULL ACCESS"))
        self.assertEqual(core.decode_sec(0x0000, "bq30z554"), (0, "reserved"))


class Plans(unittest.TestCase):
    def test_documented_chips(self):
        for chip in ("bq40z50", "bq4050", "bq40z80", "bq78350"):
            c = core.SVC[chip]
            self.assertEqual((c["pf"], c["reset"], c["seal"]), (0x0029, 0x0041, 0x0030))
            self.assertEqual(core.plan_action(chip, "unseal")[0], [0x0414, 0x3672])
            self.assertTrue(c["doc"].startswith("TI SLUU"))

    def test_custom_needs_keys(self):
        with self.assertRaises(ValueError):
            core.plan_action("tibqcustom", "unseal")

    def test_undocumented_refused(self):
        for chip in ("bq28z620", "bq3060", "makita", "bq8030", "bq20z95", "raj240"):
            with self.assertRaises(ValueError):
                svc.run_cell_service(adapters.SimAdapter(), chip)


class CellService(unittest.TestCase):
    def run_sim(self, chip="bq40z50", **kw):
        a = adapters.SimAdapter()
        r = svc.run_cell_service(a, chip, sleep=lambda s: None, **kw)
        return a, r

    def test_full_flow(self):
        a, r = self.run_sim()
        self.assertTrue(r["done"], r["log"])
        self.assertEqual([s["step"] for s in r["steps"]],
                         ["check", "unseal", "fullaccess", "pfclear", "reset", "reseal", "test"])
        self.assertEqual(r["pf_before"], 0x0400)
        self.assertEqual(r["pf_after"], 0)
        self.assertEqual(r["verdict"]["mode"], "SEALED")
        sent = [w for w in a.writes if w not in (0x0051, 0x0053, 0x0054, 0x0071)]
        self.assertEqual(sent, [0x0414, 0x3672, 0xFFFF, 0xFFFF, 0x0029, 0x0041])

    def test_reseals_when_reset_leaves_it_open(self):
        class Open(adapters.SimAdapter):
            def write_mac_word(self, w):
                super().write_mac_word(w)
                if w == 0x0041:
                    self._mac[0x0054] = 0x0200
        a = Open()
        r = svc.run_cell_service(a, "bq4050", sleep=lambda s: None)
        self.assertTrue(r["done"], r["log"])
        self.assertIn(0x0030, a.writes)

    def test_stops_on_wrong_key(self):
        class Stubborn(adapters.SimAdapter):
            def write_mac_word(self, w):
                self.writes.append(w)       # never changes state
        r = svc.run_cell_service(Stubborn(), "tibqcustom", keys={"unseal": [1, 2], "full": [3, 4]}, sleep=lambda s: None)
        self.assertFalse(r["done"])
        self.assertEqual(r["steps"][-1]["step"], "unseal")
        self.assertNotIn("0x0001", "\n".join(r["log"]))   # keys never logged

    def test_pf_comes_back(self):
        class Faulty(adapters.SimAdapter):
            def write_mac_word(self, w):
                super().write_mac_word(w)
                if w == 0x0041:
                    self._mac[0x0053] = 0x0400   # fault still there after reset
        r = svc.run_cell_service(Faulty(), "bq40z50", sleep=lambda s: None)
        self.assertFalse(r["done"])
        self.assertIn("still", r["steps"][-1]["text"])

    def test_judge(self):
        self.assertTrue(core.judge_after_service(0x0300, 0, 0)["ok"])
        self.assertFalse(core.judge_after_service(0x0300 | core.OP_XDSG, 0, 0)["ok"])
        self.assertFalse(core.judge_after_service(0x0100, 0, 0)["ok"])


class NewChips(unittest.TestCase):
    def test_bq40z60_defaults(self):
        a = adapters.SimAdapter()
        r = svc.run_cell_service(a, "bq40z60", sleep=lambda s: None)
        self.assertTrue(r["done"], r["log"])

    def test_bq30z554_hmac(self):
        k = adapters.SimAdapter.DEMO_HMAC_KEY
        a = adapters.SimAdapter(swapped=True, hmac=True)
        r = svc.run_cell_service(a, "bq30z554", keys={"unseal_key": k, "full_key": k}, sleep=lambda s: None)
        self.assertTrue(r["done"], r["log"])
        self.assertEqual(r["key_order"], "as typed")
        self.assertIn(0x0031, a.writes)
        self.assertIn(0x0032, a.writes)
        self.assertIn(0x0012, a.writes)          # bq30z554 device reset is 0x0012 (SLUUA79 10.1.10)
        self.assertNotIn(0x0041, a.writes)

    def test_bq30z554_reversed_key(self):
        k = adapters.SimAdapter.DEMO_HMAC_KEY
        a = adapters.SimAdapter(swapped=True, hmac=True)
        r = svc.run_cell_service(a, "bq30z554", keys={"unseal_key": k[::-1], "full_key": k[::-1]}, sleep=lambda s: None)
        self.assertTrue(r["done"], r["log"])
        self.assertEqual(r["key_order"], "byte-reversed")

    def test_bq30z554_wrong_key(self):
        a = adapters.SimAdapter(swapped=True, hmac=True)
        r = svc.run_cell_service(a, "bq30z554", keys={"unseal_key": bytes(16), "full_key": bytes(16)}, sleep=lambda s: None)
        self.assertFalse(r["done"])
        self.assertEqual(r["steps"][-1]["step"], "unseal")
        self.assertNotIn(0x0029, a.writes)       # nothing past the failed unseal

    def test_bq30z554_needs_keys(self):
        with self.assertRaises(ValueError):
            svc.run_cell_service(adapters.SimAdapter(swapped=True, hmac=True), "bq30z554", sleep=lambda s: None)
        with self.assertRaises(ValueError):
            core.plan_action("bq30z554", "unseal")

    def test_hmac_needs_capable_adapter(self):
        class WordOnly:
            name = "word only"
            def __init__(self): self.s = adapters.SimAdapter(swapped=True, hmac=True)
            def read_mac_block(self, sub): return self.s.read_mac_block(sub)
            def write_mac_word(self, w): self.s.write_mac_word(w)
        import bms_service
        k = bytes(16)
        orig = bms_service.REAL_SERVICE_WRITES
        with self.assertRaises(ValueError):
            svc.run_cell_service(WordOnly(), "bq30z554", keys={"unseal_key": k, "full_key": k}, sleep=lambda s: None)
        self.assertTrue(orig)

    def test_i2c_gauges(self):
        for chip, swapped in (("bq28z610", False), ("bq78z100", True)):
            a = adapters.SimAdapter(swapped=swapped)
            r = svc.run_cell_service(a, chip, keys={"unseal": [0x1234, 0x5678], "full": [0xFFFF, 0xFFFF]},
                                     sleep=lambda s: None)
            self.assertTrue(r["done"], (chip, r["log"]))
            self.assertEqual(r["verdict"]["mode"], "SEALED")
        with self.assertRaises(ValueError):
            svc.run_cell_service(adapters.SimAdapter(), "bq28z610", sleep=lambda s: None)   # technician key required

    def test_alt_frame(self):
        import bms_gauges as g
        body = (0x0054).to_bytes(2, "little") + (0x00000300).to_bytes(4, "little")
        frame = bytearray(36); frame[:6] = body; frame[34] = 0xFF - (sum(body) & 0xFF); frame[35] = 8
        self.assertEqual(g.parse_alt_frame(bytes(frame), 0x54), 0x300)
        bad = bytearray(frame); bad[34] ^= 1
        with self.assertRaises(RuntimeError):
            g.parse_alt_frame(bytes(bad), 0x54)
        with self.assertRaises(RuntimeError):
            g.parse_alt_frame(bytes(frame), 0x53)
        with self.assertRaises(RuntimeError):
            g.AltMacGauge(object())


class Drivers(unittest.TestCase):
    def test_diy_v4_lines(self):
        import hw_adapters as hw
        sent = []
        class T:
            def __init__(self): self.replies = []
            def write(self, b): sent.append(b.decode().strip())
            def readline(self): return self.replies.pop(0).encode()
            def close(self): pass
        t = T()
        d = hw.DiyBridgeAdapter("", transport=t)
        t.replies = ["K", "B " + "AB" * 20, "K", "H " + "00" * 36]
        d.write_input_block(bytes(range(20)))
        self.assertEqual(d.read_input_block(), b"\xab" * 20)
        d.i2c_write_altmac(0x0029)
        self.assertEqual(len(d.i2c_read(0x3E, 36)), 36)
        self.assertEqual(sent, ["A 000102030405060708090A0B0C0D0E0F10111213", "B 2F", "G 0029", "H 3E 24"])
        with self.assertRaises(ValueError):
            d.write_input_block(b"short")


class Hmac(unittest.TestCase):
    def test_trm_formula(self):
        key, msg = bytes(range(16)), bytes(range(20, 40))
        inner = hashlib.sha1(key + msg).digest()
        self.assertEqual(core.hmac_bq30z(key, msg), hashlib.sha1(key + inner).digest())
        with self.assertRaises(ValueError):
            core.hmac_bq30z(b"x", msg)


def lxt_link(lock_before, lock_after, cells=(3900,) * 5):
    link = Mock()
    link.write.side_effect = len
    def msg(lock):
        m = bytearray(40)
        m[0:8] = bytes.fromhex("2817d0a1000000aa")  # ROM id
        m[27], m[28] = (0x04 if lock else 0), (1 if lock else 0)
        return bytes([0x33, 40]) + m
    data = bytearray(29)
    data[0:2] = sum(cells).to_bytes(2, "little")
    for i, v in enumerate(cells):
        data[2 + 2 * i:4 + 2 * i] = v.to_bytes(2, "little")
    link.read.side_effect = [bytes([0xcc, 16]) + b"BL1850B".ljust(16, b"\0"), bytes([0xcc, 29]) + data,
                             msg(lock_before), bytes([0x33, 9]) + bytes(9), bytes([0x33, 9]) + bytes(9), msg(lock_after)]
    return link


class Makita(unittest.TestCase):
    def test_clear(self):
        link = lxt_link(True, False)
        r = obi.clear_errors("COM9", True, opener=lambda: link, settle=0)
        self.assertTrue(r["ok"])
        frames = [c.args[0] for c in link.write.call_args_list]
        self.assertIn(bytes([1, 3, 9, 0x33, 0xd9, 0x96, 0xa5]), frames)
        self.assertIn(bytes([1, 2, 9, 0x33, 0xda, 0x04]), frames)
        self.assertLess(frames.index(bytes([1, 3, 9, 0x33, 0xd9, 0x96, 0xa5])),
                        frames.index(bytes([1, 2, 9, 0x33, 0xda, 0x04])))
        link.close.assert_called_once()

    def test_still_locked(self):
        r = obi.clear_errors("COM9", True, opener=lambda: lxt_link(True, True), settle=0)
        self.assertFalse(r["ok"])

    def test_refuses_unbalanced_or_unconfirmed(self):
        link = lxt_link(True, False, cells=(3900, 3900, 3900, 3900, 3500))
        with self.assertRaises(ValueError):
            obi.clear_errors("COM9", True, opener=lambda: link, settle=0)
        self.assertEqual(link.write.call_count, 2)    # only the two reads, no write frames
        with self.assertRaises(ValueError):
            obi.clear_errors("COM9", False, opener=lambda: lxt_link(True, False), settle=0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
