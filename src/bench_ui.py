"""Bench testing > Pack bench tools: analog board check, cell resistance, capacity test, history and PDF report.

Works with any pack, also ones with no data line. Nothing is sent to a pack from this page.
"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import analog_board as ab
import bench_tools as bt

TITLE = "Pack bench tools"
VALIDATION = ("Bench functions use your instruments and typed readings. Analog board limits come from the chip "
              "maker's published ranges. Physical validation on real packs is pending for every 1.8.0 function.")


class PackBench(ttk.Frame):
    def __init__(self, nb, app=None, history=None):
        super().__init__(nb, padding=8)
        nb.add(self, text=TITLE)
        self.app = app
        self.history = history or bt.History()
        ttk.Label(self, text=TITLE, font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        ttk.Label(self, text="For any pack, also packs with no data line. Readings come from your meter, load and "
                             "charger. Nothing is written to the pack.", foreground="#006c67", wraplength=820).pack(anchor="w")
        top = ttk.Frame(self)
        top.pack(fill="x", pady=6)
        ttk.Label(top, text="Pack ID (serial or your job number)").pack(side="left")
        self.pack_id = ttk.Combobox(top, width=30, postcommand=lambda: self.pack_id.configure(values=self._packs()))
        self.pack_id.pack(side="left", padx=6)
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self._analog()
        self._ir()
        self._capacity()
        self._report()

    def _packs(self):
        try:
            return self.history.packs()
        except (OSError, ValueError):
            return []

    def _out(self, parent, height=12):
        box = ScrolledText(parent, height=height, wrap="word", state="disabled")
        box.pack(fill="both", expand=True, pady=(6, 0))
        return box

    @staticmethod
    def _show(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    def _entry(self, grid, row, label, width=40):
        ttk.Label(grid, text=label).grid(row=row, column=0, sticky="w", pady=2)
        e = ttk.Entry(grid, width=width)
        e.grid(row=row, column=1, sticky="w", padx=6)
        return e

    def _save(self, kind, values, note=""):
        pack = self.pack_id.get().strip()
        if not pack:
            return "Type a Pack ID to keep this reading in the pack history."
        self.history.add(pack, kind, values, note)
        return f"Saved to the history of {pack}."

    # ---- analog board ----
    def _analog(self):
        page = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(page, text="Analog board check")
        ttk.Label(page, wraplength=800, text="For boards with only a protection chip (Roborock robot packs, Shark "
                  "RVBAT850, many stick vacuums and scooters). Measure with the pack outside the device.").pack(anchor="w")
        grid = ttk.Frame(page)
        grid.pack(anchor="w", pady=4)
        ttk.Label(grid, text="Protection chip").grid(row=0, column=0, sticky="w")
        self.chip = ttk.Combobox(grid, state="readonly", width=38, values=[c["name"] for c in ab.CHIPS.values()])
        self.chip.current(len(ab.CHIPS) - 1)
        self.chip.grid(row=0, column=1, sticky="w", padx=6)
        self.cells = self._entry(grid, 1, "Cell taps, lowest first (V or mV)")
        self.b = self._entry(grid, 2, "B+ to B- (V)", 12)
        self.p = self._entry(grid, 3, "P+ to P- output (V)", 12)
        self.ov = self._entry(grid, 4, "Exact over-charge limit, if known (V)", 12)
        self.od = self._entry(grid, 5, "Exact over-discharge limit, if known (V)", 12)
        ttk.Button(page, text="Check board", style="Accent.TButton", command=self.run_analog).pack(anchor="w")
        self.analog_out = self._out(page)

    def run_analog(self):
        try:
            key = list(ab.CHIPS)[self.chip.current()]
            cells = ab.parse_mv(self.cells.get())
            findings = ab.check(cells, ab.parse_one(self.b.get()), ab.parse_one(self.p.get()), key,
                                ab.parse_one(self.ov.get()), ab.parse_one(self.od.get()))
        except ValueError as exc:
            return messagebox.showerror(TITLE, str(exc), parent=self)
        spread = max(cells) - min(cells)
        note = self._save("analog board check", {"cells_mv": cells, "spread_mv": spread, "chip": ab.CHIPS[key]["name"]})
        self._show(self.analog_out, ab.text(findings) + "\n\n" + note)
        return findings

    # ---- cell resistance ----
    def _ir(self):
        page = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(page, text="Cell resistance")
        ttk.Label(page, wraplength=800, text="Measure every cell at rest, then under a steady load. Type the load "
                  "current from your load or a clamp meter. The result compares cells with each other; makers give "
                  "the limit for a new cell in its datasheet.").pack(anchor="w")
        grid = ttk.Frame(page)
        grid.pack(anchor="w", pady=4)
        self.ir_rest = self._entry(grid, 0, "Cells at rest (V or mV)")
        self.ir_load = self._entry(grid, 1, "Cells under load (V or mV)")
        self.ir_amps = self._entry(grid, 2, "Load current (A)", 10)
        ttk.Button(page, text="Calculate", style="Accent.TButton", command=self.run_ir).pack(anchor="w")
        self.ir_out = self._out(page)

    def run_ir(self):
        try:
            out = ab.ir_per_cell(ab.parse_mv(self.ir_rest.get()), ab.parse_mv(self.ir_load.get()),
                                 float(self.ir_amps.get()))
        except ValueError as exc:
            return messagebox.showerror(TITLE, str(exc), parent=self)
        mark = {"ok": "OK  ", "warn": "HIGH", "bad": "WEAK"}
        lines = [f"{mark[lvl]}  Cell {n}: {v:g} mΩ" for n, v, lvl in out]
        lines.append("HIGH: over 1.5x the median of this pack. WEAK: over 2x. Replace weak cells like for like.")
        note = self._save("cell resistance", {"ir_mohm": [v for _, v, _ in out]})
        self._show(self.ir_out, "\n".join(lines) + "\n\n" + note)
        return out

    # ---- capacity ----
    def _capacity(self):
        page = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(page, text="Capacity test")
        ttk.Label(page, wraplength=800, text="Charge fully with the original charger, rest, then discharge with an "
                  "electronic load until the pack switches itself off. Open the load's log (CSV with time in seconds "
                  "and current in A), or use Charge / discharge > Autocycle for SBS packs with a bench PSU and load. "
                  "Never discharge below the pack's own cut-off.").pack(anchor="w")
        grid = ttk.Frame(page)
        grid.pack(anchor="w", pady=4)
        self.rated = self._entry(grid, 0, "Rated capacity (mAh)", 10)
        row = ttk.Frame(page)
        row.pack(anchor="w")
        ttk.Button(row, text="Open load log…", style="Accent.TButton", command=self.open_log).pack(side="left")
        self.cap_out = self._out(page)

    def open_log(self, path=None):
        path = path or filedialog.askopenfilename(parent=self, filetypes=[("Load log", "*.csv *.txt"), ("All", "*")])
        if not path:
            return None
        try:
            rated = int(self.rated.get()) if self.rated.get().strip() else None
            result = bt.capacity(bt.parse_current_log(Path(path).read_text(encoding="utf-8-sig")), rated)
        except (ValueError, OSError) as exc:
            return messagebox.showerror(TITLE, str(exc), parent=self)
        note = self._save("capacity test", {"mah": result["mah"], "health_pct": result["health_pct"]}, Path(path).name)
        self._show(self.cap_out, bt.capacity_text(result) + "\n\n" + note)
        return result

    # ---- history and report ----
    def _report(self):
        page = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(page, text="History & report")
        grid = ttk.Frame(page)
        grid.pack(anchor="w", pady=4)
        self.model = self._entry(grid, 0, "Model / board")
        self.tech_note = self._entry(grid, 1, "Note for the customer", 60)
        row = ttk.Frame(page)
        row.pack(anchor="w")
        ttk.Button(row, text="Show history", command=self.show_history).pack(side="left")
        ttk.Button(row, text="Save PDF report…", style="Accent.TButton", command=self.save_report).pack(side="left", padx=6)
        self.hist_out = self._out(page)

    def show_history(self):
        pack = self.pack_id.get().strip()
        try:
            lines = self.history.trend(pack) if pack else []
        except ValueError as exc:
            return messagebox.showerror(TITLE, str(exc), parent=self)
        self._show(self.hist_out, "\n".join(lines) or "No readings saved for this pack yet.")
        return lines

    def save_report(self, path=None):
        pack = self.pack_id.get().strip()
        if not pack:
            return messagebox.showerror(TITLE, "Type the Pack ID first.", parent=self)
        path = path or filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return None
        try:
            sections = bt.repair_report(pack, self.model.get().strip(), self.history, VALIDATION, self.tech_note.get().strip())
            pages = bt.write_pdf(path, f"Repair report: {pack}", sections)
        except (ValueError, OSError) as exc:
            return messagebox.showerror(TITLE, str(exc), parent=self)
        self._show(self.hist_out, f"Saved {Path(path).name} ({pages} page{'s' if pages != 1 else ''}).")
        return pages
