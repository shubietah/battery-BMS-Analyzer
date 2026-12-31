"""Desktop controller profiles, offline captures and adapter choice."""
from datetime import datetime, timezone
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import threading

import bms_adapters as adapters
import bms_diagnostics as diag
import bms_profiles as p
import controller_catalog as cat
import bms_obi as obi
import bms_dyson as dyson
import bms_service as svc
import hw_firmware as hw
import manual_service as manual
import bms_core as core
from read_until import Cancelled

# Profiles that can run the documented TI cell-replacement service, and the service-table chip they use.
SERVICE_CHIP = {p.DEFAULT: "bq40z50", "BQ40Z60": "bq40z60", "BQ78Z100": "bq78z100", "BQ4050": "bq4050", "BQ40Z80": "bq40z80", "BQ78350-R1": "bq78350",
                "BQ30Z554-R1": "bq30z554", "BQ28Z610": "bq28z610"}
SERVICE_WARNING = (
    "CELL REPLACEMENT SERVICE (authorised servicing only)\n\n"
    "Use this only on a pack you own or are authorised to repair, AFTER the faulty cells are replaced with matched, "
    "balanced cells (all within 0.05 V).\n\n"
    "Steps: unseal, full access, Permanent Fail Data Reset (0x0029), Device Reset (0x0041), seal (0x0030), then read "
    "back PFStatus, SafetyStatus and the lock state. Each step is checked before the next one runs.\n\n"
    "Clearing PF does not repair hardware. A blown chemical fuse, a failed FET or a damaged AFE will trip again. "
    "Bench-test the pack (charge, load, temperature) before it goes back into a laptop or tool.\n\nContinue?")


class ProfileUI:
    def _controller_bar(self, parent=None):
        self.board_busy = False
        self.profile = tk.StringVar(value=p.DEFAULT)
        top = ttk.Frame(parent or self.root, padding=(0, 0, 0, 3) if parent else (8, 5, 8, 3))
        top.pack(fill="x")
        ttk.Label(top, text="Controller family", width=16 if parent else 0).pack(side="left")
        self.family = ttk.Combobox(top, state="readonly", width=19,
                                   values=("All families", *p.GROUPS))
        self.family.current(0)
        self.family.pack(side="left", padx=(6, 12), fill="x" if parent else None, expand=bool(parent))
        self.family.bind("<<ComboboxSelected>>", self.filter_controllers)
        if parent:                     # Connection setup card: family and model on their own rows
            top = ttk.Frame(parent, padding=(0, 3, 0, 3))
            top.pack(fill="x")
        ttk.Label(top, text="Controller model", width=16 if parent else 0).pack(side="left")
        self.controller = ttk.Combobox(top, textvariable=self.profile, state="readonly",
                                       width=43, values=p.CHOICES)
        self.controller.pack(side="left", padx=(6, 10), fill="x", expand=True)
        self.controller.bind("<<ComboboxSelected>>", lambda _: self.go(self.reset_page)
                             if self.profile.get() in (*p.SPECIAL, *cat.INDEX, p.MAKITA) else None)
        self.identify_btn = ttk.Button(top, text="Identify SBS", command=self.identify_profile)
        self.identify_btn.pack(side="right")

    def filter_controllers(self, event=None):
        names = p.GROUPS.get(self.family.get(), p.CHOICES)
        if self.controller_busy():
            self.family.current(0)
            self.controller.configure(values=p.CHOICES)
            return
        self.controller.configure(values=names)
        if self.profile.get() not in names:
            self.profile.set(names[0])
        if self.profile.get() in (*p.SPECIAL, p.MAKITA, *cat.INDEX):
            self.go(self.reset_page)

    def chip_guide(self):
        from chip_guide_ui import show
        return show(self.root,self.profile.get())

    def open_catalog(self):
        from workshop14 import open_workshop
        return open_workshop(self.root, self.profile.get(), self.select_record)

    def select_record(self, name):
        if self.ev is not None and self.ev.winfo_manager():
            self.switch_mode(0)
            if self.ev.winfo_manager():
                return False
        if self.controller_busy() or str(self.controller['state']) == 'disabled':
            messagebox.showinfo("Controller", "Finish the active operation before changing controllers.")
            return False
        group = next(key for key, names in p.GROUPS.items() if name in names)
        self.family.set(group)
        self.controller.configure(values=p.GROUPS[group])
        self.profile.set(name)
        self.go(self.reset_page)
        return True

    def controller_busy(self):
        return (self.board_busy or self.wz_running or self.monitoring or self.sc_running or self._reader_active()
                or getattr(getattr(self, 'scpi_test', None),'running',False)
                or getattr(getattr(self, 'ac', None),'state','')=='running'
                or getattr(getattr(self,'wake',None),'running',False))

    def show_record(self):
        self.profile_output(cat.details(self.profile.get()))

    def simulate_record(self, fault_present):
        self.profile_output(cat.rehearsal(self.profile.get(), fault_present))

    def open_smart(self):
        import ev_links
        import pack_status
        model = self.profile.get()
        if self.adapter is not None:
            return messagebox.showinfo('Smart BMS','Disconnect the top SBS adapter before switching interfaces.')
        self.switch_mode(1)
        if not self.ev or not self.ev.winfo_manager() or not self.ev.clear():
            return
        self.ev.kind.set('Other smart pack')
        self.ev.vehicle.set(model)
        self.ev.fields[0].set("RS-485" if model=="JK PB" else ev_links.UART if model in cat.DIRECT else "USB serial")
        self.ev.fields[1].set(dict(zip(cat.DIRECT, (ev_links.JBD, ev_links.DALY, pack_status.JK))).get(model,ev_links.CSV))
        for variable in self.ev.fields[2:]:
            variable.set('')
        self.ev.show(1)

    def record_buttons(self, add):
        from laptop_battery import open_reader
        model = self.profile.get()
        if model == cat.LAPTOP:
            add("Read laptop battery", lambda:open_reader(self.root, notify=self._notify_found))
        elif model == cat.DYSON:
            add("PICkit file service…", self.open_wizard)
            add("Open PICkit EEPROM read…", self.dyson_eeprom)
            add("Edit EEPROM (hex)…", self.dyson_hex)
            add("Clear fault log…", self.dyson_clear)
            add("Restore backup…", self.dyson_restore)
            add("Verify read-back…", self.dyson_verify)
            add("How to connect", lambda: self.profile_output(dyson.WIRING_PIC))
            add("LED codes", self.dyson_leds)
            add("Firmware", self.dyson_firmware)
            add("Check firmware file…", self.dyson_check_firmware)
        elif model == cat.DYSON_LINE:
            widget = add("Read Dyson", self.run_dyson)
            if widget is not None:
                self.dyson_btn = widget
            add("How to connect", lambda: self.profile_output(dyson.WIRING_LINE))
            add("Firmware", self.dyson_firmware)
            add("Check firmware file…", self.dyson_check_firmware)
        elif model == "Dyson V12 Detect Slim":
            add("Firmware", self.dyson_firmware)
            add("Check firmware file…", self.dyson_check_firmware)
            add("PCB / compatibility guide", self.chip_guide)
        else:
            if model in cat.SMART:
                add("Smart BMS setup", self.open_smart)
            add("Workshop & log", self.open_catalog)
            add("Simulate • fault persists", lambda:self.simulate_record(True))
            add("Simulate • no flag", lambda:self.simulate_record(False))
        add("Show evidence", self.show_record)

    def show_profiles(self):
        self.main_nb.select(self.info_nb)
        self.info_nb.select(self.profile_frame)

    def _profile_tab(self, nb):
        self.info_nb = nb
        self.profile_frame = tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="BMS profiles")
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Label(top, textvariable=self.profile).pack(side="left")
        ttk.Button(top, text="Chip guide", command=self.chip_guide).pack(side="left", padx=8)
        ttk.Button(top, text="Clear comparison", command=self.clear_profile).pack(side="right")
        ttk.Button(top, text="Save report", command=self.save_profile).pack(side="right")
        self.profile_note = ttk.Label(tab, wraplength=785, justify="left")
        self.profile_note.pack(anchor="w", pady=6)
        self.profile_buttons = ttk.Frame(tab)
        self.profile_buttons.pack(fill="x")
        self.profile_text = ScrolledText(tab, height=13, wrap="word", state="disabled")
        self.profile_text.pack(fill="both", expand=True, pady=6)

    def profile_changed(self):
        model = self.profile.get()
        previous = getattr(self, '_selected_profile', None)
        if previous and model != previous and self.controller_busy():
            self.profile.set(previous)
            self.family.current(0)
            self.controller.configure(values=p.CHOICES)
            messagebox.showinfo("Controller", "Stop active operations before changing controllers.")
            return
        if previous and model != previous and self.obi_verified:
            self.clear_obi_connection()
        if previous and model != previous and self.adapter is not None:
            self.disconnect()
        self._selected_profile = model
        self.update_connection_options()
        if model not in p.GROUPS.get(self.family.get(), p.CHOICES):
            self.family.current(0)
            self.controller.configure(values=p.CHOICES)
        self.wz_reset()
        self.clear_pack_chips()
        self.reset_txt.config(state="normal")
        self.fw_target.set("Makita OBI" if model == p.MAKITA else "SMBus bridge")
        self.clear_faults()
        self.clear_profile()
        self.service_txt.delete("1.0", "end")
        self.chip.set("bq40z50")
        for entry in (self.e_unseal, self.e_full, self.e_packid):
            entry.delete(0, "end")
        self.reset_sample()
        self.identify_btn.config(state="disabled" if model in (*p.NO_SBS, *p.OFFLINE) else "normal")
        # SBS status chips are not OBI data.
        if model == p.MAKITA:
            self.identify_btn.pack_forget()
            for lab in self.chips.values():
                lab.pack_forget()
        elif not self.identify_btn.winfo_manager():
            self.identify_btn.pack(side="left")
            for key,lab in self.chips.items():
                lab.pack(side="left",padx=(8 if key=="cells" else 2,2))
        self.legacy_service.pack_forget()
        self.alt_service.pack_forget()
        panel = self.legacy_service if model == p.DEFAULT else self.alt_service
        panel.pack(fill="both", expand=True)
        self.refresh_actions()
        bar = self.profile_buttons
        for child in bar.winfo_children():
            child.destroy()

        def button(text, call):
            widget = ttk.Button(bar, text=text, command=call)
            widget.pack(side="left", padx=2)
            return widget

        if model == p.DEFAULT:
            note = "Use Device Control for existing BQ40Z50 credentials and Reset for the R4 decoder. For other packs select the exact controller here first."
        elif model in p.SPECIAL:
            note = cat.status(model)
            self.record_buttons(button)
            self.show_record()
        elif model == p.MAKITA:
            note = ("Select the ArduinoOBI fixture port above, then Connect and Read LXT. "
                    "Standard LXT only; no XGT or F0513. The serial port is released after each operation.")
            self.obi_btn = button("Read LXT", self.run_obi)
            button("Clear errors after cell swap…", self.open_wizard)
            button("Demo", self.obi_demo)
        elif model == p.CUSTOM:
            note = "Offline only. Export cell groups as UTF-8 CSV. First line cell,mV then one row per group, e.g. 1,3710. Use integers and consecutive group numbers."
            button("Import CSV", self.import_cells)
        else:
            note = p.PROFILES[model] + ". Confirm the exact model and revision. "
            if model not in p.OFFLINE:
                note += "Use a confirmed SBS 0x0B pack only. "
                button("Read profile", self.read_profile)
            if model in p.PFS:
                button("Decode hex", self.decode_profile)
                button("Demo", self.demo_profile)
            if model in (*p.BLOCK, *p.LEGACY):
                button("Access status",self.security_check)
                button("Reseal…",lambda:self.security_check(True))
            if model in p.BLOCK:
                note += "Restart requires exact SBS name, clear status, zero current and an existing authorized session. "
                button("Device restart…", self.restart_profile)
            if model in SERVICE_CHIP:
                button("Cell replacement service…", self.open_wizard)
                note += "Cell replacement service: unseal, PF clear, reseal and test (TI manual " + p.PROFILES[model].split()[0] + "). "
            else:
                note += "Hardware PF clear unavailable for this profile."
        if model in cat.INDEX and model not in p.SPECIAL:
            button("Reset evidence", self.show_record)
            self.show_record()
        self.profile_note.config(text=cat.adapter(model)+"\n"+note)

    def refresh_actions(self):
        model = self.profile.get()
        sim = isinstance(self.adapter, adapters.SimAdapter)
        for panel in (self.reset_actions, self.service_actions):
            for child in panel.winfo_children():
                child.destroy()
            if model == p.DEFAULT and panel == self.service_actions:
                continue
            if model == p.DEFAULT:
                scope = "Verify R4 before reading faults. Cell replacement service is on the Service tab."
            elif model in p.SPECIAL:
                scope = cat.status(model)
            elif model == p.MAKITA:
                scope = "OBI telemetry, plus Clear errors after a cell swap in BMS profiles."
            elif model == p.CUSTOM:
                scope = "Offline cell analysis only. No hardware or reset."
            elif model in p.OFFLINE:
                scope = "Offline decoder where available; documented I²C service via compatible adapter."
            elif model in p.GENERIC:
                scope = "Standard SBS only on confirmed 0x0B packs. No controller-specific faults or reset."
            elif model in p.BLOCK:
                scope = "Experimental faults and access status. Restart requires a verified, authorized live session and clear checks."
            else:
                scope = "Experimental fault diagnostics. Device restart unavailable."
            ttk.Label(panel, text=model + " • " + scope, wraplength=770).pack(anchor="w")
            route=ttk.Frame(panel)
            route.pack(fill="x")
            ttk.Button(route,text="Chip guide",command=self.chip_guide).pack(side="right",padx=4)
            ttk.Label(route, text="Adapter  •  " + cat.adapter(model), foreground="#006c67",
                      wraplength=575).pack(anchor="w")

            def row():
                frame = ttk.Frame(panel)
                frame.pack(fill="x", pady=3)
                return frame

            def add(label, callback, enabled=True):
                ttk.Button(bar, text=label, command=callback,
                           state="normal" if enabled else "disabled").pack(side="left", padx=2)

            bar = row()
            if model in SERVICE_CHIP:
                chip=SERVICE_CHIP[model]
                live=manual.supported(self._kind(), chip, self.adapter)
                for label,action in (("Read service status","status"),("Unseal…","unseal"),("Full access…","fullaccess"),("Seal…","seal")):
                    add(label,lambda a=action:self.individual_service(a),live)
                bar=row()
                for label,action in (("Clear PF after repair…","pfclear"),("Device reset…","reset")):
                    add(label,lambda a=action:self.individual_service(a),live)
                bar=row()
            if model == p.DEFAULT:
                add("Cell replacement…", self.open_wizard)
                add("Read R4 faults", self.read_faults)
                add("Save fault report…", self.save_faults)
                add("Clear comparison", self.clear_faults)
                bar = row()
                for label, action in (("Simulate PF reset", "pfclear"),
                                      ("Simulate full service", "service")):
                    if sim:   # simulate buttons exist only on the simulated pack
                        add(label, lambda a=action: self.do_action(a, self.reset_txt))
                continue
            if model in p.SPECIAL:
                self.record_buttons(add)
                bar = row()
                add("Save report…", self.save_profile)
                continue
            if model in SERVICE_CHIP or model == p.MAKITA:
                add("Cell replacement…", self.open_wizard)
            if model in cat.INDEX:
                self.record_buttons(add)
                bar = row()
            if model == p.MAKITA:
                add("Read LXT…", self.show_profiles)
                add("Clear errors after repair…", self.open_wizard)
                add("Demo", self.obi_demo)
            elif model == p.CUSTOM:
                add("Import CSV", self.import_cells)
            elif model not in p.OFFLINE:
                add("Read profile", self.read_profile)
            if model in p.PFS:
                add("Decode hex", self.decode_profile)
                add("Demo", self.demo_profile)
            if model not in SERVICE_CHIP and model in (*p.BLOCK, *p.LEGACY):
                add("Access status", self.security_check)
                if panel == self.service_actions:
                    add("Reseal…", lambda: self.security_check(True))
            if model in p.BLOCK and model not in SERVICE_CHIP:
                add("Device restart…", self.restart_profile, bool(self.adapter) and not sim)
            bar = row()
            add("Save report…", self.save_profile)
            add("Clear comparison", self.clear_profile)

    def clear_profile(self):
        self.previous_profile = None
        self.profile_output("")

    def profile_output(self, text, source=None):
        model = self.profile.get()
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        report = ""
        if text:
            report = f"{diag.COPYRIGHT}\n{model}   {stamp}\n\n{text}"
        if source:
            previous = self.previous_profile
            self.previous_profile = (source, stamp, text)
            if previous and previous[0] == source:
                change = "unchanged" if previous[2] == text else "changed"
                report += f"\n\nPrevious ({previous[1]}) • {change}\n{previous[2]}"
        views = [self.profile_text, self.alt_text]
        if model != p.DEFAULT:
            views.append(self.reset_txt)
        for view in views:
            view.config(state="normal")
            view.delete("1.0", "end")
            view.insert("end", report)
            view.config(state="disabled")
        if model == p.DEFAULT:
            self.reset_txt.config(state="normal")

    def save_profile(self):
        report = self.profile_text.get("1.0", "end").strip()
        if not report:
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="Shubietah-BMS.txt")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as out:
                    out.write(report + "\n")
            except OSError as exc:
                messagebox.showerror("Report", str(exc))

    def _until_found(self, source, button, label, work, done=None):
        """Battery read rule: keep trying until a reading, then beep once, stop and show the data.
        work(cancelled, on_wait) returns the report text. Pressing the button again stops the search."""
        stop = threading.Event()
        self.searching = (source, stop)
        self.board_busy = True
        if button is not None:
            button.config(text="Stop")
        model = self.profile.get()
        self.profile_output("Searching… Press Stop to cancel.")

        def waiting(tries, why):
            def show():
                if self.searching and self.searching[1] is stop and self.profile.get() == model:
                    self.profile_output("Searching • attempt %d\n%s\nPress Stop to cancel." % (tries, why))
            self._post(show)

        def worker():
            found = False
            try:
                result = work(stop.is_set, waiting)
                found = True
            except Cancelled:
                result = "Stopped. No reading was taken."
            except Exception as exc:
                result = "No reading. " + str(exc)

            def finish():
                self.board_busy = False
                self.searching = None
                try:
                    if button is not None:
                        button.config(text=label)
                except tk.TclError:
                    pass
                if done is not None:
                    done(found)
                if self.profile.get() == model:
                    if found:
                        self._notify_found()
                    self.profile_output(result, source if found else None)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

    def run_obi(self):
        if getattr(self, "searching", None):
            return self.searching[1].set()
        port = self.selected_port()
        if self.adapter or self.controller_busy() or not port or self.obi_verified != port:
            return messagebox.showinfo("Makita", "Select the fixture port and Connect first.")
        button = getattr(self, "obi_btn", None)

        def work(cancelled, waiting):
            return port + "\n" + obi.read_until(port, cancelled, waiting)[0]

        def done(found):
            if self.profile.get() != p.MAKITA:
                return
            if found:
                self.status.configure(text="LXT read successful", foreground="#15803d")
                self.connection_note.configure(text=port + " • last read successful; serial port released")
            else:
                self.clear_obi_connection()
                self.status.configure(text="no LXT reading", foreground="#b45309")
        self._until_found("obi:" + port, button, "Read LXT", work, done)

    def run_dyson(self):
        if getattr(self, "searching", None):
            return self.searching[1].set()
        port = self.selected_port()
        if self.adapter or self.controller_busy() or not port:
            return messagebox.showinfo("Dyson", "Disconnect the top adapter, then choose the USB-serial port wired "
                                       "to the pack's data line in Device / port above.")
        if not messagebox.askyesno("Dyson", "Listen on %s at 115200 baud?\n\nOnly the adapter's RX (through 1 kΩ) "
                                   "and GND go to the pack. The app never transmits. Fit the pack to the vacuum, then "
                                   "pull the trigger or dock the vacuum. The read keeps listening until the pack "
                                   "answers, then beeps once, stops and shows the data." % port):
            return
        self._until_found("dyson:" + port, getattr(self, "dyson_btn", None), "Read Dyson",
                          lambda cancelled, waiting: dyson.listen_until(port, cancelled, waiting))

    def dyson_eeprom(self):
        path = filedialog.askopenfilename(title="PICkit EEPROM read", filetypes=[
            ("PICkit read", "*.hex *.HEX *.txt *.csv *.tsv *.bin *.BIN"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = dyson.load_eeprom(path)
            self.dyson_read = (path, data)
            self.profile_output("EEPROM read • " + os.path.basename(path) + "\n" + dyson.decode_eeprom(data),
                                "eeprom")
        except Exception as exc:
            self.profile_output("Cannot read this file. " + str(exc))

    def dyson_leds(self):
        self.profile_output(dyson.LED_GUIDE)

    def swd_programmer_setup(self):
        from swd_probe_ui import show
        return show(self.root)

    def dyson_firmware(self):
        """Firmware picker: bundled open firmware plus the owner's private library (stock files imported once
        from this computer, never bundled). Choosing a file shows how to write it; the app does not flash."""
        import dyson_library as lib
        library = lib.Library()
        win = tk.Toplevel(self.root)
        win.title("Dyson firmware")
        win.geometry("820x460")
        top = ttk.Frame(win, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Pack").pack(side="left")
        default = (lib.MODELS[0] if self.profile.get() == cat.DYSON else
                   lib.MODELS[3] if self.profile.get() == "Dyson V12 Detect Slim" else lib.MODELS[2])
        model = tk.StringVar(value=default)
        ttk.Combobox(top, textvariable=model, values=lib.MODELS, state="readonly", width=28).pack(side="left", padx=6)
        ttk.Label(win, wraplength=790, justify="left", padding=(8, 0), text=(
            "Bundled: open firmware the app may share. Your library: stock Dyson files you import from this computer "
            "into the app's private firmware library (Tools → Firmware library). Extract ZIP, RAR or 7z backups locally first; "
            "import only the image, never an executable or script. They stay on this computer and are "
            "never uploaded or shipped with the app. Choosing one copies it to " + library.folder + " for the "
            "PICkit or OpenOCD.")).pack(anchor="w")
        box = tk.Listbox(win, height=10)
        box.pack(fill="both", expand=True, padx=8, pady=6)
        items = []

        def refresh(*_):
            items[:] = library.choices(model.get())
            box.delete(0, "end")
            for item in items:
                box.insert("end", item["label"])
            if not items:
                box.insert("end", "Nothing for this pack yet. Import your stock file or choose another file.")
        model.trace_add("write", refresh)

        def ask_kind(path):
            kind = simpledialog.askstring("Import", "What is %s?\nType: stock firmware, stock EEPROM image, open "
                                          "firmware or other" % os.path.basename(path), parent=win)
            return (kind or "").strip().lower()

        def import_file():
            path = filedialog.askopenfilename(parent=win, title="Your stock Dyson file", filetypes=[
                ("Firmware or EEPROM", "*.hex *.HEX *.mot *.s19 *.srec *.elf *.bin"), ("All files", "*.*")])
            if not path:
                return
            try:
                try:
                    entry = library.import_file(path)
                except ValueError:
                    kind = ask_kind(path)
                    if kind not in lib.KINDS:
                        return
                    entry = library.import_file(path, model.get(), kind)
                if entry["model"] != model.get():
                    model.set(entry["model"])
                refresh()
                self.profile_output("Imported into your private firmware library: %s\nSHA-256 %s" % (entry["label"],
                                                                                                    entry["sha256"]))
            except Exception as exc:
                messagebox.showerror("Import", str(exc), parent=win)

        def use(choice):
            try:
                choice = library.ready(choice)
            except (OSError, ValueError) as exc:
                return messagebox.showerror("Firmware", str(exc), parent=win)
            self.profile_output(lib.steps_for(choice, model.get()))

        def use_selected():
            sel = box.curselection()
            if sel and sel[0] < len(items):
                use(items[sel[0]])

        def other_file():
            path = filedialog.askopenfilename(parent=win, title="Another firmware file", filetypes=[
                ("Firmware", "*.hex *.HEX *.mot *.s19 *.srec *.elf *.bin"), ("All files", "*.*")])
            if path:
                import hashlib
                with open(path, "rb") as f:
                    digest = hashlib.sha256(f.read()).hexdigest()
                use({"label": os.path.basename(path) + " (chosen file, not checked against the manifest)",
                     "kind": "other", "path": path, "sha256": digest})

        def upstream():
            import webbrowser
            assets = library.releases(model.get())
            dlg = tk.Toplevel(win)
            dlg.title("Dyson upstream firmware")
            dlg.geometry("700x370")
            ttk.Label(dlg, padding=8, wraplength=660, text=(
                "Open the upstream release or download a file, then import it locally. "
                "This does not program the pack. A matching hash identifies a file, not a safe or compatible battery.")).pack(fill="x")
            listing = tk.Listbox(dlg, height=6)
            listing.pack(fill="both", expand=True, padx=8)
            for asset in assets:
                listing.insert("end", asset["name"] + (" • publisher SHA-256 available" if asset.get("sha256")
                                                         else " • publisher SHA-256 unavailable"))
            if not assets:
                listing.insert("end", "No additional release assets; see the bundled firmware.")
            def selected():
                sel = listing.curselection()
                return assets[sel[0]] if sel and sel[0] < len(assets) else None
            def open_download():
                asset = selected()
                if asset:
                    webbrowser.open(asset["url"])
            def import_download():
                asset = selected()
                if not asset:
                    return
                if not asset.get("sha256") and not messagebox.askyesno("Unverified release",
                        "The publisher has not supplied a SHA-256. Import for reference only after obtaining "
                        "the file from the linked release. Do not treat it as verified firmware.", parent=dlg):
                    return
                path = filedialog.askopenfilename(parent=dlg, title="Select downloaded " + asset["name"])
                if not path:
                    return
                try:
                    entry = library.import_release(path, asset)
                    refresh()
                    messagebox.showinfo("Imported", entry["label"] + "\nSHA-256: " + entry["sha256"], parent=dlg)
                except (OSError, ValueError) as exc:
                    messagebox.showerror("Import", str(exc), parent=dlg)
            def references():
                for record in library.manifest.get("firmware", []):
                    if lib.model_of("firmware", record) == model.get() and record.get("pinout"):
                        webbrowser.open(record["pinout"])
                        return
            def research():
                records = library.references(model.get())
                self.profile_output("\n\n".join(item["project"] + "\n" + item["source"] + "\n" + item["status"]
                    for item in records) or "No additional research references for this family.")
            actions = ttk.Frame(dlg, padding=8)
            actions.pack(fill="x")
            ttk.Button(actions, text="Download selected", command=open_download).pack(side="left", padx=2)
            ttk.Button(actions, text="Import downloaded file", command=import_download).pack(side="left", padx=2)
            ttk.Button(actions, text="PCB photos / reference", command=references).pack(side="left", padx=2)
            ttk.Button(actions, text="Research sources", command=research).pack(side="left", padx=2)

        bar = ttk.Frame(win, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="Use selected", style="Accent.TButton", command=use_selected).pack(side="left", padx=2)
        ttk.Button(bar, text="Upstream releases…", command=upstream).pack(side="left", padx=2)
        ttk.Button(bar, text="SWD programmers…", command=lambda: self.swd_programmer_setup()).pack(side="left", padx=2)
        ttk.Button(bar, text="Import local…", command=import_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Use another file…", command=other_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Guide", command=lambda: self.profile_output(dyson.FIRMWARE_GUIDE)).pack(side="right", padx=2)
        self.dyson_picker = (win, model, box, items, refresh)
        refresh()

    def dyson_check_firmware(self):
        path = filedialog.askopenfilename(title="Replacement firmware file", filetypes=[
            ("Firmware", "*.hex *.HEX *.elf *.bin"), ("All files", "*.*")])
        if path:
            try:
                self.profile_output(dyson.check_firmware(path))
            except Exception as exc:
                self.profile_output("Cannot check this file. " + str(exc))

    def _dyson_ready(self):
        read = getattr(self, "dyson_read", None)
        if not read:
            messagebox.showinfo("Dyson", "Open the PICkit EEPROM read of this pack first.")
            return None
        if not self.accepted.get():
            messagebox.showwarning("Dyson", "Tick 'Authorised for this pack' first.")
            return None
        if len(read[1]) != dyson.EEPROM_SIZE:
            messagebox.showwarning("Dyson", "The read has %d bytes. Read all 256 EEPROM bytes again." % len(read[1]))
            return None
        return read

    def _dyson_backup(self, path, data):
        """Backup first: save the full read as .bin and .hex, then read the .bin back and compare."""
        stem = os.path.splitext(os.path.basename(path))[0]
        target = filedialog.asksaveasfilename(title="Save the EEPROM backup first", defaultextension=".bin",
                                              initialfile=stem + "-backup.bin")
        if not target:
            return None
        hex_path = os.path.splitext(target)[0] + ".hex"
        with open(target, "wb") as f:
            f.write(data)
        with open(hex_path, "w", encoding="ascii") as f:
            f.write(dyson.eeprom_hex(data))
        with open(hex_path, encoding="ascii") as f:
            hex_back = dyson.eeprom_from_hex(f.read())
        if dyson.load_eeprom(target) != data or hex_back != data:
            raise IOError("The backup did not read back the same. Nothing else was done.")
        return target

    def _dyson_write_file(self, stem, image, before, done_text):
        target = filedialog.asksaveasfilename(title="Save the file to program with the PICkit", defaultextension=".hex",
                                              initialfile=stem + ".hex")
        if not target:
            return
        with open(target, "w", encoding="ascii") as f:
            f.write(dyson.eeprom_hex(image))
        with open(target, encoding="ascii") as f:
            if dyson.eeprom_from_hex(f.read()) != image:
                raise IOError("The file did not read back the same. Do not program it.")
        self.dyson_expected = (image, before)
        self.profile_output(done_text % os.path.basename(target) + "\n\n" + dyson.WRITE_STEPS)

    def dyson_clear(self):
        read = self._dyson_ready()
        if not read:
            return
        path, data = read
        try:
            cleared = dyson.clear_fault_log(data)
        except ValueError as exc:
            return self.profile_output("Not done. " + str(exc))
        count = dyson.fault_count(data)
        if not count:
            return messagebox.showinfo("Dyson", "The fault log is already empty. Nothing to clear.")
        try:
            backup = self._dyson_backup(path, data)
            if not backup:
                return
            faults = [line for line in dyson.decode_eeprom(data).splitlines() if line.startswith("#")]
            if not messagebox.askyesno("Clear fault log", (
                    "CLEAR FAULT LOG (FU-Dyson-BMS, authorised servicing only)\n\nBackup saved: %s\n\n"
                    "These %d entries will be erased (EEPROM 0x20–0xFF set to FF, pointer 0x19 back to 0x20). Firmware "
                    "name and runtime counter stay:\n%s\n\nClearing the log does not repair anything. The firmware "
                    "checks cells, temperatures and current at every wake, so a fault that is still there comes back. "
                    "Fix the cause first.\n\nThe app makes a file; you write it with the PICkit, EEPROM only. Continue?")
                    % (os.path.basename(backup), count, "\n".join(faults[:12]))):
                return
            stem = os.path.splitext(os.path.basename(path))[0] + "-cleared"
            self._dyson_write_file(stem, cleared, data, "Cleared EEPROM saved as %s. Nothing was written to the pack yet.")
        except Exception as exc:
            self.profile_output("Not done. " + str(exc))

    def dyson_hex(self):
        read = self._dyson_ready()
        if not read:
            return
        path, data = read
        from hex_editor_ui import HexEditor

        def apply(edited, buf):
            try:
                backup = self._dyson_backup(path, data)
                if not backup:
                    return False
                if not messagebox.askyesno("Edited EEPROM", (
                        "EDITED EEPROM (authorised servicing only)\n\nBackup saved: %s\n\n%s\n\nOnly change bytes you "
                        "understand. Dyson's own layout is not public; a wrong value can stop the pack working until "
                        "you restore the backup.\n\nThe app makes a file; you write it with the PICkit, EEPROM only. "
                        "Continue?") % (os.path.basename(backup), buf.summary(12))):
                    return False
                stem = os.path.splitext(os.path.basename(path))[0] + "-edited"
                self._dyson_write_file(stem, edited, data, "Edited EEPROM saved as %s. Nothing was written to the pack yet.\n\n"
                                       + buf.summary())
            except Exception as exc:
                self.profile_output("Not done. " + str(exc))
                return False
        HexEditor(self.root, "Dyson PIC EEPROM • " + os.path.basename(path), data, apply,
                  "PIC16LF1847 data EEPROM, 256 bytes. FU-Dyson-BMS: 0x00–0x17 firmware name, 0x19 next log address, "
                  "0x1C–0x1F runtime, 0x20–0xFF fault log. Stock packs: layout not public. Edits stay in this window "
                  "until you press Apply.")

    def dyson_restore(self):
        read = self._dyson_ready()
        if not read:
            return
        path, data = read
        source = filedialog.askopenfilename(title="Backup of this pack, or a known-good EEPROM for the same PCB", filetypes=[
            ("EEPROM backup", "*.bin *.hex *.txt"), ("All files", "*.*")])
        if not source:
            return
        try:
            image = dyson.load_eeprom(source)
            if len(image) != dyson.EEPROM_SIZE:
                raise ValueError("The backup must hold all 256 EEPROM bytes")
            diff = dyson.changes(data, image)
            if not diff:
                return messagebox.showinfo("Dyson", "The backup is the same as the pack's EEPROM now. Nothing to restore.")
            import hashlib
            section, entry = dyson.known(None, hashlib.sha256(image).hexdigest())
            known_text = ""
            if section == "stock_eeprom":
                known_text = ("\n\nThis is the known-good stock EEPROM for PCB %s (%s, %s). Check the PCB number on "
                              "your board matches." % (entry["pcb"], entry["model"], entry["tag"]))
            now, then = dyson.stock_tag(data), dyson.stock_tag(image)
            if now and then and now != then:
                known_text += ("\n\nWARNING: the pack reports %s but the image is %s. Different Dyson firmware may "
                               "read this data differently." % (now, then))
            backup = self._dyson_backup(path, data)
            if not backup:
                return
            if not messagebox.askyesno("Restore EEPROM backup", (
                    "RESTORE EEPROM (authorised servicing only)\n\nCurrent EEPROM saved: %s\n\n%d bytes will change "
                    "to the values in %s.\n\nUse a backup from THIS pack, or a known-good stock image for the same PCB "
                    "number. On a stock pack this is the reported way to undo the 32-blink lockout without new "
                    "firmware, and only after the cells are fixed and balanced.\n\nThe app makes a file; you write it with the PICkit, "
                    "EEPROM only. Continue?%s") % (os.path.basename(backup), len(diff), os.path.basename(source),
                                                  known_text)):
                return
            stem = os.path.splitext(os.path.basename(path))[0] + "-restore"
            self._dyson_write_file(stem, image, data, "Restore file saved as %s. Nothing was written to the pack yet.")
        except Exception as exc:
            self.profile_output("Not done. " + str(exc))

    def dyson_verify(self):
        expected = getattr(self, "dyson_expected", None)
        if not expected:
            return messagebox.showinfo("Dyson", "Make a Clear fault log or Restore backup file first.")
        path = filedialog.askopenfilename(title="New PICkit read after writing", filetypes=[
            ("PICkit read", "*.hex *.HEX *.txt *.csv *.tsv *.bin *.BIN"), ("All files", "*.*")])
        if not path:
            return
        try:
            got = dyson.load_eeprom(path)
            ok, text = dyson.verify_readback(expected[0], got, expected[1])
            self.dyson_read = (path, got)
            if ok:
                self._notify_found()
            self.profile_output(text + "\n\n" + dyson.decode_eeprom(got))
        except Exception as exc:
            self.profile_output("Cannot verify. " + str(exc))


    def makita_clear(self):
        port = self.selected_port()
        if self.adapter or self.board_busy or not port:
            return messagebox.showinfo("Makita", "Disconnect the top adapter and select an idle OBI port.")
        if not self.accepted.get():
            return messagebox.showwarning("Makita", "Tick 'Authorised for this pack' (top right) first. Untick it before the next pack.")
        if not messagebox.askyesno("Makita", "CLEAR ERRORS (Makita LXT, authorised servicing only)\n\n"
                                   "Only after the faulty cells are replaced and all cells are within 0.1 V. "
                                   "The app reads the pack, sends test mode + clear errors (from the open-battery-information "
                                   "project, MIT) and reads the lock state again. Makita packs have no unseal or seal step.\n\n"
                                   "Clearing the error does not repair a fault. Test the pack in a charger and under load "
                                   "before use.\n\nRun on " + port + "?"):
            return
        self.board_busy = True
        self.profile_output("Clearing LXT errors…")
        def worker():
            try:
                r = obi.clear_errors(port, True)
                result = "\n".join(r["log"] + ["Source: " + r["source"]])
            except Exception as exc:
                result = "Not done. " + str(exc)
            def finish():
                self.board_busy = False
                self.profile_output(result)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

    def individual_service(self, action):
        model=self.profile.get()
        chip=SERVICE_CHIP.get(model)
        if model==p.DEFAULT and self.chip.get()=="tibqcustom":
            chip="tibqcustom"
        if self.controller_busy() or not manual.supported(self._kind(),chip,self.adapter):
            return messagebox.showinfo("Service","Connect a compatible idle adapter first. See Chip guide.")
        if action!="status" and not self.accepted.get():
            return messagebox.showwarning("Service","Confirm Authorized for this pack first.")
        target=self.adapter
        sim=isinstance(target,adapters.SimAdapter)
        if sim and chip in ("bq30z554","bq78z100","bq28z610"):
            ident=(target,chip)
            if getattr(self,"_manual_demo_ident",None)!=ident:
                self._manual_demo_ident=ident
                self._manual_demo=adapters.SimAdapter(swapped=chip in ("bq30z554","bq78z100"),hmac=chip=="bq30z554")
            target=self._manual_demo
        if not messagebox.askyesno("Service",("SIMULATED: " if sim else "Confirm exact controller, firmware, fixture and OEM permission.\n\n")+core.SVC[chip]["name"]+" — "+action+"?",default="no"):
            return
        try:
            keys={}
            if action in ("unseal","fullaccess"):
                c=core.SVC[chip]
                name="unseal" if action=="unseal" else "full"
                if sim and c.get("auth")=="hmac":
                    keys[name+"_key"]=adapters.SimAdapter.DEMO_HMAC_KEY
                elif sim and c.get("needs_keys"):
                    keys[name]=[0x1234,0x5678] if name=="unseal" else [0xFFFF,0xFFFF]
                else:
                    typed=simpledialog.askstring("Service","Enter the pack's own "+name+" key ("+("32 hex digits" if c.get("auth")=="hmac" else "two 16-bit words")+")",show="*")
                    if not typed:
                        return
                    if c.get("auth")=="hmac":
                        keys[name+"_key"]=core.parse_key128(typed)
                    else:
                        keys[name]=core.parse_key(typed)
            repaired=False
            if action in ("pfclear","reset"):
                from service_wizard import precheck_verdict
                from bms_gauges import gauge_for
                gauge=gauge_for(target,core.SVC[chip])
                try:
                    cells=adapters.read_cells(gauge)
                except Exception:
                    cells=[]
                def word(cmd):
                    try:
                        v=gauge.read_word(cmd)
                        return None if v in (None,0xFFFF) else v
                    except Exception:
                        return None
                t,cur=word(8),word(10)
                checks=precheck_verdict(cells,None if t is None else t/10-273.15,None if cur is None else cur-65536 if cur&32768 else cur)
                if any(ok is False for ok,_ in checks):
                    raise ValueError("Failed pre-check: "+"; ".join(text for ok,text in checks if ok is False))
                repaired=messagebox.askyesno("Pre-checks","\n".join(text for _,text in checks)+"\n\nConfirm fault repaired, missing readings independently measured, matched balanced cells and isolated pack at rest. No charger or load connected.",default="no")
                if not repaired:
                    return
            result=manual.individual(target,chip,action,keys,repair_confirmed=repaired)
            text=("SIMULATED • " if sim else "")+core.SVC[chip]["name"]+"\n"+action+" readback: "+result["mode"]+"\nPFStatus 0x%08X\nSafetyStatus 0x%08X\nOperationStatus 0x%08X"%(result["pf"],result["safety"],result["op"])
            self.update_lock_chip(result["mode"])
            self.set_chip("pf","PF: clear" if not result["pf"] else "PF: active","good" if not result["pf"] else "warn")
        except Exception as exc:
            text="Not confirmed. "+str(exc)
        if model==p.DEFAULT:
            self.reset_txt.configure(state="normal")
            self.reset_txt.delete("1.0","end")
            self.reset_txt.insert("end",text)
            self.service_txt.delete("1.0","end")
            self.service_txt.insert("end",text)
        else:
            self.profile_output(text)

    def _service_keys(self, chip):
        """Keys for the service: typed in the Service tab, or asked for here. Never stored unless the user saves them."""
        import bms_core as core
        c = core.SVC[chip]
        if c.get("auth") == "hmac":
            got = {}
            for name, label in (("unseal_key", "unseal"), ("full_key", "full-access")):
                text = simpledialog.askstring("Service", "%s: the pack's 128-bit %s key (32 hex digits).\n"
                                              "The TI manual prints no default key." % (c["name"], label))
                if not text:
                    return None
                got[name] = core.parse_key128(text)
            return got
        keys = self._collect_keys() if self.profile.get() == p.DEFAULT else {}
        if c.get("needs_keys") and not keys.get("unseal"):
            for name, label in (("unseal", "unseal"), ("full", "full-access")):
                text = simpledialog.askstring("Service", "%s: the pack's %s key (two 16-bit words, e.g. 1234 5678)."
                                              % (c["name"], label))
                if not text:
                    return None
                keys[name] = core.parse_key(text)
        return keys

    def cell_service(self):
        chip = SERVICE_CHIP.get(self.profile.get())
        if self.profile.get() == p.DEFAULT:
            chip = getattr(self, "svc_chip", None) and self.svc_chip.get() or chip
            if self.chip.get() == "tibqcustom":
                chip = "tibqcustom"
        if not chip:
            return messagebox.showinfo("Service", "No documented service for this controller.")
        if not self.accepted.get():
            return messagebox.showwarning("Service", "Tick 'Authorised for this pack' (top right) first. Untick it before the next pack.")
        if not self._need_adapter() or not messagebox.askyesno("Service", SERVICE_WARNING):
            return
        target = self.adapter
        demo = isinstance(self.adapter, adapters.SimAdapter) and chip in ("bq30z554", "bq78z100", "bq28z610")
        try:
            if demo:
                # simulated pack of the right kind; the SHA-1 demo uses the simulator's own non-real key
                target = adapters.SimAdapter(swapped=chip in ("bq30z554", "bq78z100"), hmac=chip == "bq30z554")
                k = adapters.SimAdapter.DEMO_HMAC_KEY
                keys = ({"unseal_key": k, "full_key": k} if chip == "bq30z554"
                        else {"unseal": [0x1234, 0x5678], "full": [0xFFFF, 0xFFFF]})
            else:
                keys = self._service_keys(chip)
        except ValueError as exc:
            return messagebox.showerror("Service", str(exc))
        if keys is None:
            return
        out = self.service_txt if self.profile.get() == p.DEFAULT else None
        def worker():
            try:
                r = svc.run_cell_service(target, chip, keys)
                text = "\n".join(r["log"] + ["", "Result: " + ("DONE, gauge reports clean and SEALED" if r["done"]
                                                                  else "NOT finished"), "Source: " + r["source"]])
                done = r["done"]
            except Exception as exc:
                text = "Not done. " + str(exc)
                done = False
            def finish():
                if done:
                    self.update_lock_chip("SEALED")
                    self.set_chip("pf", "PF: clear", "good")
                if out is not None:
                    out.delete("1.0", "end")
                    out.insert("end", text)
                else:
                    self.profile_output(text)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

    def obi_demo(self):
        payload = bytearray(29)
        for pos, value in enumerate([19750, 3952, 3948, 3951, 3949, 3950, 0, 2250, 2300]):
            payload[pos*2:pos*2+2] = value.to_bytes(2, "little")
        self.profile_output("SIMULATED\n" + obi.render("demo", "DEMO", bytes(40), payload), "demo")

    def import_cells(self):
        path = filedialog.askopenfilename(filetypes=[("Cell CSV", "*.csv")])
        if path:
            try:
                if os.path.getsize(path) > 65536:
                    raise ValueError("Expected a small cell table")
                with open(path, encoding="utf-8-sig", newline="") as stream:
                    self.profile_output("Imported • " + os.path.basename(path) + "\n" + p.cell_csv(stream), "csv")
            except Exception as exc:
                self.profile_output("No cell result. " + str(exc))

    def profile_ready(self, polling=False):
        if self.profile.get() in p.SPECIAL:
            return False
        if not self._need_adapter(polling=polling):
            return False
        if (self.sc_running or self.monitoring or (self.reg_cont.get() and not polling) or self.board_busy
                or getattr(self.scpi_test, "running", False) or getattr(self.ac, "state", "") == "running"
                or getattr(getattr(self, "wake", None), "running", False)):
            messagebox.showinfo("Busy", "Stop polling, scripts and bench tests first.")
            return False
        return True

    def identify_profile(self):
        if self.profile.get() in (*p.NO_SBS, *p.OFFLINE):
            return messagebox.showinfo("Identification", "This profile does not use the SBS reader.")
        if self.adapter and not isinstance(self.adapter, adapters.SimAdapter) and self._kind() in ("cp2112","usbiss"):
            return messagebox.showinfo("DeviceName", "Use the Uno SMBus bridge for variable-length DeviceName. Select a verified controller manually for word reads.")
        if not self.profile_ready() or not messagebox.askyesno("SBS", "Read DeviceName on a confirmed SBS 0x0B pack?"):
            return
        try:
            name = self.adapter.read_block(0x21).strip(b"\0 ").decode("ascii")
            hint = p.suggest(name)
            if hint and hint != self.profile.get():
                if messagebox.askyesno("SBS identification", f"DeviceName {name!r} suggests {hint}. "
                                       "Verify the board and revision independently. Switch profile?"):
                    self.profile.set(hint)
            messagebox.showinfo("SBS identification", f"DeviceName {name!r}\nPossible match • {hint or 'unknown'}"
                                f"\nSelected • {self.profile.get()}\nDeviceName cannot verify the revision.")
        except Exception as exc:
            messagebox.showwarning("SBS identification", "DeviceName unavailable. Check the chip marking. " + str(exc))

    def demo_profile(self):
        model = self.profile.get()
        self.profile_output("SIMULATED\n" + p.decode(model, 1, 2, 0x6000 if model in p.LEGACY else 0x0300), "demo")

    def decode_profile(self):
        model = self.profile.get()
        width = 4 if model in p.LEGACY else 8
        value = simpledialog.askstring(model, "Paste SafetyStatus PFStatus OperationStatus as three %d-digit hex numbers, most significant digit first." % width)
        if value is None:
            return
        try:
            self.profile_output("OFFLINE\n" + p.decode(model, *p.parse_hex(value, width)), "hex")
        except ValueError as exc:
            self.profile_output("Cannot decode. " + str(exc))

    def read_profile(self):
        model = self.profile.get()
        if not self.profile_ready():
            return
        if isinstance(self.adapter, adapters.SimAdapter) and model in p.PFS:
            return self.demo_profile()
        if not messagebox.askyesno(model, "Confirm the exact controller, revision and SBS 0x0B address. "
                                   "This reads diagnostic registers and may send manufacturer read selectors."):
            return
        try:
            self.profile_output(self.adapter.name + "\n" + p.live(self.adapter, model), "sbs")
        except Exception as exc:
            self.profile_output("Unavailable. No fault conclusion. " + str(exc))

    def restart_profile(self):
        model = self.profile.get()
        if not self.profile_ready():
            return
        if not self.accepted.get() or isinstance(self.adapter, adapters.SimAdapter):
            return messagebox.showinfo(model, "Requires the authorized service checkbox and a real compatible adapter.")
        if not messagebox.askyesno(model, "Restart %s once on an isolated service fixture? Confirm exact firmware and OEM permission. "
                                   "Detach all loads and chargers. Output state may change. This cannot clear PF." % model):
            return
        try:
            self.profile_output(p.restart(self.adapter, model, True))
        except Exception as exc:
            self.profile_output("Restart unconfirmed. " + str(exc))

    def allow_legacy_service(self):
        if hasattr(self, "profile") and self.profile.get() != p.DEFAULT:
            messagebox.showinfo("Controller", "Selected profile " + self.profile.get() +
                                ". BQ40Z50 service actions require a verified BQ40Z50 pack.")
            return False
        return True
