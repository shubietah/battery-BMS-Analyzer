"""battery-BMS-Analyzer — read-only helpers behind the Calibrate, Cells Check, Test and Data-flash-file tabs.

Nothing here writes to the pack. Everything reads standard SBS registers (see bms_sbs) or analyses files.
"""
import hashlib
import bms_sbs as sbs


def _val(rows, name):
    r = sbs.by_name(rows).get(name)
    return r["value"] if r and r["ok"] else None


# ---- Calibrate: documented learning-cycle assistant (snapshots only, no calibration writes) --------------------
CALIB_FIELDS = ("FullChargeCapacity", "DesignCapacity", "RemainingCapacity", "RelativeStateOfCharge", "CycleCount",
                "Voltage", "Temperature", "MaxError")

CALIB_STEPS = [
    "1. Take the BEFORE snapshot (pack as it is).",
    "2. Fully charge the pack with its normal charger (or the Charge tab with the pack's own limits) until the charger terminates.",
    "3. Rest 2 hours. Discharge with a steady load to the pack's own cut-off (the pack stops itself), never below it.",
    "4. Rest 5 hours, then charge fully again without interruption.",
    "5. Take the AFTER snapshot and compare. A gauge that learned a new FullChargeCapacity shows a changed value and a lower MaxError.",
    "This is the generic learning-cycle recipe from gauge vendors' application notes. The app does NOT write calibration data; "
    "for voltage/current/temperature calibration use the maker's own tool.",
]


def calib_snapshot(adapter):
    rows = sbs.read_all(adapter)
    snap = {n: _val(rows, n) for n in CALIB_FIELDS}
    snap["BatteryStatus"] = sbs.by_name(rows).get("BatteryStatus", {}).get("raw")
    return snap


def calib_compare(a, b):
    """-> list of (field, before, after, change text)."""
    out = []
    for k in CALIB_FIELDS:
        x, y = a.get(k), b.get(k)
        if x is None or y is None:
            out.append((k, x, y, "n/a"))
        else:
            d = y - x
            out.append((k, x, y, ("%+d" % d) if d else "no change"))
    h1 = sbs.health_estimate(a.get("FullChargeCapacity"), a.get("DesignCapacity"))
    h2 = sbs.health_estimate(b.get("FullChargeCapacity"), b.get("DesignCapacity"))
    verdict = "Health estimate: before %s, after %s." % (
        "%s%% (%s)" % (h1["pct"], h1["label"]) if h1["pct"] is not None else "unknown",
        "%s%% (%s)" % (h2["pct"], h2["label"]) if h2["pct"] is not None else "unknown")
    return out, verdict


# ---- Cells Check -------------------------------------------------------------------------------------------------
def cells_check(adapter, warn_mv=50):
    rows = sbs.read_all(adapter, [r for r in sbs.REGS if r[1].startswith("Cell") or r[1] == "Voltage"])
    d = sbs.by_name(rows)
    cells = []
    for i in (1, 2, 3, 4):
        r = d.get("Cell%dVoltage" % i)
        if r and r["ok"] and r["value"]:
            cells.append((i, r["value"]))
    imb = sbs.imbalance(cells, warn_mv=warn_mv)
    pack = d["Voltage"]["value"] if d.get("Voltage", {}).get("ok") else None
    total = sum(v for _, v in cells) if cells else None
    sum_ok = None
    if pack and total:
        sum_ok = abs(total - pack) <= max(100, pack * 0.02)
    return {"cells": cells, "imbalance": imb, "pack_mv": pack, "sum_mv": total, "sum_ok": sum_ok}


# ---- Test: bus / SBS sanity self-test --------------------------------------------------------------------------
STABLE = [("Voltage", 200), ("Temperature", 20), ("FullChargeCapacity", 0), ("DesignCapacity", 0), ("CycleCount", 0),
          ("SerialNumber", 0)]


def selftest(adapter, reps=5):
    """Repeat-read a few registers and check plausibility. Returns {'checks':[(name, ok, text)], 'errors', 'reads'}."""
    reps = max(2, min(int(reps), 50))
    regs = [r for r in sbs.REGS if r[1] in dict(STABLE) or r[1] in ("RelativeStateOfCharge", "DesignVoltage")]
    series, errors, reads = {}, 0, 0
    for _ in range(reps):
        for cmd, name, kind, unit in regs:
            reads += 1
            try:
                w = int(adapter.read_word(cmd)) & 0xFFFF
                series.setdefault(name, []).append(sbs.decode_word(kind, w)[1])
            except Exception:  # noqa: BLE001
                errors += 1
    checks = []
    checks.append(("Bus read errors", errors == 0, "%d of %d reads failed" % (errors, reads)))
    for name, tol in STABLE:
        s = series.get(name)
        if not s:
            checks.append((name + " stable", False, "no data"))
            continue
        spread = max(s) - min(s)
        checks.append((name + " stable", spread <= tol, "spread %s over %d reads" % (spread, len(s))))
    soc = series.get("RelativeStateOfCharge")
    if soc:
        checks.append(("RelativeStateOfCharge 0-100", all(0 <= x <= 100 for x in soc), "values %s" % sorted(set(soc))))
    t = series.get("Temperature")
    if t:
        checks.append(("Temperature plausible (-30..90 C)", all(-30 <= x <= 90 for x in t), "values %s" % sorted(set(t))))
    v = series.get("Voltage")
    if v:
        checks.append(("Voltage plausible (1..80 V)", all(1000 <= x <= 80000 for x in v), "values %s mV" % sorted(set(v))[:3]))
    f, dsg = series.get("FullChargeCapacity"), series.get("DesignCapacity")
    if f and dsg and dsg[0]:
        checks.append(("FullChargeCapacity <= 130% of design", f[0] <= dsg[0] * 1.3, "%s / %s mAh" % (f[0], dsg[0])))
    return {"checks": checks, "errors": errors, "reads": reads, "ok": all(c[1] for c in checks)}


# ---- Data-flash FILES (no on-device data-flash access in this app) ---------------------------------------------
def analyze_file(data, block=32):
    n = len(data)
    if not n:
        return {"size": 0, "note": "empty file"}
    ff, zz = data.count(0xFF), data.count(0x00)
    blocks = [data[i:i + block] for i in range(0, n, block)]
    uniq = len(set(blocks))
    return {"size": n, "sha256": hashlib.sha256(data).hexdigest(), "ff_pct": round(100.0 * ff / n, 1),
            "zero_pct": round(100.0 * zz / n, 1), "blocks": len(blocks), "unique_blocks": uniq,
            "looks_blank": ff == n or zz == n,
            "note": "all 0xFF/0x00 = blank or failed read" if (ff == n or zz == n) else
                    ("mostly 0xFF/0x00: sparse data or a partial read" if (ff + zz) / n > 0.9 else "data present")}


def diff_files(a, b, max_runs=50):
    n = min(len(a), len(b))
    runs, i = [], 0
    while i < n and len(runs) < max_runs:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            runs.append((i, j - i))
            i = j
        else:
            i += 1
    total = sum(1 for k in range(n) if a[k] != b[k])
    return {"len_a": len(a), "len_b": len(b), "same_length": len(a) == len(b), "differing_bytes": total, "runs": runs}


# ---- Internal resistance from two operating points (read-only maths) -------------------------------------------
def ir_estimate(a, b, min_delta_ma=300):
    """a, b: {'voltage_mv', 'current_ma', optional 'cells_mv': [..]} taken at two DIFFERENT load currents (for example idle
    and with a load attached; sign convention as the gauge reports). Resistance = delta V / delta I, in milliohms.
    It is a rough DC estimate: it includes contacts and wiring, and needs the voltage to settle at each point."""
    di = b["current_ma"] - a["current_ma"]
    if abs(di) < min_delta_ma:
        return {"ok": False, "note": "current changed by only %d mA; need at least %d mA between the two points" % (abs(di), min_delta_ma)}
    dv = b["voltage_mv"] - a["voltage_mv"]
    r = abs(dv / float(di)) * 1000.0           # mV / mA = ohm -> milliohm
    out = {"ok": True, "pack_mohm": round(r, 1), "delta_mv": dv, "delta_ma": di, "cells_mohm": []}
    ca, cb = a.get("cells_mv") or [], b.get("cells_mv") or []
    if len(ca) == len(cb) and ca:
        out["cells_mohm"] = [round(abs((y - x) / float(di)) * 1000.0, 1) for x, y in zip(ca, cb)]
    out["note"] = "rough DC estimate (includes contacts and wiring); repeat at the same temperature and state of charge to compare packs"
    return out


def ir_point(adapter):
    import bms_core as core
    p = {"voltage_mv": adapter.read_word(0x09), "current_ma": core.interpret(0x0A, adapter.read_word(0x0A))["value"]}
    try:
        import bms_adapters as ad
        p["cells_mv"] = list(ad.read_cells(adapter))
    except Exception:  # noqa: BLE001
        p["cells_mv"] = []
    return p
