"""Diagnose > This laptop: read the battery of the computer the app runs on (no adapter), read-only.

Follows the app's read rule: Read battery keeps trying until a reading arrives, beeps once, stops and shows it.
"""
import os
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import host_battery as hb
import host_firmware as hf
from diagnose_ui import jobs_root, job_name

INK, GOOD, WARN, SLATE = "#16334a", "#15803d", "#b45309", "#475569"
RETRY_S = 1.0


class HostBatteryUI:
    host_reader = staticmethod(hb.read_all)   # replaced in the self-test

    def _tab_host_battery(self, nb):
        page = self.host_page = ttk.Frame(nb, padding=(10, 6))
        nb.add(page, text="This laptop")
        ttk.Label(page, text="This laptop's battery", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(page, foreground=SLATE, wraplength=820, justify="left",
                  text="Reads the battery of the computer this app runs on, through Windows or Linux. No adapter is "
                       "needed and nothing is written to the battery. The laptop's embedded controller reads the "
                       "gauge, so you see what it passes on.").pack(anchor="w")
        bar = ttk.Frame(page)
        bar.pack(fill="x", pady=6)
        ttk.Button(bar, text="Read battery", style="Accent.TButton", command=self.host_read).pack(side="left")
        ttk.Button(bar, text="Stop", command=self.host_stop).pack(side="left", padx=4)
        ttk.Button(bar, text="Save report…", command=self.host_save).pack(side="left")
        ttk.Button(bar, text="Extract firmware data…", command=self.host_extract).pack(side="left", padx=4)
        if os.name == "nt":
            ttk.Button(bar, text="Windows battery report…", command=self.host_powercfg).pack(side="left")
        self.host_ec = tk.BooleanVar(value=False)
        if os.name != "nt":
            ttk.Checkbutton(bar, variable=self.host_ec, text="Include EC RAM (Linux, root)").pack(side="left", padx=8)
        self.host_status = ttk.Label(page, text="Press Read battery.", foreground=SLATE)
        self.host_status.pack(anchor="w")
        pick = ttk.Frame(page)
        pick.pack(fill="x", pady=(4, 0))
        ttk.Label(pick, text="Battery:").pack(side="left")
        self.host_pick = ttk.Combobox(pick, state="readonly", width=40)
        self.host_pick.pack(side="left", padx=4)
        self.host_pick.bind("<<ComboboxSelected>>", lambda _: self._host_show())
        body = ttk.Frame(page)
        body.pack(fill="both", expand=True, pady=4)
        grid = tk.Frame(body, bg="white", padx=12, pady=8, highlightthickness=1, highlightbackground="#cbd9e3")
        grid.pack(side="left", fill="y")
        self.host_fields = {}
        for row, (key, label) in enumerate(hb.FIELDS):
            tk.Label(grid, text=label, bg="white", fg=SLATE, anchor="w").grid(row=row, column=0, sticky="w", padx=(0, 12))
            val = tk.Label(grid, text="—", bg="white", fg=INK, anchor="w", font=("TkDefaultFont", 10, "bold"))
            val.grid(row=row, column=1, sticky="w")
            self.host_fields[key] = val
        raw = ttk.Frame(body)
        raw.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ttk.Label(raw, text="Everything the OS returned").pack(anchor="w")
        self.host_text = tk.Text(raw, wrap="none", height=18, font=("TkFixedFont", 9))
        sb = ttk.Scrollbar(raw, command=self.host_text.yview)
        self.host_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.host_text.pack(fill="both", expand=True)
        self.host_batteries, self.host_gen, self.host_running, self.host_saved = [], 0, False, None

    # ---- read rule: keep trying, beep once, stop, show ----
    def host_read(self):
        if self.host_running:
            return
        self.host_gen += 1
        gen, self.host_running = self.host_gen, True
        inbox = queue.Queue()      # the worker never touches Tk; the main loop drains this
        self.host_status.config(text="Looking for the battery…", foreground=WARN)

        def loop():
            attempt = 0
            while gen == self.host_gen:
                attempt += 1
                why = "no battery answered yet"
                try:
                    found = self.host_reader()
                    if any(hb.has_data(b) for b in found):
                        return inbox.put(("found", found, attempt))
                    if found:
                        why = "battery listed but no values yet"
                except Exception as exc:  # noqa: BLE001
                    why = str(exc)
                inbox.put(("wait", "Looking for the battery… attempt %d, %s (%s)." % (
                    attempt, time.strftime("%H:%M:%S"), why), attempt))
                stop = time.time() + RETRY_S
                while time.time() < stop and gen == self.host_gen:
                    time.sleep(0.05)

        def drain():
            if gen != self.host_gen:
                return
            try:
                while True:
                    kind, data, attempt = inbox.get_nowait()
                    if kind == "found":
                        return self._host_found(data, attempt)
                    self.host_status.config(text=data, foreground=WARN)
            except queue.Empty:
                pass
            self.root.after(50, drain)

        threading.Thread(target=loop, daemon=True).start()
        self.root.after(50, drain)
        return gen

    def host_stop(self):
        if self.host_running:
            self.host_gen += 1
            self.host_running = False
            self.host_status.config(text="Stopped. Press Read battery to try again.", foreground=SLATE)

    def _host_found(self, batteries, attempt=1):
        self.host_running = False
        self.host_gen += 1
        self.host_batteries = batteries
        self._notify_found()          # one beep, muted with the app's sound setting
        names = ["%s — %s" % (b["name"], b.get("model") or b.get("manufacturer") or "battery") for b in batteries]
        self.host_pick.config(values=names)
        self.host_pick.current(next((i for i, b in enumerate(batteries) if hb.has_data(b)), 0))
        self._host_show()
        note = "Read complete at %s after %d attempt%s." % (time.strftime("%H:%M:%S"), attempt, "" if attempt == 1 else "s")
        self.host_saved = None
        if getattr(self, "auto_job", None) is not None and self.auto_job.get():
            self.host_saved = self._host_job_save()
            if self.host_saved:
                note += " Saved to the job folder."
                self.refresh_recent()
        self.host_status.config(text=note, foreground=GOOD)

    def _host_show(self):
        b = self.host_batteries[self.host_pick.current()] if self.host_batteries else None
        for key, lab in self.host_fields.items():
            lab.config(text=hb.text_value(b, key) if b else "—")
        if b and b.get("health_pct") is not None:
            self.host_fields["health"].config(fg=GOOD if b["health_pct"] >= 80 else WARN)
        self.host_text.delete("1.0", "end")
        self.host_text.insert("1.0", hb.to_text([b]) if b else "")

    # ---- saving and extraction ----
    def _host_job_save(self):
        b = next((x for x in self.host_batteries if hb.has_data(x)), None)
        if not b:
            return None
        folder = jobs_root() / ("laptop-" + job_name({"ManufacturerName": b.get("manufacturer"),
                                                      "DeviceName": b.get("model"), "SerialNumber": b.get("serial")}))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / ("laptop-battery-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
            path.write_text("Result: laptop battery read, health %s\n" % hb.text_value(b, "health")
                            + hb.to_text(self.host_batteries), encoding="utf-8")
            return path
        except OSError:
            return None

    def host_save(self):
        if not self.host_batteries:
            return messagebox.showinfo("This laptop", "Read the battery first.")
        path = filedialog.asksaveasfilename(title="Save laptop battery report", defaultextension=".txt",
                                            initialfile="laptop-battery-%s.txt" % time.strftime("%Y%m%d-%H%M"),
                                            filetypes=[("Text", "*.txt"), ("JSON", "*.json")])
        if path:
            Path(path).write_text(hb.to_json(self.host_batteries) if path.lower().endswith(".json")
                                  else hb.to_text(self.host_batteries), encoding="utf-8")

    def host_extract(self, dest=None):
        """Read-only: OS reading, ACPI battery tables, optional EC RAM, and the note on the gauge's own firmware."""
        if dest is None:
            folder = filedialog.askdirectory(title="Folder for the extracted battery data")
            if not folder:
                return None
            dest = Path(folder) / ("laptop-battery-extract-" + time.strftime("%Y%m%d-%H%M%S"))
        batteries = self.host_batteries
        if not batteries:
            try:
                batteries = self.host_reader()
            except Exception:  # noqa: BLE001
                batteries = []
        text = hf.extract(dest, batteries, include_ec=self.host_ec.get())
        self.host_text.delete("1.0", "end")
        self.host_text.insert("1.0", "Saved in %s\n\n%s" % (dest, text))
        self.host_status.config(text="Extraction saved in %s" % dest, foreground=GOOD)
        return dest

    def host_powercfg(self):  # pragma: no cover - Windows only
        path = filedialog.asksaveasfilename(title="Save Windows battery report", defaultextension=".html",
                                            initialfile="battery-report.html", filetypes=[("HTML", "*.html")])
        if not path:
            return
        try:
            hb.battery_report(path)
            self.host_status.config(text="Windows battery report saved: %s" % path, foreground=GOOD)
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning("This laptop", "powercfg could not write the report: %s" % exc)
