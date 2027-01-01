"""Advanced OTP Hardware Lock (issue #74 addition): mock tests only. Physical writes stay disabled by default."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))
import cp2112_otp_lock as ol  # noqa: E402
import cp2112_recovery as rc  # noqa: E402
from test_cp2112_recovery import FakeHid, session  # noqa: E402

BENCH = {ol.BENCH_ENV: ol.BENCH_PHRASE}


def writes(hid, rid=None):
    return [s for s in hid.sent if s[0] == "feature" and (rid is None or s[1][0] == rid)]


def flow(hid, env=BENCH, fields=("VID", "PID")):
    s = session(hid)
    s.open()
    w = ol.LockWorkflow(s, tempfile.mkdtemp(), env=env)
    w.prepare()
    plan = w.plan(fields)
    return s, w, plan


class Lock(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertFalse(ol.PHYSICAL_WRITES_ENABLED)
        self.assertFalse(ol.writes_allowed({}))
        hid = FakeHid()
        s, w, plan = flow(hid, env={})
        with self.assertRaises(ol.LockRefused):
            w.execute(plan["phrase"])
        self.assertEqual(writes(hid), [])

    def test_prepare_sends_nothing_and_saves_backup(self):
        hid = FakeHid()
        s, w, plan = flow(hid)
        self.assertEqual(hid.sent, [])
        self.assertTrue(Path(w.backup_path).is_file())
        self.assertEqual(plan["target"], 0xFC)

    def test_bench_lock_clears_only_selected_bits_once(self):
        hid = FakeHid(lock=0x7F)                       # serial string already locked
        s, w, plan = flow(hid, fields=("VID",))
        self.assertEqual(plan["target"], 0x7E)          # keeps bit 7 cleared, clears bit 0
        r = w.execute(plan["phrase"])
        self.assertEqual(r["result"], "locked")
        self.assertEqual(writes(hid), [("feature", [0x20, 0x7E])])
        for rid in (0x21, 0x22, 0x23, 0x24, 0x01, 0x06):
            self.assertEqual(writes(hid, rid), [])
        self.assertEqual(hid.dev.lock, 0x7E)

    def test_field_selection_rules(self):
        hid = FakeHid(lock=0xFE)
        s = session(hid)
        s.open()
        w = ol.LockWorkflow(s, tempfile.mkdtemp(), env=BENCH)
        with self.assertRaises(ol.LockRefused):
            w.plan(["VID"])                              # no backup yet
        w.prepare()
        with self.assertRaises(ol.LockRefused):
            w.plan([])                                   # none preselected / none chosen
        with self.assertRaises(ol.LockRefused):
            w.plan(["everything"])
        with self.assertRaises(ol.LockRefused):
            w.plan(["VID"])                              # already locked
        self.assertEqual(writes(hid), [])

    def test_typed_confirmation_must_match(self):
        hid = FakeHid()
        s, w, plan = flow(hid)
        for typed in ("", "yes", plan["phrase"].lower(), plan["phrase"] + " "):
            with self.assertRaises(ol.LockRefused):
                w.execute(typed)
        self.assertEqual(writes(hid), [])
        self.assertIn("89C4:001D", plan["phrase"])

    def test_unsupported_revision_and_part(self):
        with self.assertRaises(ol.LockRefused):
            flow(FakeHid(rev=1))
        with self.assertRaises(rc.Refused):
            flow(FakeHid(part=0x0B))

    def test_identity_change_since_backup_refused(self):
        hid = FakeHid()
        s, w, plan = flow(hid)
        hid.dev.pid = 0x0002
        with self.assertRaises(ol.LockRefused):
            w.execute(plan["phrase"])
        self.assertEqual(writes(hid), [])

    def test_unstable_identity_refused(self):
        hid = FakeHid()
        s = session(hid)
        s.open()
        calls = {"n": 0}
        real = hid.dev.get_feature_report

        def flaky(rid, size):
            r = real(rid, size)
            if rid == 0x20:
                calls["n"] += 1
                if calls["n"] == 2:
                    r = [0x20, 0xFE]
            return r
        hid.dev.get_feature_report = flaky
        with self.assertRaises(ol.LockRefused):
            ol.LockWorkflow(s, tempfile.mkdtemp(), env=BENCH).prepare()

    def test_ignored_write_is_unknown_and_not_retried(self):
        hid = FakeHid()
        hid.ignore_lock = True
        s, w, plan = flow(hid)
        r = w.execute(plan["phrase"])
        self.assertEqual(r["result"], "unknown")
        self.assertEqual(len(writes(hid, 0x20)), 1)

    def test_failed_write_reports_failed_without_retry(self):
        hid = FakeHid()
        hid.fail_lock = True
        s, w, plan = flow(hid)
        r = w.execute(plan["phrase"])
        self.assertEqual(r["result"], "failed")
        self.assertEqual(len(writes(hid, 0x20)), 1)

    def test_disconnect_after_write_is_unknown(self):
        hid = FakeHid()
        s, w, plan = flow(hid)
        r = w.execute(plan["phrase"], settle=lambda: setattr(hid, "unplugged", True))
        self.assertEqual(r["result"], "unknown")

    def test_recovery_paths_stay_read_only(self):
        self.assertIn(0x20, rc.NEVER_SEND)
        src = Path(rc.__file__).read_text(encoding="utf-8")
        self.assertNotIn("LOCK_REPORT", src)
        lock_src = Path(ol.__file__).read_text(encoding="utf-8")
        self.assertEqual(lock_src.count("send_feature_report("), 1)
        self.assertEqual(lock_src.count("dev.write("), 0)


class Dialog(unittest.TestCase):
    def test_dialog_fields_unticked_and_refuses_without_bench(self):
        import os
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:
            raise unittest.SkipTest(str(exc))
        os.environ["APPDATA"] = tempfile.mkdtemp()
        os.environ.pop(ol.BENCH_ENV, None)
        try:
            import cp2112_recovery_ui as ui

            class App:
                adapter = None
            nb = __import__("tkinter.ttk", fromlist=["Notebook"]).Notebook(root)
            page = ui.Cp2112RecoveryPage(nb, App(), hid_module=FakeHid(lock=0xFE))
            page.scan()
            page.devices.selection_set("0")
            root.update()
            page.otp_lock()
            dlg = [w for w in page.winfo_children() if isinstance(w, ui.OtpLockDialog)][0]
            dlg.prepare()
            self.assertFalse(any(var.get() for var, _ in dlg.fields.values()))
            self.assertIn("disabled", str(dlg.fields["VID"][1].cget("state")))     # already locked
            dlg.fields["PID"][0].set(True)
            dlg.plan()
            self.assertIn("disabled", dlg.go_btn.state())
            dlg.typed.set(dlg.flow.planned["phrase"])
            self.assertNotIn("disabled", dlg.go_btn.state())
            dlg.execute()
            self.assertIn("disabled in this build", dlg.result.cget("text"))
            self.assertEqual(writes(page._hid), [])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
