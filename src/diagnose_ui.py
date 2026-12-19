"""Diagnose > Diagnosis: one read-only pass that turns the SBS registers into a plain verdict, plus a per-pack
job folder where diagnosis and service reports are saved automatically."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox

import bms_sbs as sbs

INK, GOOD, WARN, BAD, SLATE = "#16334a", "#15803d", "#b45309", "#b91c1c", "#475569"
ALARMS = {"OCA": "Over-charge alarm", "TCA": "Terminate-charge alarm", "OTA": "Over-temperature alarm",
          "TDA": "Terminate-discharge alarm", "RCA": "Remaining-capacity alarm", "RTA": "Remaining-time alarm"}
CELL_LOW_MV, SPREAD_WARN_MV, SPREAD_BAD_MV = 3000, 50, 100


def diagnose(rows):
    """Read-only verdict from SBS rows. Returns {level: ok|warn|bad, verdict, findings: [(level, text)], next}."""
    d = {r["name"]: r for r in rows if r.get("ok")}
    val = lambda k: d[k]["value"] if k in d else None  # noqa: E731
    if not d or all(k not in d for k in ("Voltage", "BatteryStatus", "Temperature")):
        return {"level": "bad", "verdict": "Gauge not answering",
                "findings": [("bad", "No standard SBS register answered at address 0x0B.")],
                "next": "Check the wiring (Connect > Adapter & wiring). A deeply discharged pack may need a wake "
                        "supply (Charge & test > Charge / discharge)."}
    f = []
    cells = [(i, val("Cell%dVoltage" % i)) for i in range(1, 5) if val("Cell%dVoltage" % i)]
    bal = sbs.imbalance(cells)
    next_step = ""
    if bal["delta"] is not None:
        low_n, low_mv = bal["low"]
        if low_mv < CELL_LOW_MV:
            f.append(("bad", "Cell %d is at %d mV, below %d mV." % (low_n, low_mv, CELL_LOW_MV)))
            next_step = "Replace or carefully recover cell %d, then use Service > Cell replacement." % low_n
        level = "bad" if bal["delta"] > SPREAD_BAD_MV else "warn" if bal["delta"] > SPREAD_WARN_MV else "ok"
        f.append((level, "Cells %s mV, spread %d mV (%s)." % (", ".join(str(v) for _, v in cells), bal["delta"],
                                                             bal["label"])))
        if level != "ok" and not next_step:
            next_step = "Check cell %d (lowest). A large spread usually means a weak cell." % low_n
    else:
        f.append(("warn", "Cell voltages not readable through this adapter."))
    status = val("BatteryStatus")
    pf_sign = False
    if status is not None:
        on = sbs.set_flags(status, sbs.STATUS_BITS)
        alarms = [ALARMS[a] for a in on if a in ALARMS]
        if alarms:
            f.append(("warn", "Alarms set: " + ", ".join(alarms) + "."))
        code = sbs.SBS_ERRORS.get(status & 15, "unknown")
        if status & 15:
            f.append(("warn", "SBS error code: %s." % code))
        rsoc, cv, cc = val("RelativeStateOfCharge"), val("ChargingVoltage"), val("ChargingCurrent")
        if cv == 0 and cc == 0 and rsoc is not None and rsoc < 95 and "FC" not in on:
            pf_sign = True
            f.append(("bad", "The gauge asks for no charge (ChargingVoltage and ChargingCurrent are 0) at %d %%: "
                             "typical of a permanent failure or an active protection." % rsoc))
            next_step = ("Read the exact fault flags in Service > Reset (Read R4 faults or the profile reader). "
                         "If the cells were replaced and are matched, use Service > Cell replacement.")
    temp = val("Temperature")
    if temp is not None:
        f.append(("ok" if 0 <= temp <= 50 else "warn", "Temperature %.1f °C." % temp))
    health = sbs.health_estimate(val("FullChargeCapacity"), val("DesignCapacity"), val("CycleCount"))
    if health["pct"] is not None:
        level = "ok" if health["pct"] >= 80 else "warn"
        f.append((level, "Capacity health %.0f %% (%s, estimate), %s cycles." % (
            health["pct"], health["label"], val("CycleCount") if val("CycleCount") is not None else "?")))
    for note in sbs.summary_notes(rows):
        if note.startswith("Note:"):
            f.append(("warn", note[6:]))
    worst = "bad" if any(l == "bad" for l, _ in f) else "warn" if any(l == "warn" for l, _ in f) else "ok"
    verdict = {"ok": "Pack reads OK", "warn": "Pack reads with warnings",
               "bad": "Permanent failure or protection suspected" if pf_sign else "Cell problem found"}[worst]
    if worst == "ok":
        next_step = "Optional: a capacity test in Charge & test to confirm the health estimate."
    return {"level": worst, "verdict": verdict, "findings": f, "next": next_step or "Review the warnings above."}


def jobs_root():
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "Shubietah BMS jobs"


def job_name(rows_or_values):
    """Folder name from maker, device and serial, e.g. SIMMAKER-SIM-4S1P-2037."""
    d = {r["name"]: r.get("text") for r in rows_or_values if r.get("ok")} if isinstance(rows_or_values, list) \
        else rows_or_values
    parts = [d.get("ManufacturerName"), d.get("DeviceName"), d.get("SerialNumber")]
    name = "-".join(str(p).strip() for p in parts if p and str(p).strip() not in ("n/a", ""))
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return name or "pack-" + time.strftime("%Y%m%d-%H%M")


def recent_jobs(root=None, limit=5):
    root = Path(root or jobs_root())
    if not root.is_dir():
        return []
    out = []
    for job in root.iterdir():
        files = sorted((p for p in job.glob("*.txt")), key=lambda p: p.stat().st_mtime) if job.is_dir() else []
        if files:
            last = files[-1]
            first = next((ln for ln in last.read_text(encoding="utf-8", errors="replace").splitlines()
                          if ln.startswith("Verdict:") or ln.startswith("Result:")), "")
            out.append((last.stat().st_mtime, job, first))
    return sorted(out, reverse=True)[:limit]


def open_folder(path):
    path = str(path)
    if os.name == "nt":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class DiagnoseUI:
    def _tab_diagnosis(self, nb):
        page = self.diagnosis_page = ttk.Frame(nb, padding=(10, 6))
        nb.add(page, text="Diagnosis")
        ttk.Label(page, text="Diagnosis", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(page, text="One read-only pass over the standard SBS registers. Nothing is written to the battery.",
                  foreground=SLATE).pack(anchor="w")
        bar = ttk.Frame(page)
        bar.pack(fill="x", pady=6)
        ttk.Button(bar, text="Diagnose now", style="Accent.TButton", command=self.run_diagnosis).pack(side="left")
        self.auto_job = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, variable=self.auto_job, text="Save reports to the pack's job folder").pack(side="left", padx=10)
        ttk.Button(bar, text="Open job folder", command=self.open_job).pack(side="left")
        self.dx_box = tk.Frame(page, bg="white", padx=14, pady=10, highlightthickness=2, highlightbackground="#cbd9e3")
        self.dx_box.pack(fill="both", expand=True, pady=4)
        self.job_dir = None
        self._dx_draw(None)

    def _dx_draw(self, result):
        for child in self.dx_box.winfo_children():
            child.destroy()
        if not result:
            tk.Label(self.dx_box, text="Connect, then press Diagnose now (or Start diagnosis on Home).", bg="white",
                     fg=SLATE).pack(anchor="w")
            return
        color = {"ok": GOOD, "warn": WARN, "bad": BAD}[result["level"]]
        self.dx_box.config(highlightbackground=color)
        tk.Label(self.dx_box, text=result["verdict"], bg="white", fg=color,
                 font=("TkDefaultFont", 15, "bold")).pack(anchor="w")
        for level, text in result["findings"]:
            mark = {"ok": "✔", "warn": "!", "bad": "✖"}[level]
            tk.Label(self.dx_box, text="%s  %s" % (mark, text), bg="white", anchor="w", justify="left", wraplength=780,
                     fg={"ok": INK, "warn": WARN, "bad": BAD}[level]).pack(fill="x", pady=1)
        tk.Label(self.dx_box, text="Next: " + result["next"], bg="white", fg=INK, anchor="w", justify="left",
                 wraplength=780, font=("TkDefaultFont", 10, "bold")).pack(fill="x", pady=(10, 2))
        row = tk.Frame(self.dx_box, bg="white")
        row.pack(anchor="w", pady=4)
        ttk.Button(row, text="Overview", command=lambda: self.go(self.summary_page)).pack(side="left")
        ttk.Button(row, text="Registers", command=lambda: self.go(self.register_page)).pack(side="left", padx=4)
        ttk.Button(row, text="Faults (Reset page)", command=lambda: self.go(self.reset_page)).pack(side="left")
        ttk.Button(row, text="Cell replacement", command=self.open_wizard).pack(side="left", padx=4)
        if result.get("saved"):
            tk.Label(self.dx_box, text="Saved: " + result["saved"], bg="white", fg=SLATE, anchor="w").pack(fill="x")

    def run_diagnosis(self):
        if self.offline_profile():
            return self.show_profiles()
        if not self.adapter:
            self.connect()
            if not self.adapter:
                return
        if not self.profile_ready():
            return
        self.reg_once()
        rows = list(getattr(self, "reg_rows", []) or [])
        result = diagnose(rows)
        self.job_dir = jobs_root() / job_name(rows) if rows else None
        if self.auto_job.get() and self.job_dir and any(r.get("ok") for r in rows):
            result["saved"] = str(self.save_job_file("diagnosis", self.dx_text(result, rows)))
        self._dx_draw(result)
        self.go(self.diagnosis_page)
        self.refresh_recent()
        return result

    def dx_text(self, result, rows):
        lines = ["Shubietah Battery BMS Analyzer: diagnosis (read-only)", time.strftime("%Y-%m-%d %H:%M:%S"),
                 "Controller profile: " + self.profile.get(), "", "Verdict: " + result["verdict"], ""]
        lines += ["- " + text for _, text in result["findings"]] + ["", "Next: " + result["next"], "", sbs.to_text(rows)]
        return "\n".join(lines) + "\n"

    def save_job_file(self, kind, text):
        """Write a report into the current pack's job folder; returns the path (None if there is no job)."""
        if not self.job_dir:
            return None
        try:
            self.job_dir.mkdir(parents=True, exist_ok=True)
            path = self.job_dir / ("%s-%s.txt" % (kind, time.strftime("%Y%m%d-%H%M%S")))
            path.write_text(text, encoding="utf-8")
            return path
        except OSError as exc:
            messagebox.showwarning("Job folder", "Could not save the report: %s" % exc)
            return None

    def refresh_recent(self):
        box = getattr(self, "recent_box", None)
        if box is None:
            return
        for child in box.winfo_children():
            child.destroy()
        jobs = recent_jobs()
        if not jobs:
            ttk.Label(box, text="No jobs yet. Diagnosis and service reports are saved in %s." % jobs_root(),
                      foreground=SLATE, wraplength=800).pack(anchor="w")
            return
        for when, job, line in jobs:
            row = ttk.Frame(box)
            row.pack(fill="x", pady=1)
            ttk.Button(row, text="Open", command=lambda j=job: open_folder(j)).pack(side="right")
            ttk.Label(row, text="%s   %s   %s" % (time.strftime("%d %b %H:%M", time.localtime(when)), job.name, line)
                      ).pack(side="left", fill="x", expand=True)

    def open_job(self):
        target = self.job_dir if self.job_dir and self.job_dir.is_dir() else jobs_root()
        target.mkdir(parents=True, exist_ok=True)
        open_folder(target)
