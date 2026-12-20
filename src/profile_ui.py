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
import bms_service as svc
import hw_firmware as hw
import manual_service as manual
import bms_core as core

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
    def _controller_bar(self):
        self.board_busy = False
        self.profile = tk.StringVar(value=p.DEFAULT)
        top = ttk.Frame(self.root, padding=(6, 0))
        top.pack(fill="x")
        ttk.Label(top, text="Controller").pack(side="left")
        self.family = ttk.Combobox(top, state="readonly", width=13, values=("All families", *p.GROUPS))
        self.family.current(0)
        self.family.pack(side="left", padx=(5,0))
        self.family.bind("<<ComboboxSelected>>", self.filter_controllers)
        self.controller = ttk.Combobox(top, textvariable=self.profile, state="readonly", width=34, values=p.CHOICES)
        self.controller.pack(side="left", padx=6)
        self.controller.bind("<<ComboboxSelected>>", lambda _: self.go(self.reset_page)
                             if self.profile.get() in (*p.SPECIAL, *cat.INDEX, p.MAKITA) else None)
        self.identify_btn = ttk.Button(top, text="Identify SBS device", command=self.identify_profile)
        self.identify_btn.pack(side="left")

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
        if len(self.mode_buttons) < 2:
            return messagebox.showinfo("EV Workshop", "EV Workshop is disabled in this session.")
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
            add("Read laptop battery", lambda:open_reader(self.root))
        elif model == cat.DYSON:
            add("PICkit file service…", self.open_wizard)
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
        self.identify_btn.config(state="disabled" if model in (p.CUSTOM, p.MAKITA, *p.OFFLINE, *p.SPECIAL) else "normal")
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
            ttk.Button(bar, text=text, command=call).pack(side="left", padx=2)

        if model == p.DEFAULT:
            note = "Use Device Control for existing BQ40Z50 credentials and Reset for the R4 decoder. For other packs select the exact controller here first."
        elif model in p.SPECIAL:
            note = cat.status(model)
            self.record_buttons(button)
            self.show_record()
        elif model == p.MAKITA:
            note = ("Select the ArduinoOBI fixture port above, then Connect and Read LXT. "
                    "Standard LXT only; no XGT or F0513. The serial port is released after each operation.")
            button("Read LXT", self.run_obi)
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

    def run_obi(self):
        port = self.selected_port()
        if self.adapter or self.controller_busy() or not port or self.obi_verified != port:
            return messagebox.showinfo("Makita", "Select the fixture port and Connect first.")
        self.board_busy = True
        self.profile_output("Reading LXT…")
        def worker():
            try:
                result = port + "\n" + obi.read(port)
                source = "obi:" + port
            except Exception as exc:
                source = None
                result = "No valid LXT result. " + str(exc)
            def finish():
                self.board_busy = False
                if self.profile.get() == p.MAKITA:
                    if source:
                        self.status.configure(text="LXT read successful",foreground="#15803d")
                        self.connection_note.configure(text=port+" • last read successful; serial port released")
                    else:
                        self.clear_obi_connection()
                        self.status.configure(text="communication error",foreground="#b45309")
                    self.profile_output(result, source)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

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
        if self.profile.get() in (p.MAKITA, p.CUSTOM, *p.OFFLINE, *p.SPECIAL):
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
