"""1.8.1 regression tests (issue #71): zero feature loss against v1.8.0, independent lock/security/PF states,
read-only chip identification, the dynamic cell monitor, firmware library updates and GUI navigation."""
import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import os as _os
_os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")  # tests use the internal simulated pack; the UI never offers it
os.environ.setdefault("BMS_THEME", "dark")

import bms_adapters as adapters  # noqa: E402
import bms_core as core  # noqa: E402
import bms_profiles as profiles  # noqa: E402
import bms_sbs as sbs  # noqa: E402
import cell_monitor as cm  # noqa: E402
import chip_identify as cid  # noqa: E402
import connection_catalog as cc  # noqa: E402
import firmware_library as fwlib  # noqa: E402
import fw_updates as fu  # noqa: E402
from pack_state import PackState  # noqa: E402

BASE = json.loads((HERE / "data" / "baseline_180.json").read_text(encoding="utf-8"))


class Parity(unittest.TestCase):
    def test_adapters_profiles_routes_and_chips_kept(self):
        self.assertEqual([k for k, _ in adapters.ADAPTERS], BASE["adapters"])
        self.assertEqual(list(profiles.CHOICES), BASE["profiles"])
        for model, kinds in BASE["routes"].items():
            now = {r[0] for r in cc.options(model, "win32")} | {r[0] for r in cc.options(model, "linux")}
            self.assertEqual(sorted(now), kinds, model)
        self.assertTrue(set(BASE["service_chips"]) <= set(core.SVC))

    def test_firmware_files_and_catalog_kept(self):
        root = HERE.parent
        for rel, sha in BASE["firmware_files"].items():
            path = root / rel
            self.assertTrue(path.is_file(), rel)
            if rel == "firmware/manifest.json":
                # Rewritten at build time from the images in firmware/dist; the boards it listed must still be listed.
                now = json.loads(path.read_text("utf-8"))["boards"]
                self.assertTrue(set(BASE.get("manifest_boards", ["uno"])) <= set(now), rel)
                continue
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha, rel)
        keys = [r.get("sha256") or r.get("url") for r in json.loads((root / "data" / "firmware_sources.json").read_text("utf-8"))]
        self.assertEqual(keys, BASE["catalog"])

    def test_cp2112_standard_and_non_standard_ids(self):
        import hw_adapters as hw
        self.assertIn((0x10C4, 0xEA90), hw.CP2112_USB_IDS)
        self.assertTrue({(0x89C4, 0x001D), (0x45EB, 0x1451)} <= set(hw.CP2112_USB_IDS))
        self.assertEqual(hw.parse_cp2112_id("1234:ABCD"), (0x1234, 0xABCD))


class States(unittest.TestCase):
    def setUp(self):
        self.s = PackState()

    def test_not_connected_then_unknown(self):
        self.assertEqual(self.s.get("lock"), "NOT CONNECTED")
        self.s.connected(simulated=False)
        for k in ("lock", "security", "pf", "path"):
            self.assertEqual(self.s.get(k), "UNKNOWN")

    def test_sealed_never_means_locked(self):
        self.s.connected(False)
        self.s.from_security_read("SEALED", "bq40z50")
        self.assertEqual(self.s.get("security"), "SEALED")
        self.assertEqual(self.s.get("lock"), "UNKNOWN")
        self.assertEqual(self.s.get("pf"), "UNKNOWN")        # no PF read yet: not "clear"

    def test_pf_clear_only_from_a_zero_read(self):
        self.s.connected(False)
        self.s.from_operation_status(0x0300, "bq40z50")        # sealed, FETs enabled
        self.assertEqual(self.s.get("path"), "ALLOWED")
        self.assertEqual(self.s.get("lock"), "UNKNOWN")       # PF not read
        self.s.from_pf_status(0, "bq40z50")
        self.assertEqual(self.s.get("pf"), "CLEAR")
        self.assertEqual(self.s.get("lock"), "UNLOCKED")

    def test_pf_active_locks_and_fets_blocked(self):
        self.s.connected(False)
        self.s.from_pf_status(0x400, "bq40z50")
        self.assertEqual((self.s.get("pf"), self.s.get("lock")), ("ACTIVE", "LOCKED"))
        t = PackState()
        t.connected(False)
        t.from_operation_status(core.OP_XCHG | core.OP_XDSG, "bq40z50")
        self.assertEqual((t.get("path"), t.get("lock")), ("BLOCKED", "LOCKED"))
        u = PackState()
        u.connected(False)
        u.from_operation_status(core.OP_XCHG, "bq40z50")       # only charge off: blocked path, lock not inferred
        self.assertEqual((u.get("path"), u.get("lock")), ("BLOCKED", "UNKNOWN"))

    def test_unknown_mode_and_new_pack_and_disconnect(self):
        self.s.connected(False)
        self.s.from_security_read("reserved", "bq40z50")
        self.assertEqual(self.s.get("security"), "UNKNOWN")
        self.s.pack_serial("1")
        self.s.from_pf_status(1, "x")
        self.s.pack_serial("2")
        self.assertEqual(self.s.get("pf"), "UNKNOWN")
        self.s.disconnected()
        self.assertEqual(self.s.get("pf"), "NOT CONNECTED")
        with self.assertRaises(ValueError):
            self.s.set("lock", "SEALED", "x")


def rows_for(adapter):
    return sbs.read_all(adapter)


class Identification(unittest.TestCase):
    def test_simulator_is_unknown_with_evidence(self):
        rec = cid.identify(rows_for(adapters.SimAdapter()))
        self.assertEqual(rec["pack_maker"], "SIMMAKER")
        self.assertNotEqual(rec["chip_manufacturer"], "SIMMAKER")   # pack maker is not chip maker
        self.assertFalse(rec["auto_select"])
        self.assertTrue(rec["evidence"])
        self.assertIn("SBS", rec["protocol"])

    def test_verified_mapping_selects_profile(self):
        idmap = {"ti_device_type": {"0x4500": {"model": "BQ40Z50", "profile": profiles.DEFAULT, "source": "doc X"}}}
        rec = cid.identify(rows_for(adapters.SimAdapter()), ti_ids={"DeviceType": "4500", "FirmwareVersion": "0012"},
                           id_map=idmap, reported={})
        self.assertEqual(rec["confidence"], "verified")
        self.assertTrue(rec["auto_select"])
        self.assertEqual(rec["firmware"], "0x0012")

    def test_reported_and_unknown_ids_never_auto_select(self):
        rep = {"ti_device_type": {"0x4500": {"model": "BQ40Z50 family", "source": "forum"}}}
        rec = cid.identify([], ti_ids={"DeviceType": "4500"}, id_map={}, reported=rep)
        self.assertEqual(rec["confidence"], "likely")
        self.assertFalse(rec["auto_select"])
        rec = cid.identify([], ti_ids={"DeviceType": "1234"}, id_map={}, reported=rep)
        self.assertEqual(rec["confidence"], "hint")
        self.assertEqual(rec["model"], "Unknown")

    def test_unsourced_mapping_rows_are_ignored(self):
        path = Path(tempfile.mkdtemp()) / "ids.json"
        path.write_text(json.dumps({"mappings": {"ti_device_type": {"0x1": {"model": "X"}}}}), "utf-8")
        self.assertEqual(cid.load_id_map(path), {"ti_device_type": {}})

    def test_no_answer_and_timeout(self):
        class Dead:
            name = "dead"

            def read_word(self, cmd):
                raise TimeoutError("no ACK")

            def read_block(self, cmd):
                raise TimeoutError("no ACK")
        rec = cid.identify(rows_for(Dead()))
        self.assertEqual(rec["confidence"], "unknown")
        self.assertEqual(rec["protocol"], "")

    def test_identification_never_writes(self):
        class Recorder(adapters.SimAdapter):
            writes = 0

            def write_word(self, *a):
                Recorder.writes += 1

            def write_mac_word(self, *a):
                Recorder.writes += 1
        cid.identify(rows_for(Recorder()))
        self.assertEqual(Recorder.writes, 0)


class Cells(unittest.TestCase):
    def test_dynamic_series_counts(self):
        for n in (1, 3, 4, 5, 7, 13, 16, 20, 23, 32):
            c = cm.demo(n)
            self.assertEqual(len(c.indices()), n)
            self.assertEqual(c.stats()["count"], n)
            self.assertTrue(c.stats()["complete"])
        with self.assertRaises(ValueError):
            cm.CellSet(series=40)

    def test_missing_cells_stay_unknown(self):
        c = cm.CellSet({1: 3700, 2: None, 3: 3710}, series=4, series_source="manual")
        self.assertEqual(c.missing(), [2, 4])
        self.assertEqual(c.status(2), "unknown")
        self.assertFalse(c.stats()["complete"])

    def test_no_series_count_from_pack_voltage(self):
        c = cm.from_sbs_rows(rows_for(adapters.SimAdapter()))
        self.assertIsNone(c.series)
        self.assertEqual(len(c.indices()), 4)               # only cells that answered

    def test_chemistry_thresholds_and_outlier(self):
        li = cm.CellSet.from_list([3700, 3705, 3600, 3702], chemistry="LION")
        self.assertEqual(li.status(3), "warn")
        self.assertEqual(li.status(1), "ok")
        lfp = cm.CellSet.from_list([3300, 3700], chemistry="LiFePO4")
        self.assertEqual(lfp.chemistry, "lifepo4")
        self.assertEqual(lfp.status(2), "warn")
        self.assertEqual(cm.CellSet.from_list([2400]).status(1), "fault")


def manifest(version="2027.01.01", extra=None):
    rows = [dict(r) for r in fwlib.CATALOG] + (extra or [])
    return json.dumps({"schema": 1, "library": version, "catalog": rows}).encode()


NEW_ROW = {"kind": "Community image", "chip": "TEST BMS", "model": "test", "file": "t.bin", "size": 4,
           "sha256": hashlib.sha256(b"test").hexdigest(),
           "download_url": "https://raw.githubusercontent.com/example/x/0123/t.bin"}


class LibraryUpdates(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.u = fu.Updates(self.dir)

    def test_bundled_manifest_matches_catalog(self):
        data = fu.parse((HERE.parent / "data" / "library_manifest.json").read_bytes())
        self.assertEqual([fu.row_key(r) for r in data["catalog"]], [fu.row_key(r) for r in fwlib.CATALOG])

    def test_preview_install_and_rollback(self):
        blob = manifest(extra=[NEW_ROW])
        pv = self.u.preview(fu.parse(blob))
        self.assertEqual(len(pv["added"]), 1)
        with self.assertRaises(fu.UpdateError):
            self.u.install(blob)                                 # unsigned needs an explicit confirm
        self.u.install(blob, allow_unsigned=True)
        self.assertEqual(self.u.version(), "2027.01.01")
        self.assertEqual(len(self.u.catalog()), len(fwlib.CATALOG) + 1)
        self.u.install(manifest("2027.02.01", [NEW_ROW]), allow_unsigned=True)
        self.assertEqual(self.u.rollback(), "2027.01.01")
        self.assertIsNone(self.u.rollback())
        self.assertEqual(self.u.version(), "bundled with the app")
        self.assertEqual(len(self.u.catalog()), len(fwlib.CATALOG))
        with self.assertRaises(fu.UpdateError):
            self.u.rollback()

    def test_bundled_rows_and_hashes_never_replaced(self):
        first = dict(fwlib.CATALOG[0])
        first["sha256"] = "0" * 64
        blob = json.dumps({"schema": 1, "library": "x1", "catalog": [first]}).encode()
        self.u.install(blob, allow_unsigned=True)
        rows = self.u.catalog()
        self.assertEqual(len(rows), len(fwlib.CATALOG) + 1)        # revised hash shows as a separate record
        self.assertIn(fwlib.CATALOG[0]["sha256"], [r.get("sha256") for r in rows])

    def test_refusals_leave_library_unchanged(self):
        bad = [b"not json", json.dumps({"schema": 9, "library": "a", "catalog": []}).encode(),
               json.dumps({"schema": 1, "library": "../x", "catalog": []}).encode(),
               manifest("b", [dict(NEW_ROW, sha256="")]),
               manifest("c", [dict(NEW_ROW, download_url="https://evil.example/t.bin")]),
               manifest("d", [dict(NEW_ROW, download_url="http://raw.githubusercontent.com/t.bin")])]
        for blob in bad:
            with self.assertRaises(fu.UpdateError):
                self.u.install(blob, allow_unsigned=True)
        self.assertEqual(self.u.version(), "bundled with the app")
        self.u.install(manifest("same"), allow_unsigned=True)
        with self.assertRaises(fu.UpdateError):
            self.u.install(manifest("same", [NEW_ROW]), allow_unsigned=True)   # no silent overwrite

    def test_offline_and_wrong_host(self):
        def offline(*a, **k):
            raise OSError("network unreachable")
        with self.assertRaises(fu.UpdateError):
            fu.fetch(opener=offline)
        with self.assertRaises(fu.UpdateError):
            fu.fetch("https://example.com/m.json", opener=offline)

    def test_asset_download_checks_hash(self):
        self.u.install(manifest(extra=[NEW_ROW]), allow_unsigned=True)
        done = self.u.download_assets([NEW_ROW], fetcher=lambda r: (b"test", True))
        self.assertTrue(done[0][1].is_file())
        with self.assertRaises(fu.UpdateError):
            self.u.download_assets([dict(NEW_ROW, sha256=hashlib.sha256(b"other").hexdigest())],
                                   fetcher=lambda r: (b"test", True))

    def test_export_import_roundtrip_and_integrity(self):
        self.u.install(manifest(extra=[NEW_ROW]), allow_unsigned=True)
        self.u.download_assets([NEW_ROW], fetcher=lambda r: (b"test", True))
        path = self.dir / "lib.zip"
        self.u.export(path)
        other = fu.Updates(Path(tempfile.mkdtemp()))
        other.import_bundle(path, allow_unsigned=True)
        self.assertEqual(other.version(), "2027.01.01")
        bad = self.dir / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("manifest.json", manifest("e"))
            z.writestr("files/" + "a" * 64, b"x")
        with self.assertRaises(fu.UpdateError):
            fu.Updates(Path(tempfile.mkdtemp())).import_bundle(bad, allow_unsigned=True)

    def test_signature_checked_when_key_trusted(self):
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            from cryptography.hazmat.primitives import serialization
        except ImportError:
            self.skipTest("cryptography not installed")
        key = Ed25519PrivateKey.generate()
        pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw)).decode()
        m = json.loads(manifest("s1"))
        sig = key.sign(fu._canonical(m))
        m["signature"] = {"alg": "ed25519", "key_id": "k1", "sig": base64.b64encode(sig).decode()}
        self.assertEqual(fu.verify_signature(m, {"k1": pub}), ("signed", "k1"))
        self.u.install(json.dumps(m).encode(), keys={"k1": pub})
        m["library"] = "tampered"
        with self.assertRaises(fu.UpdateError):
            fu.verify_signature(m, {"k1": pub})


@unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform == "win32", "needs a display")
class Gui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        import bms_app
        cls.root = tk.Tk()
        cls.app = bms_app.App(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_approved_navigation(self):
        self.assertEqual(self.app.nav.tabs(), ("Overview", "Connection", "Diagnostics", "Battery service", "Firmware",
                                               "Bench testing", "Database", "Settings"))
        svc = self.app.service_group
        self.assertEqual([svc.names[str(p)] for p in svc.pages],
                         ["Cell replacement", "Lock & security", "Reset & recovery", "Calibrate", "Advanced"])
        self.assertIs(self.app.nav.current_page(), self.app.dashboard_page)
        self.assertNotIn("EV", " ".join(self.app.nav.tabs()))

    def test_every_180_page_reachable(self):
        for page in BASE["pages"]:
            widget = getattr(self.app, page["attr"], None)
            self.assertIsNotNone(widget, page)
            self.app.go(widget)
            self.root.update_idletasks()
            self.assertIs(self.app.nav.current_page(), widget, page)

    def test_adapter_order_and_registry(self):
        values = list(self.app._adapter_cb.cget("values"))
        self.assertTrue(values[0].startswith("sim"))
        import sections_ui
        kinds = dict(adapters.ADAPTERS)
        for kind, name, state, _ in [r for _, rows in sections_ui.REGISTRY for r in rows]:
            if state == "proposed":
                self.assertIsNone(kind, name)                     # proposed rows are never selectable
            else:
                self.assertTrue(kind in kinds or kind in {"uart", "rs485", "dyson", "obi", "m18", "socketcan",
                                                          "pico", "cmsis-dap", "avr", "pickit", "capture", "csv",
                                                          "os", "offline"}, name)

    def test_simulated_read_and_states(self):
        app = self.app
        app.connect()
        try:
            self.assertEqual(app.pack_state.get("comm"), "SIMULATED")
            app.show_sample(sbs.read_all(app.adapter))
            self.assertEqual(app.dash["Voltage"][0].cget("text"), "15.95 V")
            self.assertEqual(app.pack_state.get("lock"), "UNKNOWN")
            app.read_faults()
            self.assertEqual(app.pack_state.get("security"), "SEALED")
            self.assertEqual(app.pack_state.get("pf"), "ACTIVE")      # simulator PFStatus 0x400
            self.assertEqual(app.svc_badges["pf"].text, "Active")
            self.assertEqual(app.detect_rows["maker"].text, "SIMMAKER")
        finally:
            app.disconnect()
        self.assertEqual(app.pack_state.get("pf"), "NOT CONNECTED")
        self.assertEqual(app.dash_line.cget("text").split(" ·")[0], "Not connected")

    def test_adapter_error_is_reported(self):
        app = self.app
        import tkinter.messagebox as mb
        orig, seen = mb.showerror, []
        mb.showerror = lambda *a, **k: seen.append(a)
        old = os.environ.pop("FWSTUDIO_BMS_FAKE", None)
        try:
            app._adapter_cb.set(cc.label(next(r for r in cc.options(app.profile.get()) if r[0] == "usbiss")))
            app.adapter_changed()
            app.connection_port.set("/dev/does-not-exist")
            app.connect()
        finally:
            mb.showerror = orig
            if old is not None:
                os.environ["FWSTUDIO_BMS_FAKE"] = old
            app._adapter_cb.set(cc.label(cc.options(app.profile.get())[0]))
            app.adapter_changed()
        self.assertIsNone(app.adapter)
        self.assertTrue(seen)
        self.assertEqual(app.pack_state.get("comm"), "NOT CONNECTED")

    def test_manual_series_and_preview(self):
        app = self.app
        app.manual_series.set(4)
        app.connect()
        try:
            app.show_sample(sbs.read_all(app.adapter))
            self.assertTrue(app.cell_monitor.cells.stats()["complete"])
            self.assertEqual(app.cell_monitor.fig["series"].cget("text"), "4S")
        finally:
            app.disconnect()
            app.manual_series.set(0)
        self.assertFalse(hasattr(app, "cell_preview"))   # 1.9: no simulated preview in Preferences

    def test_saved_setup_and_capabilities(self):
        app = self.app
        app.manual_series.set(13)
        saved = app.save_connection_profile("bench 13S")
        self.assertEqual(saved["series"], 13)
        app.manual_series.set(0)
        self.assertEqual(app.load_connection_profile("bench 13S")["adapter"], "sim")
        self.assertEqual(app.manual_series.get(), 13)
        app.manual_series.set(0)
        self.assertIn("Documented service", app.service_capabilities())
        app.go(app.help_page)
        self.assertIs(app.nav.current_page(), app.help_page)

    def test_wizard_has_seven_steps(self):
        import service_wizard
        self.assertEqual(len(service_wizard.STEPS), 7)
        self.app.open_wizard()
        self.assertEqual(len(self.app.wz_steps), 7)

    def test_simulator_never_offered_to_users(self):
        import os, tempfile, theme
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            with mock.patch.dict(os.environ, {"FWSTUDIO_BMS_FAKE": ""}):
                self.assertFalse(theme.show_simulator(path))
                theme.save_settings({"show_simulator": True}, path)   # an old 1.8.2 setting is ignored
                self.assertFalse(theme.show_simulator(path))

    def test_adapter_list_has_no_simulator_for_users(self):
        import os
        from unittest import mock
        before = self.app._adapter_cb.get()
        with mock.patch.dict(os.environ, {"FWSTUDIO_BMS_FAKE": ""}):
            self.app.update_connection_options()
            values = list(self.app._adapter_cb.cget("values"))
            self.assertTrue(values)
            self.assertFalse([v for v in values if v.lower().startswith("sim")], values)
        self.app.update_connection_options()
        self.app._adapter_cb.set(before)
        self.app.adapter_changed()

    def test_workshop_board_pictures(self):
        import workshop14
        from tkinter import ttk
        frame = ttk.Frame(self.root)
        refs = []
        self.assertEqual(workshop14.photo_panel(frame, "Dyson V11 click-in", refs), 1 if workshop14_pillow() else 0)
        self.assertEqual(workshop14.photo_panel(frame, "Dyson V12 Detect Slim", refs), 0)
        frame.destroy()

    def test_makita_wiring_diagram(self):
        app = self.app
        for key, supply, enable, data in (("Uno R3 / Nano • Makita OBI", "5 V", "D8", "D6"),
                                          ("ESP32-C3 • Makita OBI", "3.3 V", "GPIO0", "GPIO1")):
            app.go(app.wire_page)
            app.wire_pick.set(key)
            app.render_wire()
            self.root.update()
            texts = " ".join(app.canvas_wire.itemcget(i, "text") for i in app.canvas_wire.find_all()
                             if app.canvas_wire.type(i) == "text")
            for word in (supply, enable, data, "4.7 kΩ", "120 Ω", "1 kΩ", "VBAT+", "VBAT−", "Enable", "1-Wire data"):
                self.assertIn(word, texts, key)
            note = app.wire_note.get("1.0", "end")
            self.assertIn("Blown fuse", note)
            self.assertIn("Broken balance tab", note)
        app.wire_pick.set("CP2112")
        app.render_wire()
        self.assertEqual(int(app.canvas_wire.cget("height")), 205)


def workshop14_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    unittest.main()
