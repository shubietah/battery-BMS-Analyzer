"""Analog protection board check from meter readings (packs with no data line).

Many vacuum and robot packs (for example the Roborock BRR-2P4S-5200S with an ABLIC S-8254A) have only a
protection chip that switches the MOSFETs. There is nothing to read, so the check works from what the technician
measures: every cell tap, B+ to B- (cells) and P+ to P- (output). Nothing is written and nothing is bypassed.

Chip limits come from the maker's published ranges. The exact detection voltage of one chip depends on its rank
(the letters after the part number); the technician can type the exact values from the datasheet's product list,
otherwise only the published range is used and the verdict says "may".
"""
from dataclasses import dataclass
from statistics import median

S8254A_URL = ("https://www.ablic.com/en/semicon/datasheets/power-management-ic/lithium-ion-battery-protection-ic/"
              "s-8254a/")

CHIPS = {
    "s-8254a": {
        "name": "ABLIC S-8254A (3 or 4 series cells)",
        "cells": (3, 4),
        "ov_det": (3900, 4450),        # mV, rank dependent, accuracy ±25 mV
        "ov_rel": (3800, 4450),
        "od_det": (2000, 3000),        # mV, rank dependent, accuracy ±80 mV
        "od_rel": (2000, 3400),
        "source": "ABLIC S-8254A product page: overcharge detection 3.90-4.45 V (±25 mV), release 3.80-4.45 V; "
                  "overdischarge detection 2.0-3.0 V (±80 mV), release 2.0-3.4 V; SEL pin selects 3 or 4 cells. "
                  + S8254A_URL,
    },
    "unknown": {
        "name": "Unknown or unmarked analog board",
        "cells": None, "ov_det": None, "ov_rel": None, "od_det": None, "od_rel": None,
        "source": "No chip limits: only measurement consistency, balance and output state are checked.",
    },
}
SPREAD_WARN_MV, SPREAD_BAD_MV, SUM_TOLERANCE_MV = 50, 100, 200


@dataclass(frozen=True)
class Finding:
    level: str          # "ok" | "warn" | "bad" | "info"
    text: str


def parse_mv(text):
    """'3.95 3.96, 3950' -> [3950, 3960, 3950]. Values under 10 are volts, others millivolts."""
    out = []
    for part in text.replace(",", " ").replace(";", " ").split():
        value = float(part)
        mv = value * 1000 if abs(value) < 10 else value
        if not 0 <= mv <= 6000:
            raise ValueError(f"{part}: a cell reads 0 to 6 V")
        out.append(int(round(mv)))
    return out


def parse_one(text):
    text = (text or "").strip()
    if not text:
        return None
    value = float(text)
    return int(round(value * 1000 if abs(value) < 100 else value))


def check(cells_mv, b_mv=None, p_mv=None, chip="unknown", ov_mv=None, od_mv=None):
    """Return [Finding]. ov_mv / od_mv: the exact detection voltages of this chip's rank, if known."""
    if chip not in CHIPS:
        raise ValueError("Unknown chip")
    c = CHIPS[chip]
    cells = list(cells_mv)
    out = []
    if not cells:
        raise ValueError("Enter at least one cell voltage")
    if c["cells"] and len(cells) not in c["cells"]:
        out.append(Finding("warn", f"{c['name']} protects {' or '.join(map(str, c['cells']))} cells; "
                                   f"you entered {len(cells)}. Check the chip marking and cell count."))
    for name, value, rng in (("over-charge", ov_mv, c["ov_det"]), ("over-discharge", od_mv, c["od_det"])):
        if value is not None and rng and not rng[0] - 100 <= value <= rng[1] + 100:
            raise ValueError(f"The {name} value {value} mV is outside the chip's published range")
    total = sum(cells)
    if b_mv is not None:
        if abs(total - b_mv) > SUM_TOLERANCE_MV:
            out.append(Finding("bad", f"B+ to B- reads {b_mv} mV but the cells add up to {total} mV. A tap wire, "
                                      "a cell connection or the measurement is wrong. Fix this before anything else."))
        else:
            out.append(Finding("ok", f"B+ to B- {b_mv} mV matches the cell sum {total} mV."))
    spread = max(cells) - min(cells)
    low, high = cells.index(min(cells)) + 1, cells.index(max(cells)) + 1
    if len(cells) > 1:
        level = "bad" if spread > SPREAD_BAD_MV else "warn" if spread > SPREAD_WARN_MV else "ok"
        out.append(Finding(level, f"Cell spread {spread} mV (lowest cell {low}, highest cell {high})."
                                  + ("" if level == "ok" else " Analog boards usually do not balance: a large spread "
                                     "means a weak or self-discharging cell group.")))
    over = under = False
    for i, mv in enumerate(cells, 1):
        if ov_mv is not None:
            if mv >= ov_mv:
                over = True
                out.append(Finding("bad", f"Cell {i} {mv} mV is at or above this chip's over-charge detection "
                                          f"({ov_mv} mV): the board blocks charging until the cell falls again."))
        elif c["ov_det"]:
            lo, hi = c["ov_det"]
            if mv > hi:
                over = True
                out.append(Finding("bad", f"Cell {i} {mv} mV is above every published over-charge limit ({hi} mV)."))
            elif mv >= lo:
                out.append(Finding("warn", f"Cell {i} {mv} mV may be in over-charge detection: it depends on the "
                                           f"chip rank ({lo}-{hi} mV). Type the exact value to be sure."))
        elif mv > 4350:
            over = True
            out.append(Finding("bad", f"Cell {i} {mv} mV is above the usual 4.20-4.35 V lithium-ion charge voltage."))
        if od_mv is not None:
            if mv <= od_mv:
                under = True
                out.append(Finding("bad", f"Cell {i} {mv} mV is at or below this chip's over-discharge detection "
                                          f"({od_mv} mV): the board keeps the output off."))
        elif c["od_det"]:
            lo, hi = c["od_det"]
            if mv < lo:
                under = True
                out.append(Finding("bad", f"Cell {i} {mv} mV is below every published over-discharge limit ({lo} mV). "
                                          "The board keeps the output off. Check this cell for self-discharge "
                                          "or a short before charging; replace it if it does not hold its voltage."))
            elif mv <= hi:
                out.append(Finding("warn", f"Cell {i} {mv} mV may be in over-discharge detection: it depends on the "
                                           f"chip rank ({lo}-{hi} mV)."))
        elif mv < 2500:
            under = True
            out.append(Finding("bad", f"Cell {i} {mv} mV is below 2.5 V, deeply discharged. Check it before charging."))
    if p_mv is not None and b_mv is not None:
        if p_mv >= b_mv - max(300, b_mv // 20):
            out.append(Finding("ok", f"Output P+ to P- {p_mv} mV: the board has the output switched on."))
        else:
            cause = ("the cell readings above explain it" if over or under else
                     "the cells look healthy, so look at the board: a latched over-current or short detection "
                     "(remove the load and connect the original charger), a blown fuse or a failed MOSFET")
            out.append(Finding("bad", f"Output P+ to P- {p_mv} mV while the cells give {b_mv} mV: the output is off; {cause}."))
    elif p_mv is not None:
        out.append(Finding("info", "Measure B+ to B- as well to judge the output state."))
    out.append(Finding("info", "Limits: " + c["source"]))
    return out


def ir_per_cell(rest_mv, load_mv, current_a):
    """Two-point DC internal resistance per cell: (rest - load) / current. Returns [(cell, mOhm, level)]."""
    if len(rest_mv) != len(load_mv) or not rest_mv:
        raise ValueError("Enter the same number of rest and load readings")
    if not 0.1 <= abs(current_a) <= 200:
        raise ValueError("Load current must be 0.1 to 200 A")
    values = [(r - l) / abs(current_a) for r, l in zip(rest_mv, load_mv)]
    if any(v < 0 for v in values):
        raise ValueError("A cell reads higher under load than at rest: check the readings")
    mid = median(values) if values else 0
    out = []
    for i, v in enumerate(values, 1):
        level = "bad" if mid and v > 2 * mid else "warn" if mid and v > 1.5 * mid else "ok"
        out.append((i, round(v, 1), level))
    return out


def text(findings):
    mark = {"ok": "OK  ", "warn": "WARN", "bad": "FAIL", "info": "NOTE"}
    return "\n".join(f"{mark[f.level]}  {f.text}" for f in findings)
