"""CP2112 Recovery Center (issue #74): mock-transport tests. No hardware; physical validation is separate."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cp2112_recovery as rc  # noqa: E402


def string_report(rid, text):
    data = text.encode("utf-16-le")
    return [rid, len(data) + 2, 0x03] + list(data)


class FakeDevice:
    """hidapi-like device. Records every output and feature-set report."""

    def __init__(self, bus, part=0x0C, rev=2, lock=0xFF, vid=0x89C4, pid=0x001D, word=(0xFF, 0x2A),
                 status="ok", short=()):
        self.bus, self.part, self.rev, self.lock = bus, part, rev, lock
        self.vid, self.pid, self.word, self.status, self.short = vid, pid, word, status, set(short)
        self.cfg = [0x06, 0x00, 0x01, 0x86, 0xA0, 0x02, 0, 0, 0, 0, 0, 0, 0, 0]
        self.queue = []
        self.opened = None
        self.pending = None

    def open_path(self, path):
        if self.bus.unplugged:
            raise OSError("open failed")
        self.opened = path

    def close(self):
        self.opened = None

    def get_feature_report(self, rid, size):
        if self.bus.unplugged:
            raise OSError("device disconnected")
        if rid in self.short:
            return [rid]
        rep = {0x05: [0x05, self.part, self.rev], 0x06: list(self.cfg), 0x20: [0x20, self.lock],
               0x21: [0x21, self.vid & 0xFF, self.vid >> 8, self.pid & 0xFF, self.pid >> 8, 50, 0, 1, 0, 0],
               0x22: string_report(0x22, "Silicon Labs"), 0x23: string_report(0x23, "CP2112 HID USB-to-SMBus"),
               0x24: string_report(0x24, "0001"), 0x02: [0x02, 0, 0, 0, 0], 0x03: [0x03, 0]}.get(rid)
        return rep or []

    def send_feature_report(self, data):
        self.bus.sent.append(("feature", list(data)))
        rid = data[0]
        if rid == 0x06:
            self.cfg = list(data[:14])
        elif rid == 0x01:
            self.bus.resets += 1
        elif rid == 0x20:
            if self.bus.fail_lock:
                raise OSError("write failed")
            if not self.bus.ignore_lock:
                self.lock &= data[1]          # OTP: a bit can only go from 1 to 0
        return len(data)

    def write(self, data):
        if self.bus.unplugged:
            raise OSError("device disconnected")
        self.bus.sent.append(("out", list(data[:8])))
        rid = data[0]
        if rid == 0x11:
            self.pending = data[3]
        elif rid == 0x15:
            if self.status == "timeout":
                self.queue.append([0x16, 0x01, 0x02, 0, 0, 0, 0])
            elif self.status == "nack":
                self.queue.append([0x16, 0x03, 0x00, 0, 0, 0, 0])
            else:
                self.queue.append([0x16, 0x02, 0x05, 0, 0, 0, self.pending or 0])
        elif rid == 0x12:
            self.queue.append([0x13, 0x02, len(self.word)] + list(self.word))
        return len(data)

    def read(self, size, timeout):
        if self.bus.unplugged:
            raise OSError("device disconnected")
        return self.queue.pop(0) if self.queue else []


class FakeHid:
    def __init__(self, **kw):
        self.sent, self.resets, self.unplugged = [], 0, False
        self.fail_lock = self.ignore_lock = False
        self.kw = kw
        self.items = [
            {"vendor_id": 0x89C4, "product_id": 0x001D, "path": b"p1", "usage_page": 0xFF00, "serial_number": "",
             "product_string": "", "manufacturer_string": "", "interface_number": 0},
            {"vendor_id": 0x046D, "product_id": 0xC52B, "path": b"kbd", "usage_page": 0x01},   # keyboard
        ]
        self.dev = FakeDevice(self, **kw)

    def enumerate(self, vid, pid):
        return [] if self.unplugged else list(self.items)

    def device(self):
        return self.dev


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.01)


def session(hid, pick=0):
    clock = Clock()
    cand = rc.inventory(hid)[pick]
    return rc.Session(hid, cand, clock=clock, sleep=clock.sleep)


def otp_writes(hid):
    return [s for s in hid.sent if s[1][0] in rc.OTP_REPORTS]


class Inventory(unittest.TestCase):
    def test_lists_vendor_hid_only_and_sends_nothing(self):
        hid = FakeHid()
        rows = rc.inventory(hid)
        self.assertEqual([r["usb_id"] for r in rows], ["89C4:001D"])
        self.assertTrue(rows[0]["known_cp2112_id"])
        self.assertEqual(hid.sent, [])

    def test_explicit_selection_required(self):
        with self.assertRaises(rc.Refused):
            rc.Session(FakeHid(), None)
        with self.assertRaises(rc.Refused):
            rc.Session(FakeHid(), {"usb_id": "89C4:001D"})   # no path

    def test_refuses_while_app_holds_adapter(self):
        hid = FakeHid()
        with self.assertRaises(rc.Refused):
            rc.Session(hid, rc.inventory(hid)[0], app_holds_adapter=True)


class Validation(unittest.TestCase):
    def test_nothing_before_validation(self):
        hid = FakeHid()
        with session(hid) as s:
            for call in (lambda: s.cancel_transfer(rc.CONFIRM_CANCEL), lambda: s.soft_reset(rc.CONFIRM_RESET),
                         lambda: s.configure_bounded(), lambda: s.smbus_read(0x0B, 9, 2),
                         lambda: s.console("out", 0x15, b"\x01"), lambda: s._get(0x20, 2)):
                with self.assertRaises(rc.Refused):
                    call()
        self.assertEqual(hid.sent, [])

    def test_wrong_part_is_refused_and_gets_nothing(self):
        hid = FakeHid(part=0x0B)
        with session(hid) as s:
            with self.assertRaises(rc.Refused):
                s.identify()
            with self.assertRaises(rc.Refused):
                s.cancel_transfer(rc.CONFIRM_CANCEL)
        self.assertEqual(hid.sent, [])

    def test_malformed_version_report(self):
        hid = FakeHid(short={0x05})
        with session(hid) as s:
            with self.assertRaises(rc.RecoveryError):
                s.identify()
            self.assertIsNone(s.validated)

    def test_snapshot_decodes_and_reads_only(self):
        hid = FakeHid(lock=0xFC)
        with session(hid) as s:
            snap = s.snapshot()
        self.assertEqual(hid.sent, [])
        d = snap["decoded"]
        self.assertEqual(d["usb"]["vid"], "89C4")
        self.assertEqual(d["usb"]["pid"], "001D")
        self.assertEqual(d["lock"]["locked_or_customised"], ["VID", "PID"])
        self.assertEqual(d["smbus"]["clock_hz"], 100000)
        self.assertEqual(d["product_string"], "CP2112 HID USB-to-SMBus")
        self.assertEqual(snap["revision"], 2)

    def test_malformed_reports_are_errors_not_crashes(self):
        hid = FakeHid(short={0x21, 0x23})
        with session(hid) as s:
            snap = s.snapshot()
        self.assertIn("21", snap["errors"])
        self.assertIn("23", snap["errors"])
        self.assertIn("lock", snap["decoded"])


class Actions(unittest.TestCase):
    def test_cancel_needs_confirmation(self):
        hid = FakeHid()
        with session(hid) as s:
            s.identify()
            with self.assertRaises(rc.Refused):
                s.cancel_transfer("yes")
            self.assertEqual(hid.sent, [])
            self.assertTrue(s.cancel_transfer(rc.CONFIRM_CANCEL)["cancelled"])
        self.assertEqual(hid.sent[0][1][:2], [0x17, 0x01])

    def test_reset_reconnects_and_revalidates(self):
        hid = FakeHid()
        with session(hid) as s:
            s.identify()
            with self.assertRaises(rc.Refused):
                s.soft_reset("ok")
            out = s.soft_reset(rc.CONFIRM_RESET)
        self.assertTrue(out["reset"])
        self.assertEqual(out["revalidated"]["part"], 0x0C)
        self.assertEqual(hid.resets, 1)

    def test_reset_timeout_when_device_does_not_return(self):
        hid = FakeHid()
        s = session(hid)
        s.open()
        s.identify()
        hid.unplugged = True
        with self.assertRaises(rc.RecoveryError):
            s.soft_reset(rc.CONFIRM_RESET, wait_s=2)
        self.assertIsNone(s.validated)

    def test_voltage_preset_matches_historical_evidence(self):
        for word, mv in (((0xFF, 0x2A), 11007), ((0xFC, 0x2A), 11004)):
            hid = FakeHid(word=word)
            with session(hid) as s:
                s.identify()
                r = s.voltage_test()
            self.assertEqual(r["millivolts"], mv)
            self.assertEqual(r["wire"], "0x16")
            self.assertEqual(r["clock_hz"], 100000)
            req = [x for x in hid.sent if x[0] == "out" and x[1][0] == 0x11][0][1]
            self.assertEqual(req[:6], [0x11, 0x16, 0, 2, 1, 0x09])
            self.assertEqual(otp_writes(hid), [])

    def test_nack_and_timeout_cancel(self):
        for status in ("nack", "timeout"):
            hid = FakeHid(status=status)
            with session(hid) as s:
                s.identify()
                with self.assertRaises(rc.RecoveryError):
                    s.voltage_test()
            self.assertIn([0x17, 0x01], [x[1][:2] for x in hid.sent if x[0] == "out"])

    def test_disconnect_mid_read(self):
        hid = FakeHid()
        with session(hid) as s:
            s.identify()
            hid.unplugged = True
            with self.assertRaises(rc.RecoveryError):
                s.voltage_test()

    def test_address_conversion(self):
        self.assertEqual(rc.wire_address(0x0B), 0x16)
        self.assertEqual(rc.seven_bit(0x16), 0x0B)
        for bad in (0, 0x7C, -1, "0x0B"):
            with self.assertRaises(rc.Refused):
                rc.wire_address(bad)
        for bad in (0x17, 0x00, 0xF8):
            with self.assertRaises(rc.Refused):
                rc.seven_bit(bad)

    def test_clock_never_above_100k(self):
        hid = FakeHid()
        with session(hid) as s:
            s.identify()
            with self.assertRaises(rc.Refused):
                s.configure_bounded(400000)


class NoOtpWrites(unittest.TestCase):
    def test_console_blocks_otp_reset_gpio_and_data_writes(self):
        hid = FakeHid()
        with session(hid) as s:
            s.identify()
            for rid in (0x01, 0x02, 0x04, 0x06, 0x14, 0x20, 0x21, 0x22, 0x23, 0x24):
                with self.assertRaises(rc.Refused):
                    s.console("out", rid, b"\x00")
            with self.assertRaises(rc.Refused):
                s.console("out", 0x30, b"")
            with self.assertRaises(rc.Refused):
                s.console("get", 0x17)        # not a readable feature report
            self.assertIn("in", s.console("get", 0x20))
            self.assertIn("in", s.console("out", 0x15, b"\x01"))
            with self.assertRaises(rc.Refused):
                s.console("out", 0x11, b"\x17\x00\x02\x01\x09")   # odd wire address
        self.assertEqual(otp_writes(hid), [])
        self.assertFalse([x for x in hid.sent if x[0] == "feature"])

    def test_no_code_path_sends_otp_reports(self):
        hid = FakeHid()
        with session(hid) as s:
            before = s.snapshot()
            s.cancel_transfer(rc.CONFIRM_CANCEL)
            s.voltage_test()
            s.soft_reset(rc.CONFIRM_RESET)
            after = s.snapshot()
        self.assertEqual(otp_writes(hid), [])
        self.assertTrue(rc.compare_snapshots(before, after)["otp_unchanged"])

    def test_readback_detects_a_changed_lock_byte(self):
        hid = FakeHid()
        with session(hid) as s:
            before = s.snapshot()
            hid.dev.lock = 0x00
            after = s.snapshot()
        cmp = rc.compare_snapshots(before, after)
        self.assertFalse(cmp["otp_unchanged"])
        self.assertEqual(cmp["changed"], ["20"])

    def test_source_never_builds_otp_set_reports(self):
        src = Path(rc.__file__).read_text(encoding="utf-8")
        for rid in ("0x20", "0x21", "0x22", "0x23", "0x24"):
            self.assertNotIn("send_feature_report([%s" % rid, src)


class Profiles(unittest.TestCase):
    def test_save_and_load_verified_profile(self):
        hid = FakeHid()
        with session(hid) as s:
            snap = s.snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.json"
            row = rc.save_profile(snap, path)
            self.assertEqual(row["usb_id"], "89C4:001D")
            rc.save_profile(snap, path)
            self.assertEqual(len(rc.load_profiles(path)), 1)
            with self.assertRaises(rc.Refused):
                rc.save_profile(dict(snap, part=0x0B), path)
            diag = Path(tmp) / "d.json"
            rc.export_diagnostics(s, snap, diag)
            self.assertEqual(json.loads(diag.read_text())["snapshot"]["part"], 12)

    def test_corrupt_profile_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.json"
            path.write_text("{not json")
            self.assertEqual(rc.load_profiles(path), [])


class Page(unittest.TestCase):
    """Window page with the mock transport (needs Tk and a display)."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
        except Exception as exc:   # no Tk or no display
            raise unittest.SkipTest(str(exc))
        import os
        os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")
        import bms_app
        cls.app = bms_app.App(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def pump(self, until, limit=200):
        for _ in range(limit):
            self.root.update()
            if until():
                return
            import time
            time.sleep(0.01)
        self.fail("timed out")

    def test_page_reachable_scan_validate_and_blocked_console(self):
        page = self.app.adapter_recovery
        self.app.go(page)
        self.assertIs(self.app.nav.current_page(), page)
        hid = FakeHid()
        page._hid = hid
        page.scan()
        self.assertEqual(len(page.devices.get_children()), 1)
        self.assertEqual(hid.sent, [])
        page.inspect()                                   # nothing selected -> refused, nothing sent
        self.assertEqual(hid.sent, [])
        page.devices.selection_set("0")
        self.root.update()
        page.inspect()
        self.pump(lambda: page.last is not None and not page.busy)
        self.assertIn("Validated CP2112 89C4:001D", page.status_label.cget("text"))
        page.c_action.set("out")
        page.c_id.set("20")
        page.c_payload.set("00")
        page.console()
        self.pump(lambda: not page.busy)
        self.assertIn("Refused", page.out.get("1.0", "end"))
        self.assertEqual(otp_writes(hid), [])

    def test_refused_while_adapter_connected(self):
        page = self.app.adapter_recovery
        page._hid = FakeHid()
        page.scan()
        page.devices.selection_set("0")
        self.root.update()
        self.app.connect()
        try:
            page.inspect()
            self.root.update()
            self.assertIn("Disconnect the adapter", page.out.get("1.0", "end"))
        finally:
            self.app.disconnect()


if __name__ == "__main__":
    unittest.main()
