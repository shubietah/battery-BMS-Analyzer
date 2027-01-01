"""Battery service tools added in 1.8.0: data-flash backup, service error clear and the stricter PF-clear gate.

Rules (owner's instructions, 28 Dec 2026):
  * Only commands the chip maker documents. The TI bq40z50-family MAC list (TRM SLUUBC1 / SLUUCH2, section
    "ManufacturerAccess() and ManufacturerBlockAccess()") names 0x0041 Device Reset, 0x0029 Permanent Fail Data
    Reset, 0x0030 Seal, 0x0051 SafetyStatus, 0x0053 PFStatus, 0x0054 OperationStatus, 0x0076 CBStatus and
    0x4000-0x5FFF DataFlashAccess. The app already used these; nothing new is guessed.
  * A full data-flash backup is taken before any service write, and the write is refused without one.
  * Error clear only for temporary faults. A pack with a permanent failure goes through the cell-replacement
    service, which now also needs a recorded cell replacement and passed pre-checks.
  * Protection thresholds, FET overrides, firmware and unlock beyond the maker's documented keys are not here.
"""
import hashlib
import json
import time
from datetime import datetime
from pathlib import Path

import bms_core as core

DF_FIRST, DF_LAST, DF_BLOCK = 0x4000, 0x5FFF, 32
CBSTATUS = 0x0076
BACKUP_MAX_AGE_S = 12 * 3600
IR_WARN_RATIO = 2.0
SPREAD_MAX_MV, CELL_MIN_MV, CELL_MAX_MV, TEMP_RANGE_C, REST_MAX_MA = 50, 3000, 4250, (0.0, 45.0), 100

# What each function is allowed to do per chip family, shown in the app.
STATUS = [
    ("Data-flash backup", "TI bq40z50, bq4050, bq40z80, bq78350-R1, bq40z60 on CP2112",
     "Implemented; physical validation pending", "TRM: DataFlashAccess 0x4000-0x5FFF via ManufacturerBlockAccess 0x44"),
    ("Data-flash restore", "TI bq40z50 family", "Planned",
     "Needs the block-write procedure from the TI reference manual; not readable in this build environment"),
    ("Capacity relearn", "Every SBS gauge", "Implemented (guided cycle and before/after check); validation pending",
     "Uses the Charge / discharge autocycle. The Gauging (0x0021) toggle is planned: its flag position must be "
     "confirmed from the TRM first"),
    ("Calibration", "TI bq40z50 family", "Planned",
     "Needs calibration data-flash addresses from the TRM. Bench measurements and error calculation work now"),
    ("Cell replacement setup", "TI bq40z50 family", "Planned", "Needs design data-flash addresses from the TRM"),
    ("Manual balancing", "TI bq40z50 family", "Status only",
     "TRM lists CBStatus 0x0076 but no manual balancing command"),
    ("Clear service errors", "TI SBS gauges with a documented service plan",
     "Implemented; physical validation pending", "0x0041 Device Reset after pre-checks, temporary faults only"),
    ("PF clear after cell replacement", "TI SBS gauges with a documented service plan, Makita LXT",
     "Implemented; physical validation pending",
     "Existing 0x0029 sequence; now needs a backup, a recorded cell replacement and passed pre-checks"),
    ("Reset on vacuum and scooter packs", "Roborock, Dreame, Tineco, Shark, iRobot, Xiaomi, Ninebot", "Disabled",
     "No documented reset or fault clear for these packs"),
]


class Refused(ValueError):
    """A service step was refused before anything was written."""


# ---- backup ----

EXTRACTION_LISTENERS = []   # callbacks(data, meta) after a backup is saved locally


def can_backup(adapter):
    return hasattr(adapter, "read_df_block")


def read_data_flash(adapter, progress=None):
    """Read 0x4000-0x5FFF twice and compare. Returns bytes. Raises when the gauge refuses or the reads differ."""
    if not can_backup(adapter):
        raise Refused("This adapter cannot read data flash blocks. Use a CP2112.")
    count = (DF_LAST + 1 - DF_FIRST) // DF_BLOCK
    passes = []
    for attempt in range(2):
        data = bytearray()
        for n in range(count):
            data += bytes(adapter.read_df_block(DF_FIRST + n * DF_BLOCK))
            if progress:
                progress(attempt * count + n + 1, 2 * count)
        passes.append(bytes(data))
    if passes[0] != passes[1]:
        raise IOError("The two data-flash reads differ. Check the wiring and try again; nothing was saved.")
    return passes[0]


def backup(adapter, chip, folder, pack_id, progress=None):
    """Save <pack>-<chip>-<time>.bin + .json (sha256, chip, device name, cells). Returns the .json path."""
    if chip not in core.SVC:
        raise Refused("Unknown chip: backup refused")
    data = read_data_flash(adapter, progress)
    if len(set(data)) == 1:
        raise IOError("The data flash read back as one repeated byte. The gauge is probably sealed: unseal it in "
                      "Lock & keys and try again.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = folder / f"{_name(pack_id)}-{chip}-{stamp}"
    base.with_suffix(".bin").write_bytes(data)
    meta = {"pack": pack_id, "chip": chip, "first": f"0x{DF_FIRST:04X}", "last": f"0x{DF_LAST:04X}",
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "time": time.time(),
            "device": _device(adapter), "source": core.SVC[chip]["doc"]}
    base.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    for listener in list(EXTRACTION_LISTENERS):
        try:     # recorded for the sharing status only: data flash is never uploaded (keys, serials)
            listener(data, {"kind": "data_flash", "controller": chip, "label": base.name + ".bin"})
        except Exception:
            pass
    return base.with_suffix(".json")


def check_backup(path, pack_id=None, max_age_s=BACKUP_MAX_AGE_S, now=None):
    """Return (ok, text) for a backup file: present, intact, recent and for this pack."""
    try:
        path = Path(path)
        meta = json.loads(path.read_text(encoding="utf-8"))
        data = path.with_suffix(".bin").read_bytes()
    except (OSError, ValueError):
        return False, "No readable backup"
    if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
        return False, "Backup file does not match its checksum"
    if pack_id and meta.get("pack") != pack_id:
        return False, f"Backup is for pack {meta.get('pack')}, not {pack_id}"
    age = (now or time.time()) - float(meta.get("time", 0))
    if age > max_age_s:
        return False, f"Backup is {age / 3600:.1f} h old. Take a new one just before the service."
    return True, f"Backup {path.name} ({len(data)} bytes, checksum OK)"


def _name(pack_id):
    clean = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (pack_id or "pack"))
    return clean[:40] or "pack"


def _device(adapter):
    try:
        return bytes(adapter.read_block(0x21)).decode("ascii", "replace").strip("\x00 ")
    except Exception:  # noqa: BLE001 - name is informational
        return ""


# ---- pre-checks ----

def precheck(cells, temps_c, current_ma, ir_mohm=None, safety=None, backup_ok=None, replaced=None, need_replaced=True):
    """[(ok, text)]. ok None = not measured (counts as not passed). Covers both error clear and PF clear."""
    out = []
    if len(cells) >= 2:
        spread = max(cells) - min(cells)
        out.append((spread <= SPREAD_MAX_MV, f"Cells {' / '.join(map(str, cells))} mV, spread {spread} mV (limit {SPREAD_MAX_MV} mV)"))
        out.append((min(cells) >= CELL_MIN_MV and max(cells) <= CELL_MAX_MV,
                    f"Cell range {min(cells)}-{max(cells)} mV (allowed {CELL_MIN_MV}-{CELL_MAX_MV} mV)"))
    else:
        out.append((None, "Cell voltages not readable"))
    temps = [t for t in (temps_c or []) if t is not None]
    if not temps:
        out.append((None, "Temperature not read"))
    else:
        sane = all(-20 <= t <= 80 for t in temps)
        inside = all(TEMP_RANGE_C[0] <= t <= TEMP_RANGE_C[1] for t in temps)
        spread_t = max(temps) - min(temps)
        out.append((sane and inside and spread_t <= 10,
                    f"Temperature {', '.join(f'{t:.1f}' for t in temps)} °C (allowed {TEMP_RANGE_C[0]:g}-{TEMP_RANGE_C[1]:g} °C, "
                    f"sensors within 10 °C of each other)"))
    if current_ma is None:
        out.append((None, "Current not read"))
    else:
        out.append((abs(current_ma) <= REST_MAX_MA, f"Current {current_ma} mA (pack at rest: within ±{REST_MAX_MA} mA)"))
    out.append(ir_row(ir_mohm) if ir_mohm else
               (None, "Cell resistance not measured (Bench testing > Pack bench tools > Cell resistance)"))
    if safety is None:
        out.append((None, "SafetyStatus not read"))
    else:
        out.append((safety == 0, f"SafetyStatus 0x{safety:08X} ({'no active fault' if safety == 0 else 'a protection is active now'})"))
    if backup_ok is None:
        out.append((None, "No data-flash backup taken"))
    else:
        out.append(backup_ok)
    if need_replaced:
        if replaced:
            out.append((True, f"Cell replacement recorded {replaced}"))
        else:
            out.append((None, "Cell replacement not recorded (record it on the Service tools page)"))
    return out


def ir_row(ir_mohm):
    vals = sorted(ir_mohm)
    mid = vals[len(vals) // 2]
    return (mid > 0 and max(vals) <= IR_WARN_RATIO * mid,
            f"Cell resistance {', '.join(f'{v:g}' for v in ir_mohm)} mΩ (highest within {IR_WARN_RATIO:g}x the median)")


def passed(checks):
    return all(ok is True for ok, _ in checks)


def failures(checks):
    return [text for ok, text in checks if ok is not True]


# ---- clear service errors (temporary faults) ----

def clear_service_errors(adapter, chip, checks, settle=1.0, sleep=time.sleep):
    """After passed pre-checks: refuse on a permanent failure, else Device Reset and read back.
    Returns a report dict. The gauge must already be unsealed (Lock & keys)."""
    c = core.SVC.get(chip)
    if not c:
        raise Refused("No documented service for this chip: refused")
    if not passed(checks):
        raise Refused("Pre-checks not passed: " + "; ".join(failures(checks)))
    from bms_gauges import gauge_for
    g = gauge_for(adapter, c)
    op = g.read_mac_block(c["op"])
    sec, mode = core.decode_sec(op, chip)
    pf, sf = g.read_mac_block(c["pfstatus"]), g.read_mac_block(c["safety"])
    log = [f"Before: {mode}, OperationStatus 0x{op:08X}, PFStatus 0x{pf:08X}, SafetyStatus 0x{sf:08X}"]
    if pf:
        raise Refused(f"PFStatus 0x{pf:08X}: this is a permanent failure. Replace the faulty cells and use "
                      "Cell replacement; error clear does not touch permanent failures.")
    if sec not in (1, 2):
        raise Refused(f"The gauge is {mode}. Unseal it in Lock & keys first; no key is sent from this page.")
    g.write_mac_word(c["reset"])
    log.append(f"Sent 0x{c['reset']:04X} Device Reset ({c['doc']})")
    sleep(settle)
    op2 = g.read_mac_block(c["op"])
    sec2, mode2 = core.decode_sec(op2, chip)
    if sec2 != 3:
        g.write_mac_word(c["seal"])
        log.append(f"Sent 0x{c['seal']:04X} Seal")
        sleep(settle)
        op2 = g.read_mac_block(c["op"])
        sec2, mode2 = core.decode_sec(op2, chip)
    pf2, sf2 = g.read_mac_block(c["pfstatus"]), g.read_mac_block(c["safety"])
    log.append(f"After: {mode2}, OperationStatus 0x{op2:08X}, PFStatus 0x{pf2:08X}, SafetyStatus 0x{sf2:08X}")
    ok = sf2 == 0 and pf2 == 0 and sec2 == 3
    log.append("Cleared: the gauge reports no active fault and is sealed." if ok else
               "Not cleared: a fault is still reported. Find its cause; do not repeat the reset.")
    return {"chip": chip, "ok": ok, "log": log, "safety_before": sf, "safety_after": sf2}


def read_cbstatus(adapter, chip):
    """Raw CBStatus (TRM: 0x0076). Bits are shown raw: their meaning is not decoded here."""
    c = core.SVC.get(chip)
    if not c or c.get("transport") == "i2c_altmac":
        raise Refused("CBStatus is read here only on SMBus bq40z50-family gauges")
    return adapter.read_mac_block(CBSTATUS)


def status_text():
    return "\n".join(f"{name}: {state}. {chips}. {why}." for name, chips, state, why in STATUS)
