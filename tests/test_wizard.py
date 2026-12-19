"""Cell replacement wizard: pure rules always; the GUI flow on the simulator when a display is available."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import service_wizard as wz


class Rules(unittest.TestCase):
    def test_precheck_pass(self):
        out = wz.precheck_verdict([3912, 3905, 3921, 3903], 24.0, 0)
        self.assertTrue(all(ok for ok, _ in out))

    def test_precheck_spread_and_low_cell_fail(self):
        out = dict((t.split()[0], ok) for ok, t in wz.precheck_verdict([3900, 3990, 2950], 24.0, 0))
        self.assertFalse(out["Cells"])
        self.assertFalse(out["Lowest"])

    def test_precheck_unknown_is_not_a_pass(self):
        out = wz.precheck_verdict([], None, None)
        self.assertTrue(all(ok is None for ok, _ in out))

    def test_precheck_hot_or_loaded(self):
        out = wz.precheck_verdict([3900, 3901], 50.0, -500)
        self.assertEqual([ok for ok, _ in out], [True, True, False, False])

    def test_planned_writes_list_every_step_without_keys(self):
        for chip in ("bq40z50", "bq30z554", "bq28z610"):
            text = "\n".join(wz.planned_writes(chip))
            for word in ("Unseal", "Full access", "Permanent Fail", "Device Reset", "Seal"):
                self.assertIn(word, text)
            self.assertNotIn("0414", text)
            self.assertNotIn("3672", text)
        self.assertIn("0x3E", "\n".join(wz.planned_writes("bq28z610")))
        self.assertIn("Clear errors", "\n".join(wz.planned_writes("makita")))


class Flow(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        import bms_app
        self.app = bms_app.App(self.root)

    def tearDown(self):
        self.app.disconnect()
        self.root.destroy()

    def wait(self, cond, limit=8.0):
        """Worker threads post back with root.after, which needs a running main loop."""
        import time
        end = time.time() + limit

        def poll():
            if cond() or time.time() > end:
                self.root.quit()
            else:
                self.root.after(20, poll)
        self.root.after(20, poll)
        self.root.mainloop()

    def test_full_service_on_simulator(self):
        app = self.app
        app.connect()
        app.accepted.set(True)
        app.open_wizard()
        self.assertEqual(str(app.wz_next["state"]), "normal")          # identify: bq40z50 by default
        app.wz_forward()
        app._wz_read_checks()
        self.assertTrue(app.wz["checks"])
        self.assertEqual(str(app.wz_next["state"]), "normal")
        app.wz_forward()                                                 # keys: TI default filled in
        self.assertEqual(app.wz_key_entries["unseal"].get(), "0414 3672")
        app.wz_forward()                                                 # confirm
        self.assertEqual(str(app.wz_next["state"]), "disabled")        # serial not typed yet
        app.accepted.set(False)
        app._wz_start()
        self.assertEqual(app.wz_at, 3)                                   # refused without authorisation
        app.accepted.set(True)
        app._wz_start()
        self.wait(lambda: app.wz_at == 5)
        self.assertTrue(app.wz["report"]["done"], app.wz_text())
        self.assertIn("BEFORE (pre-checks)", app.wz_text())
        self.assertIn("Sealed", app.chips["lock"].cget("text"))

    def test_authorisation_clears_on_disconnect_and_new_controller(self):
        app = self.app
        app.connect()
        app.accepted.set(True)
        app.disconnect()
        self.assertFalse(app.accepted.get())
        app.accepted.set(True)
        app.profile.set("BQ4050")
        self.assertFalse(app.accepted.get())

    def test_unsupported_controller_cannot_start(self):
        app = self.app
        app.profile.set("BQ20Z45")
        app.open_wizard()
        self.assertEqual(str(app.wz_next["state"]), "disabled")


if __name__ == "__main__":
    unittest.main()
