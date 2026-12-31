"""Dyson V6/V7/V8 lockout clear: file rules always; the wizard flow when a display is available."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import dyson_service as dy


def stock(lock=(0x12, 0x34, 0x05, 0x01)):
    data = bytearray(range(256))
    data[:6] = dy.HEADER
    data[0x1E:0x22] = bytes(lock)
    return bytes(data)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, content):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb" if isinstance(content, bytes) else "w") as f:
            f.write(content)
        return path

    def test_hex_round_trip_and_layout(self):
        text = dy.to_hex(stock())
        lines = text.split()
        self.assertEqual(lines[0], ":020000040001F9")            # upper address 0x0001 -> byte 0x1E000
        self.assertTrue(lines[1].startswith(":10E00000"))          # first data record at 0xE000
        self.assertEqual(lines[-1], ":00000001FF")
        self.assertEqual(dy.load_eeprom(self.put("r.hex", text)), stock())

    def test_hex_with_program_memory_and_config_is_accepted(self):
        prog = ":020000040000FA\n:0400000001020304F2\n" + dy.to_hex(stock())
        self.assertEqual(dy.load_eeprom(self.put("full.hex", prog)), stock())

    def test_bad_hex_checksum_and_no_eeprom(self):
        bad = dy.to_hex(stock()).replace(":10E00000", ":10E00001", 1)
        with self.assertRaises(dy.EepromError):
            dy.load_eeprom(self.put("bad.hex", bad))
        with self.assertRaises(dy.EepromError):
            dy.load_eeprom(self.put("prog.hex", ":0400000001020304F2\n:00000001FF\n"))

    def test_text_and_bin_formats(self):
        data = stock()
        table = "\n".join("%02X %s" % (r * 16, " ".join("%02X" % b for b in data[r * 16:r * 16 + 16])) for r in range(16))
        self.assertEqual(dy.load_eeprom(self.put("t.txt", table)), data)
        words = " ".join("%02X 00" % b for b in data)
        self.assertEqual(dy.load_eeprom(self.put("w.txt", words)), data)
        self.assertEqual(dy.load_eeprom(self.put("r.bin", data)), data)
        with self.assertRaises(dy.EepromError):
            dy.load_eeprom(self.put("short.txt", "00 01 02"))


class Rules(unittest.TestCase):
    def test_check_refuses_blank_protected_and_foreign(self):
        self.assertFalse(dy.check(b"\xff" * 256)["ok"])
        self.assertIn("CPD", dy.check(b"\x00" * 256)["why"])
        fu = bytearray(stock())
        fu[:6] = b"FU-DYS"
        self.assertFalse(dy.check(bytes(fu))["ok"])
        with self.assertRaises(dy.EepromError):
            dy.patch(bytes(fu))

    def test_patch_changes_only_four_bytes(self):
        before = stock()
        after = dy.patch(before)
        self.assertEqual([c[0] for c in dy.changed(before, after)], [0x1E, 0x1F, 0x20, 0x21])
        self.assertEqual(after[0x1E:0x22], bytes((0, 0, 0x7F, 0)))
        self.assertTrue(dy.check(after)["cleared"])

    def test_verify(self):
        before = stock()
        ok, lines = dy.verify(before, dy.patch(before))
        self.assertTrue(ok, lines)
        ok, _ = dy.verify(before, before)
        self.assertFalse(ok)
        logged = bytearray(dy.patch(before))
        logged[0x80] ^= 0xFF
        ok, lines = dy.verify(before, bytes(logged))
        self.assertTrue(ok)
        self.assertIn("NOTE 1 other byte", "\n".join(lines))

    def test_cells(self):
        self.assertEqual(dy.parse_cells("3.91, 3.9 3910"), [3910, 3900, 3910])
        self.assertTrue(dy.cells_verdict([3910, 3900, 3920, 3905, 3915, 3900])[0])
        self.assertFalse(dy.cells_verdict([3910, 3700, 3920])[0])          # spread
        self.assertFalse(dy.cells_verdict([2950, 2980, 2990])[0])          # low
        self.assertFalse(dy.cells_verdict([3900])[0])

    def test_save_job_writes_backup_and_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "pack.hex")
            backup, fixed = dy.save_job(stock(), src, serial="AB 12/3")
            self.assertIn("AB123", fixed)
            self.assertEqual(dy.load_eeprom(backup), stock())
            self.assertEqual(dy.load_eeprom(fixed), dy.patch(stock()))


class Flow(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        self.tmp = tempfile.TemporaryDirectory()
        import diagnose_ui
        self._jobs = diagnose_ui.jobs_root
        diagnose_ui.jobs_root = lambda: Path(self.tmp.name)
        import bms_app
        self.app = bms_app.App(self.root)

    def tearDown(self):
        import diagnose_ui
        diagnose_ui.jobs_root = self._jobs
        self.root.destroy()
        self.tmp.cleanup()

    def wait(self, cond, limit=8.0):
        import time
        end = time.time() + limit

        def poll():
            if cond() or time.time() > end:
                self.root.quit()
            else:
                self.root.after(20, poll)
        self.root.after(20, poll)
        self.root.mainloop()

    def entries(self, widget):
        from tkinter import ttk
        out = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Entry):
                out.append(child)
            out += self.entries(child)
        return out

    def buttons(self, widget, text):
        from tkinter import ttk
        out = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button) and child.cget("text") == text:
                out.append(child)
            out += self.buttons(child, text)
        return out

    def test_dyson_flow_makes_files_and_verifies(self):
        import service_wizard as wz
        app = self.app
        read = os.path.join(self.tmp.name, "dyson_read.hex")
        with open(read, "w") as f:
            f.write(dy.to_hex(stock()))
        import bms_profiles as profiles
        app.profile.set(profiles.catalog.DYSON)
        app.open_wizard()
        self.assertEqual(str(app.wz_next["state"]), "normal")
        self.assertIn("NOT read through the app's adapters", " ".join(wz.DYSON_HOWTO))
        self.assertIsNone(app.adapter)                                 # no adapter needed for Dyson
        app.wz_forward()                                               # original data: PICkit file kept
        self.assertEqual(str(app.wz_next["state"]), "normal")
        app.wz_forward()                                               # pre-checks
        self.assertEqual(str(app.wz_next["state"]), "disabled")
        cells, serial = self.entries(app.wz_body)[:2]
        cells.insert(0, "3.91 3.90 3.92 3.91 3.89 3.90")
        serial.insert(0, "SN42")
        orig = wz.filedialog.askopenfilename
        wz.filedialog.askopenfilename = lambda **_: read
        try:
            self.buttons(app.wz_body, "Import PICkit EEPROM file…")[0].invoke()
            self.assertEqual(str(app.wz_next["state"]), "normal", app.wz.get("pre"))
            app.wz_forward()                                           # keys: none
            app.wz_forward()                                           # confirm
            self.assertEqual(str(app.wz_next["state"]), "disabled")
            app.accepted.set(True)
            self.entries(app.wz_body)[0].insert(0, "SN42")
            self.entries(app.wz_body)[0].event_generate("<KeyRelease>")
            app._wz_start()
            self.wait(lambda: app.wz_at == 6)
            files = app.wz["report"]["files"]
            self.assertFalse(app.wz["report"]["done"])
            self.assertEqual(dy.load_eeprom(files[1]), dy.patch(stock()))
            wz.filedialog.askopenfilename = lambda **_: files[1]      # the "re-read" after the PICkit write
            app._wz_dyson_verify()
        finally:
            wz.filedialog.askopenfilename = orig
        self.assertTrue(app.wz["report"]["done"], app.wz_text())
        self.assertIn("OK   bytes 0x1E-0x21 = 00 00 7F 00", app.wz_text())


if __name__ == "__main__":
    unittest.main()
