"""Connection → Adapter recovery: CP2112 Recovery Center window page (issue #74).

All rules live in cp2112_recovery; this page only asks the operator and shows results. Steps run on a worker
thread so the window stays responsive; one step at a time.
"""
import json
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cp2112_recovery as rc

TITLE = "Adapter recovery"


class Cp2112RecoveryPage(ttk.Frame):
    def __init__(self, nb, app, hid_module=None):
        super().__init__(nb, padding=8)
        nb.add(self, text=TITLE)
        self.app, self._hid = app, hid_module
        self.rows, self.session, self.backup, self.last = [], None, None, None
        self.busy = False
        self.results = queue.Queue()
        ttk.Label(self, text="CP2112 Recovery Center", font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        ttk.Label(self, wraplength=860, justify="left", foreground="#006c67", text=(
            "Inspect and recover a CP2112 USB-to-SMBus adapter, including non-standard IDs 89C4:001D and 45EB:1451. "
            "Pick the device yourself; nothing is sent until it answers as a CP2112 (part 0x0C). The one-time "
            "programmable USB identity, strings and lock byte are read only and never written. Disconnect the adapter "
            "in the top bar first.")).pack(anchor="w", pady=(2, 6))
        self.buttons = []
        for row_items in ((("Scan USB HID", self.scan), ("Validate & read report", self.inspect),
                           ("Save backup…", self.save_backup), ("Verify against backup", self.verify),
                           ("Voltage test (0x0B / 0x09)", self.voltage)),
                          (("Cancel stuck transfer…", self.cancel), ("Reset adapter…", self.reset),
                           ("Save as verified profile", self.save_profile), ("Export diagnostics…", self.export),
                           ("Advanced OTP lock…", self.otp_lock))):
            bar = ttk.Frame(self)
            bar.pack(fill="x")
            for text, cmd in row_items:
                b = ttk.Button(bar, text=text, command=cmd)
                b.pack(side="left", padx=(0, 4), pady=2)
                self.buttons.append(b)
        self.devices = ttk.Treeview(self, columns=("id", "known", "product", "serial", "iface"), show="headings",
                                    height=4, selectmode="browse")
        for col, label, w in (("id", "VID:PID", 90), ("known", "Known CP2112 ID", 110), ("product", "Product", 260),
                              ("serial", "Serial", 120), ("iface", "Interface", 70)):
            self.devices.heading(col, text=label)
            self.devices.column(col, width=w, anchor="w")
        self.devices.pack(fill="x", pady=4)
        self.devices.bind("<<TreeviewSelect>>", lambda e: self._forget_session())
        self.status_label = ttk.Label(self, text="No device selected.", foreground="#b45309")
        self.status_label.pack(anchor="w")
        con = ttk.LabelFrame(self, text="Advanced HID console (read-only feature reports and allow-listed requests)",
                             padding=6)
        con.pack(fill="x", pady=4)
        self.c_action = tk.StringVar(value="get")
        self.c_id = tk.StringVar(value="05")
        self.c_payload = tk.StringVar(value="")
        ttk.Combobox(con, textvariable=self.c_action, values=("get", "out"), width=5, state="readonly").pack(side="left")
        ttk.Label(con, text="Report 0x").pack(side="left", padx=(6, 0))
        ttk.Entry(con, textvariable=self.c_id, width=4).pack(side="left")
        ttk.Label(con, text="Payload (hex)").pack(side="left", padx=(6, 2))
        ttk.Entry(con, textvariable=self.c_payload, width=30).pack(side="left")
        b = ttk.Button(con, text="Send", command=self.console)
        b.pack(side="left", padx=4)
        self.buttons.append(b)
        ttk.Label(self, text="Console never sends 0x01 reset, 0x02/0x04 GPIO, 0x06 configuration, 0x14 SMBus "
                  "writes or 0x20-0x24 one-time programmable reports.", foreground="#6b7280",
                  wraplength=860).pack(anchor="w")
        self.out = tk.Text(self, height=16, wrap="word")
        self.out.pack(fill="both", expand=True)

    # ---- helpers ----
    def hid(self):
        if self._hid is None:
            import hid  # hidapi; optional dependency
            self._hid = hid
        return self._hid

    def write(self, text):
        self.out.insert("end", text.rstrip() + "\n")
        self.out.see("end")

    def _forget_session(self):
        if self.session:
            self.session.close()
        self.session = None
        cand = self.selected()
        self.status_label.configure(text=("Selected %s, not validated yet." % cand["usb_id"]) if cand else "No device selected.",
                             foreground="#b45309")

    def selected(self):
        sel = self.devices.selection()
        if not sel:
            return None
        return self.rows[int(sel[0])]

    def _session(self):
        cand = self.selected()
        if not cand:
            raise rc.Refused("Pick one device from the list first (Scan USB HID).")
        if self.session is None or self.session.candidate.get("path") != cand["path"]:
            self.session = rc.Session(self.hid(), cand, app_holds_adapter=self.app.adapter is not None)
        elif self.app.adapter is not None:
            raise rc.Refused("Disconnect the adapter in the top bar first; recovery needs the adapter to itself.")
        return self.session

    def _run(self, label, work, done):
        if self.busy:
            return
        self.busy = True
        for b in self.buttons:
            b.state(["disabled"])
        self.write("… " + label)

        def job():
            try:
                self.results.put((True, work()))
            except Exception as exc:
                self.results.put((False, exc))
            finally:
                if self.session:
                    self.session.close()

        def poll():
            if self.results.empty():
                self.after(100, poll)
                return
            ok, value = self.results.get()
            self.busy = False
            for b in self.buttons:
                b.state(["!disabled"])
            if ok:
                done(value)
            else:
                kind = "Refused" if isinstance(value, rc.Refused) else "Failed"
                self.write("%s: %s" % (kind, value))
        threading.Thread(target=job, daemon=True).start()
        self.after(100, poll)

    def _opened(self, fn):
        s = self._session()

        def work():
            s.open()
            s.validated = None
            s.identify()        # every step re-validates part 0x0C first
            return fn(s)
        return work

    # ---- actions ----
    def scan(self):
        try:
            self.rows = rc.inventory(self.hid())
        except ImportError:
            return self.write("The hidapi package is not installed; the Windows release includes it.")
        except Exception as exc:
            return self.write("Scan failed: %s" % exc)
        self._forget_session()
        self.devices.delete(*self.devices.get_children())
        for i, r in enumerate(self.rows):
            self.devices.insert("", "end", iid=str(i), values=(r["usb_id"], "yes" if r["known_cp2112_id"] else "no",
                                                              r["product"] or "(no product string)", r["serial"],
                                                              r["interface"] if r["interface"] is not None else ""))
        self.write("Found %d vendor HID interface(s). Nothing was sent to them. Pick one." % len(self.rows))

    def inspect(self):
        def done(snap):
            self.last = snap
            d = snap.get("decoded", {})
            self.status_label.configure(text="Validated CP2112 %s, revision %d." % (snap["device"]["usb_id"], snap["revision"]),
                                 foreground="#15803d")
            self.write(json.dumps({"part": "0x0C", "revision": snap["revision"], "smbus": d.get("smbus"),
                                   "usb_configuration": d.get("usb"), "lock": d.get("lock"),
                                   "strings": {k: d.get(k) for k in ("manufacturer_string", "product_string",
                                                                     "serial_string")},
                                   "errors": snap["errors"]}, indent=1))
        try:
            self._run("validating and reading reports", self._opened(lambda s: s.snapshot()), done)
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def save_backup(self):
        if not self.last:
            return self.write("Read the report first (Validate & read report).")
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json", title="Save CP2112 backup",
                                            initialfile="cp2112-%s-backup.json" % self.last["device"]["usb_id"].replace(":", ""))
        if path:
            rc.save_json(self.last, path)
            self.backup = self.last
            self.write("Backup saved: %s" % path)

    def verify(self):
        if not self.backup:
            return self.write("Save a backup first; verification compares a new read with it.")

        def done(snap):
            self.last = snap
            cmp = rc.compare_snapshots(self.backup, snap)
            self.write("Readback: %s" % ("one-time programmable reports unchanged" if cmp["otp_unchanged"] else
                                         "CHANGED %s / not read %s" % (cmp["changed"], cmp["not_read"])))
        try:
            self._run("reading back", self._opened(lambda s: s.snapshot()), done)
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def voltage(self):
        def done(r):
            self.write("Voltage test: raw %s → %d mV (%s)" % (r["raw"], r["millivolts"],
                                                           "plausible" if r["plausible"] else "check wiring/pack"))
        try:
            self._run("voltage test at 100 kHz, address 0x0B, command 0x09",
                      self._opened(lambda s: s.voltage_test()), done)
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def cancel(self):
        if not messagebox.askyesno("Cancel transfer", "Send CP2112 Cancel Transfer (report 0x17) to the selected "
                                   "adapter? This only stops a stuck SMBus transfer.", parent=self):
            return
        try:
            self._run("cancel transfer", self._opened(lambda s: s.cancel_transfer(rc.CONFIRM_CANCEL)),
                      lambda r: self.write("Cancel sent; %d stale report(s) discarded." % r["discarded_reports"]))
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def reset(self):
        if not self.backup:
            return self.write("Save a backup before a reset.")
        if not messagebox.askyesno("Reset adapter", "Reset the selected CP2112 (report 0x01)? It disconnects and "
                                   "reconnects; volatile SMBus settings return to defaults. One-time programmable "
                                   "settings are not changed. Continue?", parent=self):
            return

        def done(r):
            self.rows = rc.inventory(self.hid())
            self.write("Reset done; device found again and re-validated (revision %d). Use Verify against backup." %
                       r["revalidated"]["revision"])
        try:
            self._run("reset and reconnect", self._opened(lambda s: s.soft_reset(rc.CONFIRM_RESET)), done)
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def save_profile(self):
        if not self.last:
            return self.write("Validate the adapter first.")
        try:
            row = rc.save_profile(self.last)
        except (rc.RecoveryError, OSError) as exc:
            return self.write("Not saved: %s" % exc)
        self.write("Saved verified adapter %s (rev %d). Enter %s in Device / port to use it." %
                   (row["usb_id"], row["revision"], row["usb_id"]))

    def export(self):
        if not self.last:
            return self.write("Validate the adapter first.")
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json", title="Export diagnostics",
                                            initialfile="cp2112-diagnostics.json")
        if path:
            rc.export_diagnostics(self.session or rc.Session(self.hid(), self.selected()), self.last, path,
                                  {"backup_taken": bool(self.backup)})
            self.write("Diagnostics saved: %s" % path)

    def console(self):
        try:
            rid = int(self.c_id.get().strip().replace("0x", ""), 16)
            payload = bytes.fromhex(self.c_payload.get().replace(",", " "))
        except ValueError:
            return self.write("Report ID and payload must be hexadecimal.")
        action = self.c_action.get()
        try:
            self._run("console %s 0x%02X" % (action, rid),
                      self._opened(lambda s: s.console(action, rid, payload)),
                      lambda r: self.write(json.dumps(r)))
        except rc.RecoveryError as exc:
            self.write("Refused: %s" % exc)

    def otp_lock(self):
        cand = self.selected()
        if not cand:
            return self.write("Pick one device first (Scan USB HID).")
        if self.app.adapter is not None:
            return self.write("Refused: disconnect the adapter in the top bar first.")
        OtpLockDialog(self, rc.Session(self.hid(), cand))


class OtpLockDialog(tk.Toplevel):
    """Advanced OTP Hardware Lock: separate, off by default, fields unticked, typed confirmation, one write."""

    def __init__(self, page, session):
        super().__init__(page)
        import cp2112_otp_lock as ol
        from pathlib import Path
        import theme
        self.ol, self.page, self.session = ol, page, session
        self.flow = ol.LockWorkflow(session, Path(theme.settings_path()).parent / "cp2112-backups")
        self.title("Advanced OTP hardware lock (permanent)")
        self.transient(page.winfo_toplevel())
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, foreground="#b91c1c", wraplength=640, justify="left", text=(
            "For NEW CP2112 adapters only. Locking clears bits of the adapter's one-time-programmable lock byte: the "
            "selected USB identity fields can then never be changed again, by this app or any other tool. It cannot "
            "be undone. The USB identity values themselves are not changed. Clone behaviour and compatibility with "
            "vendor tools (for example BE2Works) are unverified, and locking does not protect against changes in any "
            "software's licensing or authentication.")).pack(anchor="w")
        state = "Physical writes: ENABLED for bench validation" if ol.writes_allowed() else \
            "Physical writes: disabled in this build (bench validation on a sacrificial adapter pending)"
        ttk.Label(body, text=state, foreground="#b45309").pack(anchor="w", pady=(6, 6))
        ttk.Button(body, text="1. Validate and back up identity", command=self.prepare).pack(anchor="w")
        self.info = ttk.Label(body, text="", wraplength=640, justify="left")
        self.info.pack(anchor="w", pady=4)
        self.fields = {}
        box = ttk.LabelFrame(body, text="2. Fields to lock (none selected)", padding=6)
        box.pack(fill="x")
        for i, name in enumerate(ol.FIELDS):
            var = tk.BooleanVar(value=False)
            cb = ttk.Checkbutton(box, text=name, variable=var, state="disabled")
            cb.grid(row=i // 4, column=i % 4, sticky="w", padx=4)
            self.fields[name] = (var, cb)
        ttk.Button(body, text="3. Show confirmation text", command=self.plan).pack(anchor="w", pady=(6, 0))
        self.phrase = ttk.Label(body, text="", font=("TkFixedFont", 10, "bold"))
        self.phrase.pack(anchor="w", pady=4)
        self.typed = tk.StringVar()
        ttk.Entry(body, textvariable=self.typed, width=70).pack(anchor="w")
        self.go_btn = ttk.Button(body, text="4. Lock permanently", command=self.execute)
        self.go_btn.state(["disabled"])
        self.go_btn.pack(anchor="w", pady=6)
        self.typed.trace_add("write", lambda *_: self.go_btn.state(
            ["!disabled"] if self.flow.planned and self.typed.get() == self.flow.planned["phrase"] else ["disabled"]))
        self.result = ttk.Label(body, text="", wraplength=640, justify="left")
        self.result.pack(anchor="w")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        self.session.close()
        self.destroy()

    def prepare(self):
        try:
            self.session.open()
            rec = self.flow.prepare()
        except rc.RecoveryError as exc:
            return self.info.configure(text="Refused: %s" % exc)
        lock = rec["decoded_lock"]
        self.info.configure(text="%s rev %d • VID %s PID %s • already locked: %s\nBackup: %s" % (
            rec["usb_id"], rec["revision"], rec["decoded_usb"]["vid"], rec["decoded_usb"]["pid"],
            ", ".join(lock["locked_or_customised"]) or "none", self.flow.backup_path))
        for name, (var, cb) in self.fields.items():
            var.set(False)
            cb.configure(state="normal" if name in lock["programmable"] else "disabled")

    def plan(self):
        chosen = [n for n, (var, _) in self.fields.items() if var.get()]
        try:
            p = self.flow.plan(chosen)
        except rc.RecoveryError as exc:
            return self.phrase.configure(text="Refused: %s" % exc)
        self.typed.set("")
        self.phrase.configure(text=p["phrase"])

    def execute(self):
        try:
            r = self.flow.execute(self.typed.get())
        except rc.RecoveryError as exc:
            return self.result.configure(text="Refused: %s" % exc, foreground="#b45309")
        colour = {"locked": "#15803d", "failed": "#b45309"}.get(r["result"], "#b91c1c")
        self.result.configure(text="%s: %s Run the voltage test to check SMBus still works." %
                              (r["result"].upper(), r["detail"]), foreground=colour)
        self.go_btn.state(["disabled"])
        self.page.write("OTP lock: %s — %s" % (r["result"], r["detail"]))
