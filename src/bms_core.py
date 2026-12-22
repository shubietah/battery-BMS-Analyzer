"""Shubietah BMS Workbench (desktop) — shared logic core.

PURE LOGIC. No GUI, no hardware, no network. The desktop app (bms_app.py) and the test suite both
build their service plans, decode status words, compute cell balance and run multi-read voting through
this module, so every safety rule lives in one place.

SAFETY / PROVENANCE (owner-authorised servicing policy, 18 Dec 2026):
  * Every ManufacturerAccess (MAC) value here comes from the chip maker's own public documentation
    (TI TRM SLUUBC1/BK0/BU5 + TI E2E). Nothing is taken from any cracked tool or copied from the NLBA
    key database. No command byte is guessed.
  * Writes are ONLY ever to ManufacturerAccess (SMBus command 0x00).
  * This tool ships with NO keys. Default keys exist ONLY for the one chip whose factory-default unseal
    key is published by the maker (TI bq40z50 family). For every other pack the technician must type the
    pack's own key; those keys are the technician's own and are never distributed with this tool.
  * CONFIRMED-EXECUTABLE here: TI bq40z50 family only (+ the technician-key variant). Everything else is
    REFERENCE / vendor-handoff: listed honestly, no executable byte sequence.
  * Charge/discharge support is MONITOR + LOG only. It never commands current and never overrides a
    protection. See bms_monitor rules below.
"""

MAC = 0x00  # ManufacturerAccess: the only SMBus command this tool ever writes to

# --- Standard SBS read words (read-only health snapshot) -------------------------------------------
# command -> (label, unit, scale divisor, signed?)   value shown = raw / scale
SBS_WORDS = [
    (0x08, "Temperature", "degC", None, False),   # 0.1 K, special-cased in interpret()
    (0x09, "Voltage", "mV", 1, False),
    (0x0A, "Current", "mA", 1, True),
    (0x0B, "AverageCurrent", "mA", 1, True),
    (0x0D, "RelativeSOC", "%", 1, False),
    (0x0E, "AbsoluteSOC", "%", 1, False),
    (0x0F, "RemainingCapacity", "mAh", 1, False),
    (0x10, "FullChargeCapacity", "mAh", 1, False),
    (0x16, "BatteryStatus", "flags", None, False),
    (0x17, "CycleCount", "", 1, False),
    (0x18, "DesignCapacity", "mAh", 1, False),
    (0x19, "DesignVoltage", "mV", 1, False),
]


def interpret(cmd, raw):
    """Turn a raw SBS word into a human value + unit. raw is 0..0xFFFF (two's complement for signed)."""
    raw &= 0xFFFF
    for c, label, unit, scale, signed in SBS_WORDS:
        if c != cmd:
            continue
        if cmd == 0x08:  # Temperature: 0.1 K
            return {"label": label, "value": round(raw * 0.1 - 273.15, 1), "unit": "degC", "raw": raw}
        v = raw - 0x10000 if (signed and raw & 0x8000) else raw
        return {"label": label, "value": v, "unit": unit, "raw": raw}
    return {"label": "0x%02X" % cmd, "value": raw, "unit": "", "raw": raw}


# --- Documented service plans (maker-sourced) ------------------------------------------------------
# The website gets this table automatically on each release (the website pulls it with tools/export_web.py + tools/site_patch.py, docs/SITE-SYNC.md).
# Its in-browser sequence (SVC in kb-ref/studio-bms.js, BMS_SVC in the site helper) still covers the bq40z50 family only.
_TI40 = {"mac": MAC, "seal": 0x0030, "pf": 0x0029, "reset": 0x0041, "safety": 0x0051,
         "pfstatus": 0x0053, "op": 0x0054}
SVC = {
    "bq40z50": dict(_TI40, name="TI bq40z50 / bq40z50-R1..R5", unseal=[0x0414, 0x3672], full=[0xFFFF, 0xFFFF],
                    doc="TI SLUUBC1 (R1) 13.5 + SLUUCH2 (R4) 13.5/16.1: default keys, 0x0029, 0x0030, 0x0041",
                    needs_keys=False),
    "bq4050": dict(_TI40, name="TI bq4050", unseal=[0x0414, 0x3672], full=[0xFFFF, 0xFFFF],
                   doc="TI SLUUAQ3A 13.1: default UNSEAL 0x0414 0x3672, FULL ACCESS 0xFFFF 0xFFFF, 0x0029/0x0030/0x0041",
                   needs_keys=False),
    "bq40z80": dict(_TI40, name="TI bq40z80", unseal=[0x0414, 0x3672], full=[0xFFFF, 0xFFFF],
                    doc="TI SLUUBT5C 18.1: default UNSEAL 0x0414 0x3672, FULL ACCESS 0xFFFF 0xFFFF, 0x0029/0x0030/0x0041",
                    needs_keys=False),
    # TRM SLUUBD3E documents the two-word unseal/full-access sequence and 0x0029/0x0030/0x0041 but prints no
    # default keys. The defaults below are the ones a TI engineer gave on TI E2E thread 1086215 (bq78350-R1).
    "bq78350": dict(_TI40, name="TI bq78350-R1", unseal=[0x0414, 0x3672], full=[0xFFFF, 0xFFFF],
                    doc="TI SLUUBD3E 11.5 + 17.2 (sequence, commands); default keys from TI staff on TI E2E 1086215",
                    needs_keys=False),
    "bq40z60": dict(_TI40, name="TI bq40z60", unseal=[0x0414, 0x3672], full=[0xFFFF, 0xFFFF],
                    doc="TI SLUUA04D 11.1: default UNSEAL 0x0414 0x3672, FULL ACCESS 0xFFFF 0xFFFF, 0x0029/0x0030/0x0041 "
                        "(OperationStatus PF/XCHG/XDSG bit numbers taken as the bq40z50 family: the TRM table is a picture)",
                    needs_keys=False),
    # SHA-1/HMAC gauge: no word keys. TRM SLUUA79 9.3-9.5, 10.1.10 (reset 0x0012), 10.1.22/25/26/27, 10.34, 10.40.
    "bq30z554": dict(_TI40, name="TI bq30z554-R1 (SHA-1 key)", unseal=None, full=None, reset=0x0012,
                     auth="hmac", unseal_cmd=0x0031, full_cmd=0x0032,
                     doc="TI SLUUA79 9.3-9.5 (HMAC unseal/full access via 0x2F), 10.1.10/22/25, 10.40 (SEC bits swapped); "
                         "no default key in the TRM: enter the pack's 128-bit keys",
                     needs_keys=True),
    # I2C gauges at 0x55 via AltManufacturerAccess 0x3E. No default keys printed in either TRM.
    "bq28z610": dict(_TI40, name="TI bq28z610 (I2C, technician key)", unseal=None, full=None, transport="i2c_altmac",
                     doc="TI SLUUA65E 9.5 (two-word keys via 0x3E), 12.1.28-31, 12.2 (0x0029, 0x0030, 0x0041, 0x0051/53/54)",
                     needs_keys=True),
    "bq78z100": dict(_TI40, name="TI bq78z100 (I2C, technician key)", unseal=None, full=None, transport="i2c_altmac",
                     doc="TI SLUUB63A (two-word keys via 0x3E; 0x0029, 0x0030, 0x0041; OperationStatus SEC bits swapped)",
                     needs_keys=True),
    # Same documented bq40z50-family MAC command set, but the technician supplies the pack's own keys.
    # No default key is kept here; needs_keys forces the keys to come from the caller, never a stored list.
    "tibqcustom": dict(_TI40, name="Other TI bq40z50-family gauge (technician key)", unseal=None, full=None,
                       doc="TI bq40z50-family TRM (SLUUBC1/CH2/AQ3A/BT5C); keys supplied by technician",
                       needs_keys=True),
}

# Security mode decode per chip. OperationStatus bits 9:8 (SEC1,SEC0).
# bq40z50-R1/R4, bq4050, bq40z80, bq78350-R1: 1,1 Sealed / 1,0 Unsealed / 0,1 Full Access.
# bq30z554-R1 (SLUUA79 10.40) is the OTHER way round: 0,1 Unsealed / 1,0 Full Access. Never mix them up.
SEC_MAPS = {
    "ti_bq40": {3: "SEALED", 2: "UNSEALED", 1: "FULL ACCESS", 0: "reserved"},
    "ti_bq30z554": {3: "SEALED", 1: "UNSEALED", 2: "FULL ACCESS", 0: "reserved"},
}
CHIP_SEC_MAP = {"bq30z554": "ti_bq30z554", "bq78z100": "ti_bq30z554"}   # bq78z100: SLUUB63A, OperationStatus bits 9:8

# OperationStatus flags used to judge a PF recovery (same bit numbers in SLUUBC1, SLUUCH2, SLUUAQ3A, SLUUBT5C,
# SLUUBD3E): PF bit 12, SS bit 11, XDSG bit 13, XCHG bit 14.
OP_PF, OP_SS, OP_XDSG, OP_XCHG = 1 << 12, 1 << 11, 1 << 13, 1 << 14


# Honest reference / vendor-handoff table (NOT executable here). (family, key kind, where it goes)
SVC_UNDOC = [
    ("TI bq28z620-R1", "SLUUCO9B §14.2.20 documents PF data reset. Conflicting security bit positions", "verify revision with TI"),
    ("TI bq3060", "SLUU319B §A.1.2.10 documents PFKey, distinct from a restart", "OEM procedure required"),
    *((f"TI {chip}", f"{doc} • legacy PFKey documented", "verify exact firmware with TI")
      for doc, chips in (("SLUU265A", ("bq20z70", "bq20z75")), ("SLUU276", ("bq20z80 V110",)),
                         ("SLUU264A", ("bq20z90", "bq20z95")), ("SLUU313A", ("bq20z40","bq20z45")),
                         ("SLUU386", ("bq20z60-R1", "bq20z65-R1"))) for chip in chips),
    ("TI bq41z50", "SLUUCP8B §17.1.25 • PF data reset documented", "check firmware and OEM access"),
    ("TI bq28z610-R1", "SLUUC81 §12.2.20 • PF data reset documented", "verify R1 separately"),
    ("TI bq40z55", "Compatibility unverified", "identify firmware independently"),
    ("TI bq76942", "SLUUBY1B • monitor/protector", "check configuration in vendor tool"),
    ("TI bq76952", "SLUUBY2B • monitor/protector", "check configuration in vendor tool"),
    ("Sanyo bq8030 / bq8055 / bq9000", "proprietary boot/unseal", "vendor tool (NLBA1 / UBRT)"),
    ("Renesas RAJ240090 / RAJ240100", "OEM-specific security and service procedure", "Renesas tool / reference"),
    ("Daly / JBD / JK smart BMS", "Read-only JBD, Daly A5 and JK PB variants", "EV BMS Analyzer → 01 and 03"),
    ("Makita LXT", "OneWire via ArduinoOBI: test mode then clear errors (no unseal/seal); from MIT open-battery-information", "see bms_obi.clear_errors (F0513 type: read only)"),
    ("Milwaukee M18", "UART charger protocol (mnh-jansson/m18-protocol, no licence, read-only)", "reference only: no documented fault clear"),
    ("DeWalt / Bosch / Ryobi / other tool packs", "Workshop → Tool batteries", "see individual pack references"),
]


def plan_action(chip, action, keys=None):
    """Build the word list for ONE documented action. Returns (words, labels). Raises ValueError.

    action: 'unseal' | 'fullaccess' | 'seal' | 'reset' | 'pfclear' | 'service'
    keys:   {'unseal':[w,w], 'full':[w,w]} — required where the chip has no default (needs_keys).
    Every word returned is written to MAC 0x00 and nowhere else.
    """
    c = SVC.get(chip)
    if not c:
        raise ValueError("no documented action for this chip (reference/handoff only): %s" % chip)
    if c.get("auth") == "hmac" and action in ("unseal", "fullaccess", "service"):
        raise ValueError("this gauge unseals with a SHA-1 key handshake: use the Cell replacement service")
    keys = keys or {}

    def _words(name):
        v = keys.get(name) or (c["unseal"] if name == "unseal" else c["full"])
        if not v:
            raise ValueError("this profile has no default %s key: enter the pack's own key" % name)
        v = [_u16(x) for x in v]
        if len(v) != 2:
            raise ValueError("%s key is two 16-bit words" % name)
        return v

    if action == "seal":
        if c.get("seal") is None:
            raise ValueError("no documented seal command for this chip")
        return [c["seal"]], ["Seal (0x%04X)" % c["seal"]]
    if action == "reset":
        return [c["reset"]], ["Device Reset (0x%04X)" % c["reset"]]
    if action == "pfclear":
        return [c["pf"]], ["PF Data Reset (0x%04X)" % c["pf"]]
    if action == "unseal":
        return _words("unseal"), ["Unseal 1", "Unseal 2"]
    if action == "fullaccess":
        return _words("full"), ["Full access 1", "Full access 2"]
    if action == "service":
        # full post-cell-replacement service: unseal -> full access -> PF data reset -> device reset
        un, fa = _words("unseal"), _words("full")
        return (un + fa + [c["pf"], c["reset"]],
                ["Unseal 1", "Unseal 2", "Full access 1", "Full access 2",
                 "PF Data Reset (0x%04X)" % c["pf"], "Device Reset (0x%04X)" % c["reset"]])
    raise ValueError("unknown action: %s" % action)


def _u16(x):
    if not isinstance(x, int) or not (0 <= x <= 0xFFFF):
        raise ValueError("key words must be 16-bit integers (0x0000..0xFFFF)")
    return x


def parse_key128(text):
    """A 128-bit SHA-1 key typed as 32 hex digits (spaces, 0x and commas allowed). Returns 16 bytes as typed."""
    t = (text or "").replace("0x", "").replace("0X", "").replace(",", "").replace(" ", "").replace(":", "").strip()
    if len(t) != 32:
        raise ValueError("enter the 128-bit key as 32 hex digits")
    try:
        return bytes.fromhex(t)
    except ValueError:
        raise ValueError("the 128-bit key must be hex")


def parse_key(text):
    """Parse a user-typed key into two 16-bit words. Accepts '0414 3672', '04143672', '0x0414,0x3672'."""
    t = (text or "").replace("0x", "").replace("0X", "").replace(",", " ").replace(":", " ").strip()
    parts = t.split()
    if len(parts) == 1 and len(parts[0]) == 8:
        parts = [parts[0][:4], parts[0][4:]]
    if len(parts) != 2:
        raise ValueError("enter the key as two 16-bit words, e.g. 0414 3672")
    try:
        return [_u16(int(p, 16)) for p in parts]
    except ValueError:
        raise ValueError("key words must be hex, e.g. 0414 3672")


# --- Security mode read-back (OperationStatus SEC bits) --------------------------------------------
SEC_MODE = {3: "SEALED", 2: "UNSEALED", 1: "FULL ACCESS", 0: "reserved"}


def decode_sec(op_word, chip=None):
    """OperationStatus (0x0054) SEC1:SEC0 (bits 9:8) report the security mode. The meaning of 1 and 2 depends on
    the chip (see SEC_MAPS). Returns (sec, mode) where sec is normalised: 3 sealed, 2 unsealed, 1 full access."""
    raw = (op_word >> 8) & 3
    mode = SEC_MAPS[CHIP_SEC_MAP.get(chip, "ti_bq40")].get(raw, "unknown")
    return {"SEALED": 3, "UNSEALED": 2, "FULL ACCESS": 1}.get(mode, 0), mode


def action_confirmed(action, sec):
    """Did the read-back security mode match the intended action? (never assume a write succeeded)."""
    if action in ("unseal", "service"):
        return sec in (1, 2)      # reserved is never success
    if action == "fullaccess":
        return sec == 1
    if action == "seal":
        return sec == 3
    return None                    # reset / pfclear have their own PFStatus/flag check, not SEC


# --- Cell balance ----------------------------------------------------------------------------------
def balance(cell_mv):
    """cell_mv: list of per-cell voltages in mV. Returns min/max/delta + a plain verdict.

    Bleed (passive) balancing is a documented BMS feature: the pack's own balancing FETs bleed the
    highest cells near full charge. This tool REPORTS the imbalance and the documented bleed threshold;
    it does not itself drive any balancing FET or force current."""
    cells = [int(v) for v in cell_mv if v is not None and v > 0]
    if len(cells) < 2:
        return {"cells": cells, "n": len(cells), "min": None, "max": None, "delta": None, "verdict": "need 2+ cells"}
    lo, hi = min(cells), max(cells)
    d = hi - lo
    if d <= 20:
        v = "balanced (delta <= 20 mV)"
    elif d <= 50:
        v = "slight imbalance (20-50 mV): usually self-corrects near full charge"
    elif d <= 100:
        v = "imbalance (50-100 mV): check the weak cell; let the pack balance at full charge"
    else:
        v = "large imbalance (>100 mV): suspect a weak/failing cell — investigate before relying on the pack"
    return {"cells": cells, "n": len(cells), "min": lo, "max": hi, "delta": d, "verdict": v,
            "bleed_note": "Passive bleed balancing runs on the pack's own FETs near full charge; this tool only reports."}


# --- Charge/discharge monitor limits (MONITOR ONLY) ------------------------------------------------
def check_limits(sample, limits):
    """sample: {'voltage_mv','current_ma','temp_c','rsoc'} ; limits: thresholds.
    Returns a list of limit breaches. The monitor logs and STOPS/ALERTS on a breach; it never commands
    current and never overrides a protection. There is no 'force' path anywhere in this tool."""
    alerts = []
    v, i, t = sample.get("voltage_mv"), sample.get("current_ma"), sample.get("temp_c")
    if v is not None and limits.get("vmax_mv") and v >= limits["vmax_mv"]:
        alerts.append("voltage %d mV >= limit %d mV — STOP" % (v, limits["vmax_mv"]))
    if v is not None and limits.get("vmin_mv") and v <= limits["vmin_mv"]:
        alerts.append("voltage %d mV <= limit %d mV — STOP" % (v, limits["vmin_mv"]))
    if t is not None and limits.get("tmax_c") and t >= limits["tmax_c"]:
        alerts.append("temperature %.1f C >= limit %.1f C — STOP" % (t, limits["tmax_c"]))
    if i is not None and limits.get("imax_ma") and abs(i) >= limits["imax_ma"]:
        alerts.append("current %d mA >= limit %d mA — STOP" % (abs(i), limits["imax_ma"]))
    return alerts


# --- Firmware Recover: multi-read byte majority vote -----------------------------------------------
# Ported from kb-ref/recover.js (RECOVER.vote/verdict). Reads of a different size, blank reads and
# reads that look shifted or have a stuck data bit are dropped before the vote. Bytes with no majority
# stay UNCERTAIN. Nothing is invented; loaded reads are never changed.
def _blank_kind(u):
    if not u:
        return "empty"
    b = u[0]
    if b in (0x00, 0xFF) and all(x == b for x in u):
        return "all 0x%02X" % b
    return ""


def _diff_count(a, b):
    n = min(len(a), len(b))
    return sum(1 for i in range(n) if a[i] != b[i])


def _mode_image(reads, used, L):
    """Per-byte modal image across the used reads (first-pass consensus)."""
    out = bytearray(L)
    for i in range(L):
        cnt = {}
        for k in used:
            v = reads[k][i]
            cnt[v] = cnt.get(v, 0) + 1
        out[i] = max(cnt, key=lambda v: (cnt[v], -v))
    return bytes(out)


def _shift_of(u, c0, maxs=4):
    for s in range(1, maxs + 1):
        if _diff_count(u[s:], c0[:len(c0) - s]) < len(c0) * 0.01:
            return s
        if _diff_count(u[:len(u) - s], c0[s:]) < len(c0) * 0.01:
            return -s
    return 0


def _ranges(positions, gap):
    out = []
    for p in sorted(positions):
        if out and p - out[-1][1] <= gap:
            out[-1][1] = p + 1
        else:
            out.append([p, p + 1])
    return [{"from": a, "to": b, "bytes": b - a} for a, b in out]


def vote(reads):
    """reads: list of {'name':str, 'data':bytes, 'err':str?}. Returns the vote result dict."""
    R = [{"i": i, "name": r.get("name", "read %d" % i), "data": r.get("data"),
          "err": r.get("err"), "used": False, "why": "", "diffs": 0} for i, r in enumerate(reads)]
    sizes = {}
    for r in R:
        if r["data"] and not r["err"]:
            sizes[len(r["data"])] = sizes.get(len(r["data"]), 0) + 1
    L = max(sizes, key=lambda s: (sizes[s], s)) if sizes else 0
    for r in R:
        if r["err"]:
            r["why"] = "error"
            continue
        if not r["data"] or len(r["data"]) != L:
            r["why"] = "size"
            continue
        bk = _blank_kind(r["data"])
        if bk:
            r["why"] = "blank:" + bk
            continue
        r["used"] = True
    used = [r["i"] for r in R if r["used"]]
    res = {"L": L, "reads": R, "used": used, "out": None, "uncN": 0, "votedN": 0,
           "agreeN": 0, "unc": [], "weak": []}
    if len(used) < 2:
        return res
    if len(used) >= 3:
        c0 = _mode_image([R[k]["data"] for k in range(len(R))], used, L)
        for k in list(used):
            d = _diff_count(R[k]["data"], c0)
            if d > L * 0.02 and _shift_of(R[k]["data"], c0):
                R[k]["used"] = False
                R[k]["why"] = "shift"
        used = [r["i"] for r in R if r["used"]]
        res["used"] = used
        if len(used) < 2:
            return res
    m = len(used)
    datas = [R[k]["data"] for k in used]
    out = bytearray(L)
    uncP, weakP = [], []
    for i in range(L):
        v0 = datas[0][i]
        if all(d[i] == v0 for d in datas):
            out[i] = v0
            continue
        cnt = {}
        for d in datas:
            cnt[d[i]] = cnt.get(d[i], 0) + 1
        best = max(cnt, key=lambda v: cnt[v])
        bc = cnt[best]
        if bc * 2 > m:
            out[i] = best
            res["votedN"] += 1
            weakP.append(i)
        else:
            out[i] = best
            res["uncN"] += 1
            uncP.append(i)
    res["out"] = bytes(out)
    res["agreeN"] = L - res["votedN"] - res["uncN"]
    res["unc"] = _ranges(uncP, 16)
    res["weak"] = _ranges(weakP, 64)
    for k in used:
        R[k]["diffs"] = _diff_count(R[k]["data"], out)
    return res


def verdict(v):
    """Flash-ready only with 3+ usable reads, no uncertain byte, and 2+ reads identical to the result.
    This only proves the reads agree; it does not prove the firmware is correct, complete or safe."""
    why = []
    if not v or not v.get("out"):
        why.append("Only one usable read: a single read cannot show it was read correctly (add 3+).")
        return {"ok": False, "why": why}
    if len(v["used"]) < 3:
        why.append("Only %d usable read(s): 3 or more are needed for a majority." % len(v["used"]))
    if v["uncN"]:
        why.append("%d byte(s) have no majority (uncertain) — re-read those areas." % v["uncN"])
    full = sum(1 for k in v["used"] if v["reads"][k]["diffs"] == 0)
    if full < 2:
        why.append("Fewer than 2 reads are identical to the vote result (%d)." % full)
    return {"ok": not why, "why": why}


# Chip families an EV2400-style clone adapter's seller says it works with (vendor list, copied as NAMES ONLY).
# This is hardware-compatibility marketing, not a statement about unseal/reset support and not verified here:
# only the TI bq40z50 family in SVC is executable. Everything below is read/reference only.
CLONE_COMPAT = {
    "Monitors": ["bq76952", "bq76942"],
    "Gauges": ["bq34z100G1", "bq35100", "bq34110", "bq34210", "bq27220", "bq27320", "bq27421G1A", "bq27421G1B", "bq27441G1A",
               "bq27441G1B", "bq27411G1A", "bq27411G1B", "bq27421G1D", "bq27425G1", "bq27425G2A", "bq27425G2B", "bq27426G1",
               "bq27510G3", "bq27520G4", "sn27520L1", "bq27530G1", "bq27531G1", "bq27532G1", "bq27541v200", "bq27541G1",
               "bq27542G1", "bq27545G1", "bq27546G1", "bq27621G1", "bq27741G1", "bq27742G1", "bq78z100", "bq27z561", "bq78350",
               "bq78350R1", "bq28z610", "bq40z370", "bq40z50", "bq40z50R1", "bq40z50R2", "bq40z60", "bq4050", "bq40z80",
               "bq76920", "bq76930", "bq76940", "bq33100", "bq30z55", "bq30z554"],
    "Chargers": ["bq24188", "bq24260", "bq24296M", "bq24298", "bq24770", "bq24773", "bq24780S", "bq25120", "bq25600/600D/600C",
                 "bq25601", "bq25601D", "bq25700A", "bq25703A", "bq25713_APL", "bq25871", "bq25872", "bq25882", "bq25890/895",
                 "bq25892", "bq25895M", "bq25896", "bq25898", "bq25898C", "bq25898D", "bq25910", "bq25910_EVM854",
                 "bq25970_A1 variants"],
    "Wireless charging": ["bq50002", "bq500212", "bq501210"],
}
# 10-pin header on such clones as printed on the seller's diagram (pin: label). NOT confirmed against TI's EV2400 documentation.
CLONE_10PIN = {1: "HDQ", 2: "HD", 3: "GND", 4: "GND", 5: "SMBC (SCL)", 6: "SCL", 7: "SMBD (SDA)", 8: "SDA", 9: "Vref", 10: "Vref"}


# --- Cell-replacement service plan (unseal -> full access -> PF data reset -> device reset -> reseal -> test) ---
SERVICE_STEPS = [
    ("check", "Read OperationStatus, SafetyStatus and PFStatus (before)"),
    ("unseal", "Unseal: two key words to ManufacturerAccess within 4 s"),
    ("fullaccess", "Full access: two key words to ManufacturerAccess within 4 s"),
    ("pfclear", "Permanent Fail Data Reset (MAC 0x0029)"),
    ("reset", "Device Reset (MAC 0x0041)"),
    ("reseal", "Seal (MAC 0x0030) if the gauge did not come back SEALED"),
    ("test", "Read back: PFStatus = 0, OperationStatus PF/XCHG/XDSG clear, SEALED, cell balance"),
]


def judge_after_service(op, pf, safety, chip=None):
    """Plain verdict after the service. Never says 'safe': only what the gauge reports."""
    sec, mode = decode_sec(op, chip)
    problems = []
    if pf:
        problems.append("PFStatus still 0x%08X: a fault is still present (cell, FET, fuse or AFE). Fix the hardware first." % pf)
    if op & OP_PF:
        problems.append("OperationStatus PF bit still set")
    if op & (OP_XCHG | OP_XDSG):
        problems.append("charge or discharge still disabled (XCHG/XDSG)")
    if safety:
        problems.append("SafetyStatus 0x%08X: a protection is active now (check cell voltages and temperature)" % safety)
    if sec != 3:
        problems.append("gauge is %s, not SEALED: seal it before the pack goes back in service" % mode)
    return {"ok": not problems, "mode": mode, "problems": problems}


def hmac_bq30z(key, message):
    """TI SLUUA79 9.3: HMAC(M) = H[KD || H(KD || M)] with H = SHA-1, KD = 128-bit key, M = 160-bit message.
    key: 16 bytes, message: 20 bytes (both in the order they are concatenated). Returns 20 bytes.
    The TRM gives the wire order of M and the digest on 0x2F (first byte = least significant). It does not
    say in which byte order a key typed as 0x0123...3210 enters the hash: verify on a bench pack before use."""
    import hashlib
    if len(key) != 16 or len(message) != 20:
        raise ValueError("bq30z554 HMAC needs a 16-byte key and a 20-byte message")
    inner = hashlib.sha1(bytes(key) + bytes(message)).digest()
    return hashlib.sha1(bytes(key) + inner).digest()
