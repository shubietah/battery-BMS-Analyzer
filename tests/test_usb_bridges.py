import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import mcp2221a as mcp
from ti_worker import TIWorker
from hw_adapters import EV2400Adapter, enumerate_ti_candidates


class Wire:
    """Scripted unnumbered HID reports; reject unexpected packets."""
    def __init__(self):
        self.pending = []
        self.state = 0
        self.ops = []
        self.values = {9: b"\xfc\x2a", 0x20: b"\x05SANYO"}
        self.nack = False
        self.malformed = False
        self.closed = False

    def open_path(self, path):
        assert path == b"bridge"

    def write(self, report):
        assert len(report) == 65 and report[0] == 0
        c = report[1:]
        self.ops.append(c[:5])
        r = bytearray(64)
        r[0] = c[0]
        if c[0] == 0x10:
            if c[2] == 0x10:
                self.state = 0
                r[2] = 0x10
            if c[3] == 0x20:
                assert c[4] == 117
                r[3] = 0x20
            r[8] = self.state
            if self.state == 0x25:
                r[20] = 0x40
        elif c[0] == 0x94:
            assert c[1:4] == b"\x01\x00\x16"
            self.reg = c[4]
            self.state = 0x25 if self.nack else 0x45
        elif c[0] == 0x93:
            assert self.state == 0x45 and c[3] == 0x17
            self.data = self.values[self.reg][:c[1]]
        elif c[0] == 0x40:
            r[2] = 0x55
            r[3] = 127 if self.malformed else len(self.data)
            r[4:4+len(self.data)] = self.data
            self.state = 0
        else:
            raise AssertionError("unexpected HID opcode")
        self.pending.append(r)
        return len(report)

    def read(self, size, timeout):
        assert 0 < timeout <= 200
        return self.pending.pop(0) if self.pending else []

    def close(self):
        self.closed = True


class Tests(unittest.TestCase):
    def make_adapter(self):
        self.wire = Wire()
        hid = Mock()
        hid.enumerate.return_value = [
            dict(vendor_id=0x04d8, product_id=0xdd, path=b"bridge", usage_page=0xff00),
            dict(vendor_id=0x04d8, product_id=0xdd, path=b"keyboard", usage_page=1),
        ]
        hid.device.return_value = self.wire
        with patch.dict(sys.modules, {"hid": hid}):
            return mcp.MCP2221Adapter()

    def test_repeated_words_and_blocks(self):
        a = self.make_adapter()
        for _ in range(5):
            self.assertEqual(a.read_word(9), 11004)
            self.assertEqual(a.read_block(0x20), b"SANYO")
        end = len(self.wire.ops)
        for f in (lambda: a.write_mac_word(1), lambda: a.read_mac_block(0x54)):
            with self.assertRaises(RuntimeError):
                f()
        self.assertEqual(len(self.wire.ops), end)
        a.close()
        self.assertTrue(self.wire.closed)

    def test_nack_and_invalid_length_recover(self):
        a = self.make_adapter()
        for flag in ("nack", "malformed"):
            setattr(self.wire, flag, True)
            with self.assertRaises(IOError):
                a.read_word(9)
            setattr(self.wire, flag, False)
            self.assertFalse(a.failed)
            self.assertEqual(a.read_word(9), 11004)
        a.close()

    def test_multiple_rejected(self):
        hid = Mock()
        hid.enumerate.return_value = [dict(vendor_id=0x04d8, product_id=0xdd, path=x) for x in (b'a',b'b')]
        with patch.dict(sys.modules, {"hid": hid}):
            with self.assertRaises(RuntimeError):
                mcp.MCP2221Adapter()
        hid.device.assert_not_called()

    def test_options(self):
        import connection_catalog as cc
        import bms_profiles as p
        import hw_firmware as fw
        for platform in ("win32", "linux"):
            ids = {r[0] for r in cc.options(p.DEFAULT, platform)}
            self.assertIn("mcp2221", ids)
            self.assertIn("cp2112", ids)
            self.assertEqual("ev2400" in ids, platform == "win32")
        self.assertIn("mcp2221", fw.NO_FLASH_ADAPTERS)

    def test_ti_single_apartment(self):
        owner = []
        def record(*args):
            owner.append(threading.get_ident())
        ti = Mock()
        ti.GetFreeBoards.side_effect = lambda *a: (record(), (1, "EV2400"))[1]
        ti.OpenDevice.side_effect = lambda *a: (record(), 0)[1]
        ti.ReadSMBusWord.side_effect = lambda *a: (record(), (0, 11004))[1]
        ti.ReadSMBusBlock.side_effect = lambda *a: (record(), (0, b"SANYO", 5))[1]
        ti.CloseDevice.side_effect = record
        a = object.__new__(EV2400Adapter)
        a.ti = TIWorker(factory=lambda: ti)
        self.assertEqual(a.read_word(9), 11004)
        got = []
        t = threading.Thread(target=lambda: got.append(a.read_block(0x20)))
        t.start()
        t.join()
        self.assertEqual(got, [b"SANYO"])
        a.close()
        a.ti.worker.join(1)
        self.assertEqual(len(set(owner)), 1)
        self.assertNotEqual(owner[0], threading.get_ident())
        ti.CloseDevice.assert_called_once()

    def test_ti_timeout_quarantines(self):
        ti = Mock()
        ti.GetFreeBoards.return_value = (1, "EV2400")
        ti.OpenDevice.return_value = 0
        release = threading.Event()
        ti.ReadSMBusWord.side_effect = lambda *args: release.wait(1)
        w = TIWorker(factory=lambda: ti, timeout=0.03)
        try:
            with self.assertRaises(TimeoutError):
                w.ReadSMBusWord(9, 0, 0x16)
            with self.assertRaises(RuntimeError):
                w.ReadSMBusWord(9, 0, 0x16)
        finally:
            release.set()
            w.worker.join(1)
        ti.ReadSMBusWord.assert_called_once()
        ti.CloseDevice.assert_called_once()

    def test_ti_inventory(self):
        hid = Mock()
        hid.enumerate.return_value = [{"vendor_id": 0x0451}, {"vendor_id": 7}]
        self.assertEqual(enumerate_ti_candidates(hid), [{"vendor_id": 0x0451}])


if __name__ == "__main__":
    unittest.main()
