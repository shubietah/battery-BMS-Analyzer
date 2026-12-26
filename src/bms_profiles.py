"""Profile-specific diagnostics. Tables are indexed from bit zero. See docs/PROFILES.md."""
import csv
import controller_catalog as catalog
import re
from bms_diagnostics import PF, SAFETY
from bms_sbs import STATUS_BITS, SBS_ERRORS, FLAG_HELP
from bms_core import decode_sec

BLOCK = {"BQ40Z80": "SLUUBT5C", "BQ4050": "SLUUAQ3A", "BQ78350-R1": "SLUUBD3E"}
LEGACY = {"BQ20Z45": "SLUU313A", "BQ20Z65-R1": "SLUU386",
          "BQ20Z75": "SLUU310", "BQ20Z90-V110": "SLUU264A"}
OFFLINE = {"BQ28Z610": "SLUUA65E • I²C, use the TI tool to acquire the registers", "BQ78Z100": "SLUUB63A • I²C service only"}
DIRECT = {"BQ30Z554-R1": "SLUUA79 • direct block reads, access may be restricted"}
GENERIC = ("BQ3060", "BQ20Z70", "BQ20Z80-V110", "BQ20Z95", "BQ20Z40", "BQ20Z60-R1",
           "BQ41Z50", "BQ40Z55", "BQ2083", "BQ2084", "BQ2085", "BQ80201", "M37512", "MAX1781", "R2J240", "SN8030", "BQ208X", "BQ20869",
           "BQ30Z55", "BQ78350", "BQ20Z65", "BQ20Z90", "BQ8030", "BQ8055", "BQ9000",
           "RAJ240090", "RAJ240100", "RAJ240 series", "PIC-based BMS", "SANYO pack (SBS)", "Other SBS")
PROFILES = {**BLOCK, **LEGACY, **OFFLINE, **DIRECT, "BQ40Z60": "SLUUA04D • documented service",
            **dict.fromkeys(GENERIC, "OEM firmware • only for confirmed SBS packs at 0x0B")}
DEFAULT = "BQ40Z50 family (R4 diagnostics)"
MAKITA = "Makita LXT • OBI"
CUSTOM = "Custom 4S–23S • CSV"
EXTRA = tuple(n for n in catalog.INDEX if n not in PROFILES)
SPECIAL = (*EXTRA, catalog.LAPTOP, catalog.DYSON, catalog.DYSON_LINE)
GROUPS = {
    'TI gauges': (DEFAULT, *(m for m in (*PROFILES,*EXTRA) if m.startswith('BQ') and m not in ('BQ8030','BQ8055','BQ9000'))),
    'Laptop / SBS': (catalog.LAPTOP, *(m for m in PROFILES if not m.startswith('BQ') or m in ('BQ8030','BQ8055','BQ9000'))),
    'Power tools': (MAKITA, *(r['family'] for r in catalog.TOOLS if not r['family'].startswith('Dyson'))),
    'Dyson': (catalog.DYSON, catalog.DYSON_LINE, *(r['family'] for r in catalog.TOOLS if r['family'].startswith('Dyson'))),
    'Smart BMS': (*catalog.SMART, CUSTOM),
}
CHOICES = tuple(name for names in GROUPS.values() for name in names)
DYSON_PIC, DYSON_LINE = catalog.DYSON, catalog.DYSON_LINE
DYSON = (DYSON_PIC, DYSON_LINE)
NO_SBS = (MAKITA, CUSTOM, *SPECIAL)   # profiles that never use the SBS reader


def mapped(table, reserved=(), changes=None):
    return tuple((changes or {}).get(i, None if i in reserved else name)
                 for i, name in enumerate(table))


def flags(s):
    return tuple(None if word == "-" else word for word in s.split())


L1 = "PFIN SOV SOT1C SOT1D CIM_R CFETF DFETF DFF AFE_C AFE_P SOCC SOCD "
L2 = "PFIN SOV SOTC SOTD CIM CFETF DFETF DFF AFE_C "
PFS = {
    "BQ40Z80": mapped(PF, (25,)),
    "BQ4050": mapped(PF, (5, 7, 8, 9, 10, 13, 14, 15, 18), {25: "OPNCELL open cell"}),
    "BQ28Z610": mapped(PF, set(range(32)) - {1, 11, 12, 16, 17, 24, 26}),
    "BQ78350-R1": flags("SUV SOV SOCC SOCD SOT VIMR CFETF DFETF AFER AFEC AFE_OVRD AFE_XRDY TS1 TS2 TS3 SOTF IFC DFW"),
    "BQ30Z554-R1": flags("CUV COV - - OTCE - OTF QIM CB IMP CD VIMR VIMA - - - CFETF DFET THERM FUSE AFER AFEC 2LVL PTC IFC OCECO DFW"),
    "BQ20Z45": flags(L1 + "- SUV - -"),
    "BQ20Z65-R1": flags(L1 + "SOPT1 SUV - FBF"),
    "BQ20Z75": flags(L2 + "- SOCC SOCD - - - -"),
    "BQ20Z90-V110": flags(L2 + "AFE_P SOCC SOCD SOPT - - FBF"),
}
SAFE = {
    "BQ40Z80": SAFETY, "BQ4050": mapped(SAFETY, (28, 29)),
    "BQ78350-R1": flags("CUV COV OCC OCD AOLD AOLDL ASCD ASCDL OTC OTD UTC UTD AFE_OVRD OTF OCDL - PTO - CTO - OC"),
    "BQ28Z610": flags("CUV COV OCC - OCD - AOLD - ASCC - ASCD - OTC OTD - - - - PTO - CTO - - - - - UTC UTD"),
    "BQ30Z554-R1": flags("CUV COV OCC1 OCC2 OCD1 OCD2 OLD OLDL SCC SCCL SCD SCDL OTC OTD CUVC - OTF HWD PTO - CTO - OC CHGC CHGV"),
}


def suggest(name):
    """A user-programmable DeviceName is a hint, never an authorisation."""
    key = name.strip().strip("\0").upper()
    if re.fullmatch(r"BQ40Z50(?:-R[0-9]+)?", key):
        return DEFAULT
    return key if key in PROFILES else None


def check(v, bits):
    if type(v) is not int or not 0 <= v < (1 << bits) - 1:
        raise ValueError("Missing, out-of-range or all-ones response")
    return v


def describe(v, table, bits):
    active = [str(i) + " " + (table[i] if i < len(table) and table[i] else "unknown/reserved")
              for i in range(bits) if v & (1 << i)]
    return ("0x%0*X  " % (bits // 4, v)) + (", ".join(active) or "no bits set")


def decode(model, safety, pf, op):
    width = 16 if model in LEGACY else 32
    if model not in PFS:
        raise ValueError("No manufacturer register map")
    for value in (safety, pf, op):
        check(value, width)
    if model in LEGACY:
        mode = "SS=%d FAS=%d" % ((op >> 13) & 1, (op >> 14) & 1)
    elif model in DIRECT:
        mode = "SEC=%d (verify OEM security mapping)" % ((op >> 8) & 3)
    else:
        mode = decode_sec(op)[1]
    lines = ["SafetyStatus  " + describe(safety, SAFE.get(model, ()), width),
             "PFStatus  " + describe(pf, PFS[model], width),
             "OperationStatus  0x%0*X  %s" % (width // 4, op, mode)]
    if model in LEGACY:
        lines.append("Legacy safety bits shown raw. Secondary PF registers are outside this report.")
    if model not in LEGACY and op & 0x1800:
        lines.append("OperationStatus reports safety or permanent failure mode.")
    if pf or safety or (model not in LEGACY and op & 0x1800):
        lines.append("Keep out of service. Review the OEM event log, protection circuit and cell measurements.")
    lines.append("No pack safety determination. Use the OEM service procedure for recovery.")
    return "\n".join(lines)


def read_registers(adapter, model):
    if model in BLOCK:
        return tuple(check(adapter.read_mac_block(cmd), 32) for cmd in (0x51, 0x53, 0x54))
    if model in LEGACY:
        return tuple(check(adapter.read_word(cmd), 16) for cmd in (0x51, 0x53, 0x54))
    if model in DIRECT:
        out = []
        for cmd in (0x51, 0x53, 0x54):
            data = adapter.read_block(cmd)
            if len(data) != 4:
                raise ValueError("Incomplete status block")
            out.append(check(int.from_bytes(data, "little"), 32))
        return tuple(out)
    raise ValueError("Profile has no live manufacturer registers")


def live(adapter, model):
    if model not in PROFILES or model in OFFLINE:
        raise ValueError("Use offline data for this profile")
    if model in PFS:
        return decode(model, *read_registers(adapter, model))
    status = check(adapter.read_word(0x16), 16)
    lines = ["SBS only • proprietary PF and authentication unknown",
             "BatteryStatus  0x%04X   %s" % (status, SBS_ERRORS.get(status & 15, "unknown error"))]
    lines.extend(FLAG_HELP[n] for i, n in enumerate(STATUS_BITS) if i >= 4 and status & (1 << i))
    for cmd, label in ((9, "Voltage (mV)"), (8, "Temperature (0.1 K)"), (23, "Cycle count")):
        try:
            lines.append("%s  %d" % (label, check(adapter.read_word(cmd), 16)))
        except Exception:
            lines.append(label + " unavailable")
    return "\n".join(lines)


def restart(adapter, model, confirmed):
    """Single OEM controller restart, never a PF operation or an access change."""
    if confirmed is not True or model not in BLOCK:
        raise ValueError("Restart requires a confirmed compatible model")
    identity = adapter.read_block(0x21).decode("ascii").strip("\0 ")
    if suggest(identity) != model:
        raise ValueError("Exact DeviceName required. Refer OEM aliases to the manufacturer.")
    safety, pf, op = read_registers(adapter, model)
    if safety or pf or op & 0x1800 or decode_sec(op)[0] not in (1, 2):
        raise ValueError("Restart blocked by status or security mode. Consult the manufacturer.")
    if adapter.read_word(0x0A) != 0:
        raise ValueError("Zero pack current required")
    adapter.write_mac_word(0x41)
    return "Restart requested once. Completion unverified. Reconnect and re-read before further service."


def cell_csv(stream):
    reader = csv.reader(stream)
    if [v.strip().lower() for v in next(reader, [])] != ["cell", "mv"]:
        raise ValueError("Expected CSV header cell,mV")
    cells = {}
    for line, row in enumerate(reader, 2):
        if len(row) != 2 or not all(re.fullmatch(r"[0-9]{1,5}", x.strip()) for x in row):
            raise ValueError("Invalid cell or integer mV on row %d" % line)
        i, value = map(int, row)
        if i in cells or not 1 <= i <= 23 or not 0 <= value <= 6000:
            raise ValueError("Duplicate or invalid cell/mV on row %d" % line)
        cells[i] = value
    if len(cells) < 4 or set(cells) != set(range(1, len(cells)+1)):
        raise ValueError("Require consecutive cells 1 to N, with 4 to 23 groups")
    lo, hi = min(cells, key=cells.get), max(cells, key=cells.get)
    return ("%dS  •  sum %.3f V  •  spread %d mV\nLowest C%d   Highest C%d\n" %
            (len(cells), sum(cells.values()) / 1000, cells[hi]-cells[lo], lo, hi)
            + "\n".join("C%02d   %d mV" % (i, cells[i]) for i in sorted(cells))
            + "\nVerify series count and chemistry independently. No pass/fail decision.")


def parse_hex(value, digits):
    fields = value.split()
    if len(fields) != 3 or not all(re.fullmatch(r"(?:0[xX])?[a-fA-F0-9]{%d}" % digits, f) for f in fields):
        raise ValueError("Supply three complete %d-digit values" % digits)
    return tuple(int(f, 16) for f in fields)
