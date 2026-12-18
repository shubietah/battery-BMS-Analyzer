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
import bms_obi as obi
import hw_firmware as hw


class ProfileUI:
    def _profile_tab(self, nb):
        self.board_busy = False
        self.profile = tk.StringVar(value=p.DEFAULT)
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="BMS profiles")
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Label(top, text="Controller").pack(side="left")
        pick = ttk.Combobox(top, textvariable=self.profile, state="readonly", width=32, values=p.CHOICES)
        pick.pack(side="left", padx=6)
        pick.bind("<<ComboboxSelected>>", lambda _: self.profile_changed())
        ttk.Button(top, text="Identify SBS device", command=self.identify_profile).pack(side="left")
        ttk.Button(top, text="Save report", command=self.save_profile).pack(side="right")
        self.profile_note = ttk.Label(tab, wraplength=785, justify="left")
        self.profile_note.pack(anchor="w", pady=6)
        self.profile_buttons = ttk.Frame(tab)
        self.profile_buttons.pack(fill="x")
        self.profile_text = ScrolledText(tab, height=13, wrap="word", state="disabled")
        self.profile_text.pack(fill="both", expand=True, pady=6)
        self.profile_changed()

    def profile_changed(self):
        model = self.profile.get()
        self.profile_output("")
        bar = self.profile_buttons
        for child in bar.winfo_children():
            child.destroy()

        def button(text, call):
            ttk.Button(bar, text=text, command=call).pack(side="left", padx=2)

        if model == p.DEFAULT:
            note = "Use Device Control for existing BQ40Z50 credentials and Reset for the R4 decoder. For other packs select the exact controller here first."
        elif model == p.MAKITA:
            note = ("Use an OBI LXT fixture, not SMBus. Disconnect the top adapter. In Tools → Hardware firmware choose "
                    "Makita OBI, then select the matching serial port here. Standard LXT only. No XGT or F0513.")
            self.obi_port = ttk.Combobox(bar, width=18)
            self.obi_port.pack(side="left")
            button("Ports", self.scan_obi)
            button("Read LXT", self.run_obi)
            button("Demo", self.obi_demo)
            self.scan_obi()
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
            note += "No live PF clear. BQ40Z50 service actions do not apply here."
        self.profile_note.config(text=note)

    def profile_output(self, text):
        self.profile_text.config(state="normal")
        self.profile_text.delete("1.0", "end")
        if text:
            self.profile_text.insert("end", "%s\n%s   %s\n\n%s" %
                                     (diag.COPYRIGHT, self.profile.get(), datetime.now(timezone.utc).isoformat(timespec="seconds"), text))
        self.profile_text.config(state="disabled")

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

    def scan_obi(self):
        ports, why = hw.list_ports()
        self.obi_port["values"] = [item["port"] for item in ports]
        if why:
            self.profile_output(why)

    def run_obi(self):
        port = self.obi_port.get().strip()
        if self.adapter or self.board_busy or not port:
            return messagebox.showinfo("Makita", "Disconnect the top adapter and select an idle OBI port.")
        if not messagebox.askyesno("Makita", "Confirm a dedicated ArduinoOBI LXT fixture on " + port + "?"):
            return
        self.board_busy = True
        self.profile_output("Reading LXT…")
        def worker():
            try:
                result = port + "\n" + obi.read(port)
            except Exception as exc:
                result = "No valid LXT result. " + str(exc)
            def finish():
                self.board_busy = False
                if self.profile.get() == p.MAKITA:
                    self.profile_output(result)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

    def obi_demo(self):
        payload = bytearray(29)
        for pos, value in enumerate([19750, 3952, 3948, 3951, 3949, 3950, 0, 2250, 2300]):
            payload[pos*2:pos*2+2] = value.to_bytes(2, "little")
        self.profile_output("SIMULATED\n" + obi.render("demo", "DEMO", bytes(40), payload))

    def import_cells(self):
        path = filedialog.askopenfilename(filetypes=[("Cell CSV", "*.csv")])
        if path:
            try:
                if os.path.getsize(path) > 65536:
                    raise ValueError("Expected a small cell table")
                with open(path, encoding="utf-8-sig", newline="") as stream:
                    self.profile_output("Imported • " + os.path.basename(path) + "\n" + p.cell_csv(stream))
            except Exception as exc:
                self.profile_output("No cell result. " + str(exc))

    def profile_ready(self):
        if not self._need_adapter():
            return False
        if (self.sc_running or self.monitoring or self.reg_cont.get() or self.board_busy
                or getattr(self.scpi_test, "running", False) or getattr(self.ac, "state", "") == "running"
                or getattr(getattr(self, "wake", None), "running", False)):
            messagebox.showinfo("Busy", "Stop polling, scripts and bench tests first.")
            return False
        return True

    def identify_profile(self):
        if self.profile.get() in (p.MAKITA, p.CUSTOM, *p.OFFLINE):
            return messagebox.showinfo("Identification", "This profile does not use the SBS reader.")
        if not self.profile_ready() or not messagebox.askyesno("SBS", "Read DeviceName on a confirmed SBS 0x0B pack?"):
            return
        try:
            name = self.adapter.read_block(0x21).strip(b"\0 ").decode("ascii")
            hint = p.suggest(name)
            self.profile_output("SBS DeviceName %r\nPossible match %s\nVerify the PCB and firmware before selecting. No profile changed."
                                % (name, hint or "unknown"))
        except Exception as exc:
            self.profile_output("DeviceName unavailable. Check the chip marking. " + str(exc))

    def demo_profile(self):
        model = self.profile.get()
        self.profile_output("SIMULATED\n" + p.decode(model, 1, 2, 0x6000 if model in p.LEGACY else 0x0300))

    def decode_profile(self):
        model = self.profile.get()
        width = 4 if model in p.LEGACY else 8
        value = simpledialog.askstring(model, "Paste SafetyStatus PFStatus OperationStatus as three %d-digit hex numbers, most significant digit first." % width)
        if value is None:
            return
        try:
            self.profile_output("OFFLINE\n" + p.decode(model, *p.parse_hex(value, width)))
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
            self.profile_output(self.adapter.name + "\n" + p.live(self.adapter, model))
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
