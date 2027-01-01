"""Cell replacement wizard: pure rules always; the GUI flow on the simulator when a display is available."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import os as _os
_os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")  # tests use the internal simulated pack; the UI never offers it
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


class Diagnose(unittest.TestCase):
    def rows(self, **over):
        import bms_sbs as sbs
        base = {"Voltage": 15950, "Temperature": 25.0, "BatteryStatus": 0x00C0, "RelativeStateOfCharge": 78,
                "ChargingVoltage": 16800, "ChargingCurrent": 1500, "FullChargeCapacity": 4000, "DesignCapacity": 4000,
                "CycleCount": 42, "Cell1Voltage": 3990, "Cell2Voltage": 3985, "Cell3Voltage": 3992, "Cell4Voltage": 3983}
        base.update(over)
        return [{"name": k, "ok": v is not None, "value": v, "text": str(v), "raw": v if isinstance(v, int) else 0,
                 "cmd": 0, "unit": "", "kind": "word"} for k, v in base.items()]

    def test_ok_pack(self):
        import diagnose_ui as dx
        self.assertEqual(dx.diagnose(self.rows())["level"], "ok")

    def test_no_answer(self):
        import diagnose_ui as dx
        self.assertEqual(dx.diagnose([])["verdict"], "Gauge not answering")

    def test_low_cell_is_bad_and_named(self):
        import diagnose_ui as dx
        r = dx.diagnose(self.rows(Cell3Voltage=2800))
        self.assertEqual(r["level"], "bad")
        self.assertIn("cell 3", r["next"])

    def test_pf_sign(self):
        import diagnose_ui as dx
        r = dx.diagnose(self.rows(ChargingVoltage=0, ChargingCurrent=0, RelativeStateOfCharge=40))
        self.assertIn("Permanent failure", r["verdict"])
        self.assertIn("Cell replacement", r["next"])

    def test_alarm_and_worn_capacity_warn(self):
        import diagnose_ui as dx
        r = dx.diagnose(self.rows(BatteryStatus=0x00C0 | 0x1000, FullChargeCapacity=2200))
        self.assertEqual(r["level"], "warn")
        text = " ".join(t for _, t in r["findings"])
        self.assertIn("Over-temperature alarm", text)
        self.assertIn("Capacity health 55", text)

    def test_job_name_and_recent(self):
        import tempfile
        import diagnose_ui as dx
        self.assertEqual(dx.job_name({"ManufacturerName": "SIM MAKER", "DeviceName": "A/B", "SerialNumber": "12"}),
                         "SIM_MAKER-A_B-12")
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / "X-1"
            job.mkdir()
            (job / "diagnosis-1.txt").write_text("head\nVerdict: Pack reads OK\n", encoding="utf-8")
            self.assertEqual(dx.recent_jobs(tmp)[0][2], "Verdict: Pack reads OK")


class Flow(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        import tempfile
        import diagnose_ui
        self.tmp = tempfile.TemporaryDirectory()
        self._jobs = diagnose_ui.jobs_root
        diagnose_ui.jobs_root = lambda: Path(self.tmp.name)
        import bms_app
        self.app = bms_app.App(self.root)

    def tearDown(self):
        import diagnose_ui
        diagnose_ui.jobs_root = self._jobs
        self.app.disconnect()
        self.root.destroy()
        self.tmp.cleanup()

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

    def prepare_service(self, app, backup=True, replaced=True, ir=True):
        """1.8.0: a PF clear needs a data-flash backup, a recorded cell replacement and cell resistance."""
        import bench_tools as bt
        app.svc_tools.history = app.pack_bench.history = bt.History(Path(self.tmp.name) / "history")
        app.svc_tools.folder = Path(self.tmp.name) / "backups"
        app.svc_tools.pack_id.delete(0, "end")
        app.svc_tools.pack_id.insert(0, "2037")
        if backup:
            app.adapter.write_mac_word(0x0414)            # simulator: unseal so data flash can be read
            app.svc_tools.take_backup(wait=True)
        if replaced:
            app.svc_tools.record_replacement("4 cells, simulator")
        if ir:
            app.svc_tools.history.add("2037", "cell resistance", {"ir_mohm": [20, 21, 20, 22]})

    def test_pf_clear_refused_without_backup_record_and_resistance(self):
        app = self.app
        app.connect()
        self.prepare_service(app, backup=False, replaced=False, ir=False)
        app.accepted.set(True)
        app.open_wizard()
        app.wz_forward()
        app._wz_save_original(None)                                     # step 2: original data saved
        app.wz_forward()
        app._wz_read_checks()
        failed = [t for ok, t in app.wz["checks"] if ok is False]
        self.assertEqual(len(failed), 3, failed)
        self.assertEqual(str(app.wz_next["state"]), "disabled")

    def test_service_tools_and_bench_pages(self):
        from unittest.mock import patch
        app = self.app
        app.connect()
        self.prepare_service(app)
        self.assertTrue(app.svc_tools.backups["2037"].is_file())
        app.svc_tools.run_checks()
        self.assertTrue(app.svc_tools.checks)
        app.accepted.set(True)
        app.adapter._mac[0x0053] = 0                       # no permanent failure: error clear may run
        with patch("service_tools.time.sleep"):
            report = app.svc_tools.clear_errors(confirm=True)
        self.assertTrue(report and report["ok"], report)
        self.assertNotIn(0x0029, app.adapter.writes)
        self.assertIsNotNone(app.svc_tools.balance_status())
        bench = app.pack_bench
        bench.pack_id.set("2037")
        bench.cells.insert(0, "2.96 3.09 1.85 3.03")
        bench.chip.current(0)
        self.assertIn("bad", [f.level for f in bench.run_analog()])
        bench.ir_rest.insert(0, "4.0 4.0 4.0 4.0")
        bench.ir_load.insert(0, "3.96 3.96 3.96 3.90")
        bench.ir_amps.insert(0, "2")
        self.assertEqual(bench.run_ir()[-1][2], "bad")
        log = Path(self.tmp.name) / "load.csv"
        log.write_text("time,current\n" + "\n".join(f"{t},2" for t in range(0, 3601, 60)))
        bench.rated.insert(0, "2500")
        self.assertEqual(bench.open_log(str(log))["mah"], 2000)
        self.assertTrue(bench.show_history())
        pdf = Path(self.tmp.name) / "r.pdf"
        self.assertGreaterEqual(bench.save_report(str(pdf)), 1)
        self.assertIn(b"Device", pdf.read_bytes())

    def test_full_service_on_simulator(self):
        app = self.app
        app.connect()
        self.prepare_service(app)
        app.accepted.set(True)
        app.open_wizard()
        self.assertEqual(str(app.wz_next["state"]), "normal")          # identify: bq40z50 by default
        app.wz_forward()
        self.assertEqual(str(app.wz_next["state"]), "disabled")        # original data not saved yet
        app._wz_save_original(None)
        self.assertEqual(str(app.wz_next["state"]), "normal")
        self.assertTrue(Path(app.wz["original_file"]).is_file())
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
        self.assertEqual(app.wz_at, 4)                                   # refused without authorisation
        app.accepted.set(True)
        app._wz_start()
        self.wait(lambda: app.wz_at == 6)
        self.assertTrue(app.wz["report"]["done"], app.wz_text())
        self.assertIn("BEFORE (pre-checks)", app.wz_text())
        self.assertIn("ORIGINAL DATA", app.wz_text())
        self.assertIn("Sealed", app.chips["lock"].cget("text"))
        saved = list(Path(self.tmp.name).glob("*/service-*.txt"))
        self.assertEqual(len(saved), 1)
        self.assertIn("Result: DONE", saved[0].read_text(encoding="utf-8"))

    def test_diagnosis_on_simulator_saves_job(self):
        app = self.app
        app.connect()
        r = app.run_diagnosis()
        self.assertEqual(r["level"], "ok", r)
        self.assertFalse(app.adapter.writes)
        files = list(Path(self.tmp.name).glob("*/diagnosis-*.txt"))
        self.assertEqual(len(files), 1)
        self.assertIn("2037", files[0].parent.name)
        app.refresh_recent()
        self.assertTrue(app.recent_box.winfo_children())

    def test_authorisation_clears_on_disconnect_and_new_controller(self):
        app = self.app
        app.connect()
        app.accepted.set(True)
        app.disconnect()
        self.assertFalse(app.accepted.get())
        app.accepted.set(True)
        app.profile.set("BQ4050")
        self.assertFalse(app.accepted.get())

    def test_library_page(self):
        import firmware_library as fw
        page=self.app.fw_library
        if page.store:
            page.store.db.close()
        page.store=fw.Library(Path(self.tmp.name)/'library.db')
        self.app.go(page)
        self.root.update()
        page.query.set('SLUC594')
        self.assertEqual(page.current()['chip'],'BQ78350-R1')
        file=Path(self.tmp.name)/'demo.bin'
        file.write_bytes(b'abc')
        page.store.add(file,dict(kind='Donor',model='Unit 1',source='Job'))
        page.clear()
        page.scope.set('Local files')
        page.review()
        self.assertIn('Incomplete',page.info.get('1.0','end'))
        self.assertIsNone(self.app.adapter)

    def test_library_capture_folder_and_lenovo_check(self):
        from unittest.mock import patch
        import firmware_library as fw
        import library_ui as lui
        import laptop_service as service
        from tkinter import ttk
        app=self.app
        page=app.fw_library
        if page.store:
            page.store.db.close()
        page.store=fw.Library(Path(self.tmp.name)/'capture.db')
        app.pack_identity={'model':'5B10W13961','chip':'BQ40Z50','version':'FW 0x0105','serial':'1234'}
        app.ee_model.set('24C02')
        app.ee_clear()
        self.assertEqual(str(app.ee_controls[8]['state']),'disabled')
        app.ee_accept('24C02',bytes(range(256)),'CP2112 • 0x50 • two matching passes')
        self.assertEqual(str(app.ee_controls[8]['state']),'normal')
        with patch.object(page,'form') as form,patch.object(lui.messagebox,'showinfo'):
            app.ee_library()
            title,fields,submit,defaults=form.call_args.args
            self.assertTrue(title.startswith('Two matching reads'))
            self.assertEqual((defaults['kind'],defaults['chip'],defaults['model']),('Data flash / EEPROM','24C02','5B10W13961'))
            self.assertEqual(defaults['source'],'Own read • pack S/N 1234')
            submit(dict(defaults,board='',chemistry='',series=''),None)
        row,=page.store.rows()
        self.assertEqual((row['chip'],row['paired'],row['size']),('24C02',True,256))
        dump=Path(self.tmp.name)/'pack.dfi'
        dump.write_bytes(b'\x10\x20\x30')
        with patch.object(page,'form') as form,patch.object(lui.filedialog,'askopenfilename',return_value=str(dump)):
            page.add(app.library_defaults(kind='Data flash / EEPROM'))
            defaults=form.call_args.args[3]
        self.assertEqual((defaults['chip'],defaults['version']),('BQ40Z50','FW 0x0105'))
        folder=Path(self.tmp.name)/'drop'
        folder.mkdir()
        (folder/'unknown.bin').write_bytes(b'\x01\x02')
        with patch.object(lui.filedialog,'askdirectory',return_value=str(folder)):
            page.add_folder()
        self.assertIn('not recognised',page.info.get('1.0','end'))
        win=service.show(self.root,[{'Laptop':'LENOVO 20XW','Battery':'Battery 1','Model':'5B10W13961','OS interface':'test'}])
        texts=[w.cget('text') for w in win.winfo_children()[0].winfo_children() if isinstance(w,ttk.Label)]
        self.assertTrue(any('DS550872 lists this pack' in t for t in texts))
        win.destroy()

    def test_studio_is_separate(self):
        from unittest.mock import patch
        import protocol_ui as ui
        app=self.app
        app.e_unseal.insert(0,'test-only')
        app.sc_ed.insert('1.0','# preserved')
        before=(app.e_unseal.get(),ui.contents(app.sc_ed),app.profile.get(),app.chip.get())
        studio=app.studio
        app.go(studio)
        self.assertIs(app.nav.current_page(),studio)
        with patch.object(studio,'confirm_replace',return_value=True):
            studio.demo()
            self.assertIn('+0.200',ui.contents(studio.result))
            base=Path(self.tmp.name)
            with patch.object(ui.filedialog,'asksaveasfilename',side_effect=[base/'p.json',base/'result.txt']):
                studio.save()
                studio.export()
            self.assertIn('Simulation',(base/'result.txt').read_text(encoding='utf8'))
            with patch.object(ui.filedialog,'askopenfilename',return_value=base/'p.json'):
                studio.load()
            self.assertEqual(studio.profile(),ui.ps.EXAMPLE)
            self.assertFalse(ui.contents(studio.boxes[0]))
        self.assertEqual(before,(app.e_unseal.get(),ui.contents(app.sc_ed),app.profile.get(),app.chip.get()))
        self.assertIsNone(app.adapter)

    def test_catalog_routing_and_simulations(self):
        import controller_catalog as cat
        import bms_profiles as profiles
        app=self.app
        app.connect()
        original=app.adapter
        for name in cat.INDEX:
            with self.subTest(model=name):
                self.assertTrue(app.select_record(name))
                self.assertEqual(app.controller.get(), name)
                self.assertIs(app.nav.current_page(),app.reset_page)
                self.assertIn('RESET EVIDENCE',app.reset_txt.get('1.0','end'))
                if name in profiles.SPECIAL:
                    self.assertTrue(app.offline_profile())
                    self.assertFalse(app._need_adapter())
                    self.assertIsNone(app.wz.get('chip'))
                    self.assertEqual(str(app.wz_next['state']),'disabled')
                for fault,expected in [(True,'STOP'),(False,'HOLD')]:
                    app.simulate_record(fault)
                    self.assertIn(expected,app.reset_txt.get('1.0','end'))
        self.assertFalse(original.writes)
        self.assertIsNone(app.adapter)

    def test_selector_and_workshop(self):
        import controller_catalog as cat
        import bms_profiles as profiles
        app=self.app
        app.family.set('Dyson')
        app.filter_controllers()
        self.assertEqual(app.wz['chip'],'dyson')
        app.profile.set('Dyson V11 screw-in')
        self.assertIsNone(app.wz['chip'])
        self.assertFalse(app.profile_ready())
        app.family.set('Power tools')
        app.filter_controllers()
        self.assertEqual(app.wz['chip'],'makita')
        app.profile.set('Makita XGT')
        self.assertIsNone(app.wz['chip'])
        app.select_record('Hilti Nuron')
        dialog=app.open_catalog()
        self.root.update_idletasks()
        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)
        controls=list(widgets(dialog))
        listing=next(w for w in controls if w.winfo_class()=='Listbox')
        self.assertEqual(listing.get(listing.curselection()[0]),'Hilti Nuron')
        listing.selection_clear(0,'end')
        listing.selection_set(0)
        listing.event_generate('<<ListboxSelect>>')
        self.root.update_idletasks()
        next(w for w in widgets(dialog) if w.winfo_class()=='TButton' and w['text']=='Open Reset').invoke()
        self.assertEqual(app.profile.get(),'Milwaukee M18')
        self.assertIs(app.nav.current_page(),app.reset_page)

    def test_smart_setup_does_not_connect(self):
        import ev_links, pack_status
        app=self.app
        if len(app.mode_buttons)<2:
            self.skipTest('EV disabled')
        for name,protocol in [('Daly',ev_links.DALY),('JK PB',pack_status.JK),('JBD / Xiaoxiang',ev_links.JBD),('PACE',ev_links.CSV)]:
            app.select_record(name)
            app.open_smart()
            self.assertEqual(app.ev.fields[1].get(),protocol)
            self.assertIsNone(app.ev.worker)
            self.assertEqual(app.ev.index,1)
            app.switch_mode(0)

    def test_chip_guide_and_port_picker(self):
        import tkinter as tk
        from types import SimpleNamespace
        from unittest.mock import patch
        import ev_links
        app=self.app
        app.select_record('Makita XGT')
        top=app.chip_guide()
        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)
        text=next(w for w in widgets(top) if isinstance(w,tk.Text))
        self.assertIn('ESP32-S3',text.get('1.0','end'))
        search=next(w for w in widgets(top) if w.winfo_class()=='TEntry')
        search.insert(0,'CP2102N')
        self.assertIn('USB-UART',text.get('1.0','end'))
        self.assertEqual(app.profile.get(),'Makita XGT')
        top.destroy()
        if len(app.mode_buttons)>1:
            app.select_record('JBD / Xiaoxiang')
            app.open_smart()
            self.assertEqual(app.ev.fields[0].get(),ev_links.UART)
            try:
                import serial.tools.list_ports
            except ImportError:
                self.skipTest('pyserial unavailable in local environment')
            with patch('serial.tools.list_ports.comports',return_value=[SimpleNamespace(device='COM3')]):
                app.ev.refresh_ports()
                self.assertEqual(app.ev.port_box['values'],('COM3',))
                self.assertFalse(app.ev.fields[2].get())
                app.ev.fields[0].set(ev_links.NETWORK)
                app.ev.refresh_ports()
                self.assertFalse(app.ev.port_box['values'])
            self.assertIsNone(app.ev.worker)

    def test_connection_manager(self):
        import connection_catalog as cc
        import bms_profiles as profiles
        from unittest.mock import patch
        app=self.app
        app.connect()
        old=app.adapter
        self.assertIsNotNone(old)
        self.assertEqual(str(app._adapter_cb['state']),'disabled')
        app.accepted.set(True)
        app.select_record('Milwaukee M12')
        self.assertIsNone(app.adapter)
        self.assertFalse(app.accepted.get())
        self.assertFalse(old.writes)
        self.assertEqual(str(app.connect_btn['state']),'disabled')
        for name in profiles.CHOICES:
            app.profile.set(name)
            rows=cc.options(name)
            self.assertEqual(tuple(app._adapter_cb['values']),tuple(cc.label(r) for r in rows))
            self.assertIn(app._kind(),[r[0] for r in rows])
        app.profile.set(profiles.DEFAULT)
        app._adapter_cb.set(next(cc.label(r) for r in cc.options(profiles.DEFAULT) if r[0]=='cp2112'))
        with patch('bms_adapters.open_adapter',side_effect=RuntimeError('missing adapter')),patch('bms_app.messagebox.showerror'):
            app.connect()
        self.assertIsNone(app.adapter)
        self.assertEqual(app.status.cget('text'),'connection error')

    def test_obi_connect_and_controller_specific_cell_replacement(self):
        import bms_profiles as profiles
        from unittest.mock import patch
        app = self.app
        app.profile.set(profiles.MAKITA)
        app.connection_port.set("COM5 — Arduino")
        self.assertEqual(app.connect_btn.cget("text"), "Connect")
        self.assertFalse(app.identify_btn.winfo_manager())
        self.assertFalse(any(lab.winfo_manager() for lab in app.chips.values()))
        app.open_wizard()
        self.assertEqual(app.wz["chip"], "makita")
        self.assertEqual(app.wz["port"], "COM5")
        self.assertEqual(str(app.wz_next["state"]), "disabled")
        def labels(widget):
            return [str(c.cget("text")) for c in widget.winfo_children() if c.winfo_class() in ("Label","Checkbutton")] + [t for c in widget.winfo_children() for t in labels(c)]
        self.assertFalse(any("Dyson" in t for t in labels(app.wz_body)))
        class InlineThread:
            def __init__(self,target,**kwargs): self.target=target
            def start(self): self.target()
        with patch("connection_ui.threading.Thread",InlineThread), patch.object(app,"_post",lambda fn:fn()), patch("connection_ui.messagebox.askyesno",return_value=True), patch("bms_obi.read",return_value="0.2.5") as read:
            app.connect()
            read.assert_called_once_with("COM5",version_only=True)
            self.assertEqual(app.obi_verified,"COM5")
            self.assertEqual(app.status.cget("text"),"OBI adapter verified")
            self.assertEqual(str(app.wz_next["state"]),"normal")
            self.assertEqual(str(app.connection_port["state"]),"disabled")
            app.test_connection()
            self.assertEqual(read.call_count,2)
        app.disconnect()
        self.assertIsNone(app.obi_verified)
        self.assertFalse(app.accepted.get())
        self.assertEqual(str(app.connection_port["state"]),"normal")
        with patch("connection_ui.threading.Thread",InlineThread), patch.object(app,"_post",lambda fn:fn()), patch("connection_ui.messagebox.askyesno",return_value=True), patch("bms_obi.read",side_effect=IOError("wrong firmware")):
            app.connect()
            self.assertIsNone(app.obi_verified)
            self.assertEqual(app.status.cget("text"),"connection error")
        app.profile.set(profiles.catalog.DYSON)
        self.assertEqual(app.wz["chip"],"dyson")
        self.assertTrue(app.identify_btn.winfo_manager())

    def test_manual_service_buttons_follow_controller(self):
        import bms_profiles as profiles
        from profile_ui import SERVICE_CHIP
        app=self.app
        def texts(parent):
            out=[]
            for w in parent.winfo_children():
                if w.winfo_class()=="TButton":
                    out.append(w.cget("text"))
                out+=texts(w)
            return out
        for model in SERVICE_CHIP:
            app.profile.set(model)
            for label in ("Unseal…","Full access…","Seal…","Clear PF after repair…","Read service status"):
                self.assertIn(label,texts(app.reset_actions),model)
        app.profile.set("Milwaukee M12")
        self.assertNotIn("Unseal…",texts(app.reset_actions))
        app.profile.set(profiles.MAKITA)
        self.assertNotIn("Unseal…",texts(app.reset_actions))
        self.assertIn("Clear errors after repair…",texts(app.reset_actions))

    def test_wrong_bridge_firmware(self):
        import os
        from unittest.mock import Mock, patch
        import connection_catalog as cc
        app=self.app
        app.profile.set('BQ28Z610')
        app._adapter_cb.set(next(cc.label(r) for r in cc.options('BQ28Z610') if r[0]=='diy'))
        app.adapter_changed()
        app.connection_port.set('COM_TEST')
        fake=Mock()
        fake.probe.return_value={'detail':'fwstudio-diy-bridge 3 uno'}
        with patch.dict(os.environ,{'FWSTUDIO_BMS_FAKE':''}),patch('hw_adapters.DiyBridgeAdapter',return_value=fake),patch('bms_app.messagebox.showerror'):
            app.connect()
        fake.close.assert_called_once()
        self.assertIsNone(app.adapter)
        self.assertFalse(app.accepted.get())
        self.assertEqual(app.status.cget('text'),'connection error')

    def test_unsupported_controller_cannot_start(self):
        app = self.app
        app.profile.set("BQ20Z45")
        app.open_wizard()
        self.assertEqual(str(app.wz_next["state"]), "disabled")


if __name__ == "__main__":
    unittest.main()
