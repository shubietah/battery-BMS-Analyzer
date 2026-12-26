"""battery-BMS-Analyzer — the full Smart Battery Data (SBS) register map: read, decode, export.

Every register here is a STANDARD, documented Smart Battery Data Specification read (word or block). Reading them
needs no unseal and writes nothing. ManufacturerAccess (0x00) is only READ (it returns the last value/status word);
this module never writes to the pack.

Cell voltages 0x3C..0x3F are NOT in the SBS spec: they are manufacturer-specific but widely used (TI bq20z/bq30z/
bq40z families put Cell4..Cell1 there). Reported as such; a gauge that does not implement them returns 0/0xFFFF
or an error, which is shown as n/a.
"""
import time

# kind: word | sword | temp | pct | flags | date | spec | hexword | str | blk
# (cmd, name, kind, unit)
REGS = [
    (0x00, "ManufacturerAccess", "hexword", "word"),
    (0x01, "RemainingCapacityAlarm", "word", "mAh"),
    (0x02, "RemainingTimeAlarm", "word", "minutes"),
    (0x03, "BatteryMode", "flags", "bit flags"),
    (0x04, "AtRate", "sword", "mA"),
    (0x05, "AtRateTimeToFull", "word", "minutes"),
    (0x06, "AtRateTimeToEmpty", "word", "minutes"),
    (0x07, "AtRateOK", "bool", "Boolean"),
    (0x08, "Temperature", "temp", "°C"),
    (0x09, "Voltage", "word", "mV"),
    (0x0A, "Current", "sword", "mA"),
    (0x0B, "AverageCurrent", "sword", "mA"),
    (0x0C, "MaxError", "word", "%"),
    (0x0D, "RelativeStateOfCharge", "word", "%"),
    (0x0E, "AbsoluteStateOfCharge", "word", "%"),
    (0x0F, "RemainingCapacity", "word", "mAh"),
    (0x10, "FullChargeCapacity", "word", "mAh"),
    (0x11, "RunTimeToEmpty", "word", "minutes"),
    (0x12, "AverageTimeToEmpty", "word", "minutes"),
    (0x13, "AverageTimeToFull", "word", "minutes"),
    (0x14, "ChargingCurrent", "word", "mA"),
    (0x15, "ChargingVoltage", "word", "mV"),
    (0x16, "BatteryStatus", "flags", "bit flags"),
    (0x17, "CycleCount", "word", "count"),
    (0x18, "DesignCapacity", "word", "mAh"),
    (0x19, "DesignVoltage", "word", "mV"),
    (0x1A, "SpecificationInfo", "spec", "uint"),
    (0x1B, "ManufactureDate", "date", "d-m-y"),
    (0x1C, "SerialNumber", "word", "number"),
    (0x20, "ManufacturerName", "str", ""),
    (0x21, "DeviceName", "str", ""),
    (0x22, "DeviceChemistry", "str", ""),
    (0x23, "ManufacturerData", "blk", "HEX"),
    (0x3C, "Cell4Voltage", "cell", "mV"),
    (0x3D, "Cell3Voltage", "cell", "mV"),
    (0x3E, "Cell2Voltage", "cell", "mV"),
    (0x3F, "Cell1Voltage", "cell", "mV"),
]

# Bit names per the Smart Battery Data Specification (BatteryMode 0x03, BatteryStatus 0x16). Bit 0 first.
MODE_BITS = ["ICC", "PBS"] + ["RSVD"] * 5 + ["CF", "CCE", "PB"] + ["RSVD"] * 3 + ["AM", "CHGM", "CAPM"]
STATUS_BITS = ["EC0", "EC1", "EC2", "EC3", "FD", "FC", "DSG", "INIT", "RTA", "RCA", "RSVD", "TDA", "OTA", "RSVD", "TCA", "OCA"]
FLAG_HELP = {
    "ICC": "Internal charge controller present", "PBS": "Primary battery support", "CF": "Condition flag (needs calibration/conditioning)",
    "CCE": "Charge controller enabled", "PB": "Primary battery", "AM": "Alarm mode (alarms to host disabled when set)",
    "CHGM": "Charger mode (broadcasts disabled when set)", "CAPM": "Capacity mode: 10 mWh instead of mAh when set",
    "EC0": "Error code bit 0", "EC1": "Error code bit 1", "EC2": "Error code bit 2", "EC3": "Error code bit 3",
    "FD": "Fully discharged", "FC": "Fully charged", "DSG": "Discharging", "INIT": "Initialised",
    "RTA": "Remaining time alarm", "RCA": "Remaining capacity alarm", "TDA": "Terminate discharge alarm",
    "OTA": "Over temperature alarm", "TCA": "Terminate charge alarm", "OCA": "Over charged alarm",
    "RSVD": "Reserved by the SBS spec (some gauges use it; check your gauge's manual)",
}
SBS_ERRORS = {0: "OK", 1: "Busy", 2: "Reserved command", 3: "Unsupported command", 4: "Access denied",
              5: "Overflow/underflow", 6: "Bad size", 7: "Unknown error"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def decode_date(w):
    """ManufactureDate: day = bits 4:0, month = bits 8:5, year = 1980 + bits 15:9."""
    d, m, y = w & 0x1F, (w >> 5) & 0x0F, 1980 + (w >> 9)
    if not (1 <= d <= 31 and 1 <= m <= 12):
        return "invalid (0x%04X)" % w
    return "%02d-%s-%d" % (d, MONTHS[m - 1], y)


def decode_spec(w):
    """SpecificationInfo: bits 3:0 revision, 7:4 version, 11:8 voltage scaling (10^n), 15:12 current/capacity scaling."""
    rev, ver, vs, cs = w & 15, (w >> 4) & 15, (w >> 8) & 15, (w >> 12) & 15
    return "rev %d, version %d, voltage x%d, current/capacity x%d" % (rev, ver, 10 ** vs, 10 ** cs)


def flag_names(w, names):
    return [(i, names[i], bool(w >> i & 1)) for i in range(16)]


def set_flags(w, names):
    return [n for i, n, on in flag_names(w, names) if on and n != "RSVD"]


def _signed(w):
    return w - 0x10000 if w & 0x8000 else w


def decode_word(kind, w):
    """-> (display string, numeric value or None)."""
    if kind == "word" or kind == "cell":
        return str(w), w
    if kind == "sword":
        v = _signed(w)
        return str(v), v
    if kind == "temp":
        v = round(w * 0.1 - 273.15, 2)
        return "%.2f" % v, v
    if kind == "bool":
        return str(int(w != 0)), int(w != 0)
    if kind == "hexword":
        return str(w), w
    if kind == "flags":
        return str(w), w
    if kind == "date":
        return decode_date(w), w
    if kind == "spec":
        return str(w), w
    return str(w), w


def read_all(adapter, regs=REGS):
    """Read every register. A register that cannot be read gives ok=False with a reason; it never stops the rest.
    Block (string) registers need the adapter's read_block(); adapters without it report n/a."""
    out = []
    for cmd, name, kind, unit in regs:
        row = {"cmd": cmd, "name": name, "kind": kind, "unit": unit, "ok": False, "text": "n/a", "value": None, "raw": None}
        try:
            if kind in ("str", "blk"):
                if not hasattr(adapter, "read_block"):
                    row["err"] = "this adapter has no block-read support"
                else:
                    b = bytes(adapter.read_block(cmd))
                    row["raw"] = b
                    row["text"] = (b.decode("ascii", "replace").strip("\x00 ") if kind == "str"
                                   else " ".join("%02X" % x for x in b))
                    row["value"] = row["text"]
                    row["ok"] = True
            else:
                w = int(adapter.read_word(cmd)) & 0xFFFF
                row["raw"] = w
                row["text"], row["value"] = decode_word(kind, w)
                row["ok"] = True
                if kind == "cell" and w in (0, 0xFFFF):
                    row["text"] = str(w) if w == 0 else "n/a"
                    row["ok"] = w == 0
        except Exception as e:  # noqa: BLE001
            row["err"] = str(e)
        out.append(row)
    return out


def by_name(rows):
    return {r["name"]: r for r in rows}


def flag_rows(rows):
    """Decoded BatteryMode / BatteryStatus bit tables for the GUI: {'BatteryMode': [(bit, name, set)], ...}."""
    d = by_name(rows)
    out = {}
    for reg, names in (("BatteryMode", MODE_BITS), ("BatteryStatus", STATUS_BITS)):
        r = d.get(reg)
        if r and r["ok"]:
            out[reg] = flag_names(r["raw"], names)
    return out


def cell_check(rows):
    """Screen non-standard cell words before estimating topology or imbalance.
    Plausibility is not proof of a supported controller-specific register map.
    """
    d = by_name(rows)
    candidates = []
    for i in range(1, 5):
        r = d.get("Cell%dVoltage" % i, {})
        if not r.get("ok"):
            continue
        v = r.get("value")
        if type(v) is not int or v in (0, 65535):
            continue
        if not 0 < v <= 5000:
            return [], "Unverified: implausible cell register"
        candidates.append((i, v))
    pack = d.get("Voltage", {})
    pv = pack.get("value") if pack.get("ok") else None
    if len(candidates) < 2 or type(pv) is not int or not 0 < pv < 65535:
        return [], "Unverified: incomplete readings"
    if abs(sum(v for _, v in candidates) - pv) > max(100, pv * 0.02):
        return [], "Unverified: cell sum differs from pack"
    return candidates, "Plausible (OEM map unverified)"


def summary_notes(rows):
    """Plain-language lines that make the raw table readable."""
    d = by_name(rows)
    notes = []
    st, md = d.get("BatteryStatus"), d.get("BatteryMode")
    if st and st["ok"]:
        on = set_flags(st["raw"], STATUS_BITS)
        ec = SBS_ERRORS.get(st["raw"] & 15, "?")
        notes.append("BatteryStatus: " + (", ".join(on) if on else "no flags set") + "; SBS error code: " + ec)
    if md and md["ok"]:
        on = set_flags(md["raw"], MODE_BITS)
        notes.append("BatteryMode: " + (", ".join(on) if on else "no flags set") +
                     ("  — capacity values are in 10 mWh, not mAh" if md["raw"] & 0x8000 else ""))
    cells, note = cell_check(rows)
    if any(r.get("kind") == "cell" for r in rows):
        notes.append("Cell mapping: " + note)
    if cells:
        readings = [v for _, v in cells]
        notes.append("Cells (mV): %s — delta %d mV (manufacturer-specific)" %
                     (", ".join(str(c) for c in readings), max(readings) - min(readings)))
    return notes


def to_csv(rows):
    import csv, io
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["command", "name", "value", "unit", "raw", "error"])
    mode = by_name(rows).get("BatteryMode", {})
    for r in rows:
        raw = ("0x%04X" % r["raw"]) if isinstance(r["raw"], int) else (r["raw"].hex().upper() if r["raw"] else "")
        unit = r["unit"]
        if unit == "mAh":
            unit = ("10 mWh" if mode["raw"] & 0x8000 else "mAh") if mode.get("ok") else "raw capacity units"
        w.writerow(["0x%02X" % r["cmd"], r["name"], r["text"], unit, raw, r.get("err", "")])
    return b.getvalue()


def to_text(rows):
    L = ["SBS register dump  %s" % time.strftime("%Y-%m-%d %H:%M:%S")]
    for r in rows:
        L.append("%-26s (0x%02X)  %-30s %s" % (r["name"], r["cmd"], r["text"], r["unit"]))
    L += [""] + summary_notes(rows)
    return "\n".join(L)


# ---- estimates (ours, from the standard registers; labelled as estimates in the UI) ----------------
def health_estimate(fcc_mah, design_mah, cycles=None):
    """Capacity health = FullChargeCapacity / DesignCapacity. Labels: >=90 Very good, >=80 Good, >=60 Fair, else Poor.
    An ESTIMATE: the gauge's FullChargeCapacity is only as good as its last learning cycle."""
    if not design_mah or fcc_mah is None or design_mah in (0, 0xFFFF):
        return {"pct": None, "label": "unknown", "note": "needs FullChargeCapacity and DesignCapacity"}
    pct = round(100.0 * fcc_mah / design_mah, 1)
    label = "Very good" if pct >= 90 else "Good" if pct >= 80 else "Fair" if pct >= 60 else "Poor"
    return {"pct": pct, "label": label, "cycles": cycles,
            "note": "estimate = FullChargeCapacity / DesignCapacity; the gauge may need a learning cycle to be accurate"}


def imbalance(cells_mv, warn_mv=50, bad_mv=100):
    """cells_mv: [(cell number, mV)]. -> max delta, which cells, and a label (Balanced <=20, OK <=warn, Poor <=bad, Bad)."""
    c = [(n, v) for n, v in cells_mv if v and v not in (0xFFFF,)]
    if len(c) < 2:
        return {"delta": None, "cells": "", "label": "unknown", "warn": False}
    hi = max(c, key=lambda x: x[1])
    lo = min(c, key=lambda x: x[1])
    d = hi[1] - lo[1]
    label = "Balanced" if d <= 20 else "OK" if d <= warn_mv else "Poor balance" if d <= bad_mv else "Bad balance"
    a, b = sorted((hi[0], lo[0]))
    return {"delta": d, "cells": "Cells %d-%d" % (a, b), "label": label, "warn": d > warn_mv,
            "high": hi, "low": lo}


# Manufacturer-specific extras. Plain SMBus word reads (no writes). Meaning differs by gauge: shown as RAW HEX.
EXTENDED_RAW = [(0x44, "PackStatus (TI bq20z/bq30z family)"), (0x45, "PackConfiguration (TI bq20z/bq30z family)")]


def read_extended(adapter):
    out = []
    for cmd, name in EXTENDED_RAW:
        try:
            out.append({"cmd": cmd, "name": name, "hex": "%04X" % (int(adapter.read_word(cmd)) & 0xFFFF)})
        except Exception as e:  # noqa: BLE001
            out.append({"cmd": cmd, "name": name, "hex": "n/a", "err": str(e)})
    return out
