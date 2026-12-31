"""Dynamic series-cell monitor (1S-23S and larger supported profiles).

The number of series groups comes from verified controller telemetry or from an explicit manual setting, never
from the pack voltage. Cells that were not read stay UNKNOWN; no cell is invented. "Cell" here means a series group:
parallel cells inside a group share one voltage and are shown as the group's parallel count.
"""
import tkinter as tk

import ui_kit as kit
from theme import P, font

# Per-cell limits in mV: (absolute low, warn low, warn high, absolute high, imbalance warn, imbalance fault)
CHEMISTRY = {
    "li-ion": (2800, 3200, 4220, 4300, 50, 150),
    "lifepo4": (2500, 2900, 3600, 3700, 40, 120),
    "lto": (1500, 1900, 2750, 2850, 40, 120),
    "nimh": (900, 1000, 1500, 1600, 60, 200),
}
ALIASES = {"lion": "li-ion", "liion": "li-ion", "li-ion": "li-ion", "lip": "li-ion", "lipo": "li-ion", "nmc": "li-ion",
           "lfp": "lifepo4", "lifepo4": "lifepo4", "lifep": "lifepo4", "lto": "lto", "nimh": "nimh", "nicd": "nimh"}
MAX_SERIES = 32


def chemistry_key(text):
    t = "".join(ch for ch in (text or "").lower() if ch.isalnum() or ch == "-")
    return ALIASES.get(t, ALIASES.get(t.replace("-", ""), "li-ion"))


class CellSet:
    """Series-group readings. ``readings`` maps 1-based index -> mV (int) or None for not read."""

    def __init__(self, readings=None, series=None, series_source="", parallel=None, chemistry="li-ion", source="",
                 balancing=None):
        self.readings = {int(k): (None if v in (None, 0) else int(v)) for k, v in (readings or {}).items()}
        if series is not None and not 1 <= int(series) <= MAX_SERIES:
            raise ValueError("series count must be 1..%d" % MAX_SERIES)
        self.series = None if series is None else int(series)
        self.series_source = series_source
        self.parallel = parallel
        self.chemistry = chemistry_key(chemistry)
        self.source = source
        self.balancing = balancing or {}        # index -> True/False when the controller reports it

    @classmethod
    def from_list(cls, mv_list, **kw):
        return cls({i + 1: v for i, v in enumerate(mv_list)}, **kw)

    def indices(self):
        """Indices to draw: 1..series when the count is known, else only the indices that were read."""
        if self.series:
            return list(range(1, self.series + 1))
        return sorted(i for i, v in self.readings.items() if v is not None)

    def read(self):
        return [(i, self.readings[i]) for i in self.indices() if self.readings.get(i) is not None]

    def missing(self):
        return [i for i in self.indices() if self.readings.get(i) is None]

    def stats(self):
        vals = [v for _, v in self.read()]
        if not vals:
            return None
        lo, hi = min(vals), max(vals)
        low_i = next(i for i, v in self.read() if v == lo)
        return {"min": lo, "max": hi, "avg": sum(vals) / len(vals), "spread": hi - lo, "count": len(vals),
                "low_index": low_i, "sum_mv": sum(vals), "complete": not self.missing() and bool(self.series)}

    def limits(self):
        return CHEMISTRY[self.chemistry]

    def status(self, index):
        """'ok', 'warn', 'fault' or 'unknown' for one series group."""
        mv = self.readings.get(index)
        if mv is None:
            return "unknown"
        a_lo, w_lo, w_hi, a_hi, imb_w, imb_f = self.limits()
        if mv < a_lo or mv > a_hi:
            return "fault"
        st = self.stats()
        if mv < w_lo or mv > w_hi:
            return "warn"
        if st and st["count"] > 1:
            dev = abs(mv - st["avg"])           # the outlier, not every cell at the edge of the spread
            if st["spread"] >= imb_f and dev >= imb_f * 0.6:
                return "fault"
            if st["spread"] >= imb_w and dev >= imb_w * 0.75:
                return "warn"
        return "ok"

    def imbalance_state(self):
        st = self.stats()
        if not st or st["count"] < 2:
            return "unknown"
        _, _, _, _, imb_w, imb_f = self.limits()
        return "fault" if st["spread"] >= imb_f else "warn" if st["spread"] >= imb_w else "ok"


def from_sbs_rows(rows, series=None, series_source="", chemistry="li-ion"):
    """SBS Cell1..Cell4 (0x3C-0x3F) that passed the existing cell plausibility check."""
    import bms_sbs as sbs
    cells, _note = sbs.cell_check(rows)
    return CellSet({i: v for i, v in cells}, series=series, series_source=series_source, chemistry=chemistry,
                   source="SBS 0x3C-0x3F")


def demo(series):
    """Simulation preview set for the monitor (labelled as simulation by the caller)."""
    base = [3695, 3702, 3709, 3716, 3612, 3699, 3706, 3713, 3720, 3696, 3703, 3710, 3717]
    vals = [base[i % len(base)] + (i // len(base)) * 3 for i in range(series)]
    return CellSet.from_list(vals, series=series, series_source="simulation", source="simulation")


TONE = {"ok": "green", "warn": "orange", "fault": "red", "unknown": "gray"}


class CellMonitor(tk.Frame):
    """Responsive grid of cell bars with summary figures. Two columns from 6 cells up, three when wide."""

    def __init__(self, parent, title="Cell voltages", show_summary=True):
        super().__init__(parent, bg=kit.bg_of(parent))
        kit._mark(self)
        self.cells = CellSet()
        self.history = []
        head = kit.frame(self)
        head.pack(fill="x")
        kit.label(head, title, 12, "bold").pack(side="left")
        self.delta = kit.label(head, "", 11, "bold", P["text2"])
        self.delta.pack(side="right")
        self.summary = None
        if show_summary:
            s = self.summary = kit.frame(self)
            s.pack(fill="x", pady=(8, 4))
            self.fig = {}
            for i, (key, name) in enumerate((("pack", "Sum of cells"), ("series", "Series cell groups"),
                                             ("imb", "Cell imbalance"), ("low", "Lowest cell"))):
                cell = kit.frame(s)
                cell.grid(row=i // 2, column=i % 2, sticky="w", pady=2)
                s.columnconfigure(i % 2, weight=1)
                kit.label(cell, name, 9, color=P["text2"]).pack(anchor="w")
                self.fig[key] = kit.label(cell, "—", 14, "bold")
                self.fig[key].pack(anchor="w")
        kit.separator(self).pack(fill="x", pady=6)
        self.grid_area = kit.frame(self)
        self.grid_area.pack(fill="x")
        self.note = kit.label(self, "", 9, color=P["muted"], justify="left", anchor="w")
        self.note.pack(fill="x", pady=(6, 0))
        self.bind("<Configure>", self._resize)
        self.bind("<Configure>", lambda e: self.note.configure(wraplength=max(200, e.width - 10)), add="+")
        self._cols = None
        self.rows = []
        self.set(self.cells)

    def _resize(self, event):
        cols = 1 if event.width < 420 else 2 if event.width < 900 or len(self.cells.indices()) < 14 else 3
        if len(self.cells.indices()) < 6:
            cols = 1
        if cols != self._cols:
            self._cols = cols
            self._draw_rows()

    def set(self, cells, note=""):
        self.cells = cells
        st = cells.stats()
        if st:
            self.history = (self.history + [(st["min"], st["max"], st["spread"])])[-120:]
        imb = cells.imbalance_state()
        self.delta.configure(text=("Δ %d mV" % st["spread"]) if st and st["count"] > 1 else "",
                             fg=kit.tone_color(TONE[imb]) if imb != "ok" else P["text2"])
        if self.summary is not None:
            complete = st and st["complete"]
            self.fig["pack"].configure(text=("%.2f V" % (st["sum_mv"] / 1000)) if complete else "—", fg=P["blue"])
            self.fig["series"].configure(text=("%dS" % cells.series) if cells.series else "Not verified")
            self.fig["imb"].configure(text=("%d mV" % st["spread"]) if st and st["count"] > 1 else "—",
                                      fg=kit.tone_color(TONE[imb]))
            self.fig["low"].configure(text=("%.3f V" % (st["min"] / 1000)) if st else "—")
        msgs = []
        if cells.source:
            msgs.append("Source: " + cells.source)
        if cells.series and cells.series_source:
            msgs.append("series count from " + cells.series_source)
        elif not cells.series and cells.read():
            msgs.append("series count not verified: only cells that answered are shown")
        if cells.missing():
            msgs.append("%d cell(s) not read" % len(cells.missing()))
        if cells.parallel:
            msgs.append("%dP per group" % cells.parallel)
        if note:
            msgs.append(note)
        if not cells.indices():
            msgs = [note or "No cell readings yet. Find battery or Read all reads the cells the controller reports."]
        self.note.configure(text=" · ".join(msgs))
        self._draw_rows()

    def _draw_rows(self):
        for w in self.grid_area.winfo_children():
            w.destroy()
        self.rows = []
        idx = self.cells.indices()
        cols = self._cols or 1
        if len(idx) < 6:
            cols = 1
        a_hi = self.cells.limits()[3]
        scale_lo = self.cells.limits()[0] * 0.9
        width = len(str(max(idx))) if idx else 1
        name = "C%0" + str(max(2, width)) + "d" if len(idx) >= 10 else "Cell %d"
        for n, i in enumerate(idx):
            r, c = n // cols, n % cols
            row = kit.frame(self.grid_area)
            row.grid(row=r, column=c, sticky="ew", padx=(0, 14), pady=2)
            self.grid_area.columnconfigure(c, weight=1, uniform="cells")
            kit.label(row, name % i, 9, "bold" if len(idx) < 10 else "normal", P["text2"], width=6, anchor="w").pack(side="left")
            mv = self.cells.readings.get(i)
            state = self.cells.status(i)
            bal = self.cells.balancing.get(i)
            text = "—" if mv is None else "%.3f V" % (mv / 1000)
            kit.label(row, text + (" ⇄" if bal else ""), 9, "bold", P["text"] if mv else P["muted"],
                      width=9, anchor="e").pack(side="right")
            meter = kit.Meter(row, height=12)
            meter.pack(side="left", fill="x", expand=True, padx=4)
            frac = None if mv is None else (mv - scale_lo) / (a_hi - scale_lo)
            meter.set(frac, kit.tone_color(TONE[state]))
            self.rows.append((i, state))
