"""This laptop's battery: what can be extracted from inside the laptop, read-only, and what cannot.

What CAN be saved from inside a running laptop (nothing here writes to the battery, the EC or the firmware):

* The OS battery reading (``host_battery``) as text and JSON.
* The laptop's ACPI tables (DSDT and SSDTs). They hold the BIOS side of the battery: the PNP0C0A battery device,
  its _BIF/_BIX/_BST methods and the EC fields they read the gauge's values from. Windows reads them through
  GetSystemFirmwareTable; Linux needs root for /sys/firmware/acpi/tables.
* Linux, optional: a 256-byte snapshot of the EC's RAM through the kernel's ec_sys debugfs file, opened read-only.
  The EC keeps its copy of the gauge's values there. Only when the file already exists and the app runs as root.
* Windows: powercfg's battery report (capacity history), see ``host_battery.battery_report``.

What CANNOT be read from inside the laptop is the battery's own firmware: the fuel gauge's instruction flash and
data flash. See GAUGE_NOTE.
"""
import os
from pathlib import Path
import re
import struct
import sys
import time

import host_battery as hb

LINUX_TABLES = "/sys/firmware/acpi/tables"
LINUX_EC = "/sys/kernel/debug/ec/ec0/io"

GAUGE_NOTE = """\
Why the battery's own firmware is not in this folder
====================================================
The fuel-gauge chip inside the pack (for example a TI bq20z/bq30z/bq40z, a Renesas RAJ240 or an OEM
microcontroller) sits on an SMBus that only the laptop's embedded controller (EC) talks to. Windows and Linux
never see that bus: they get the summary the EC and the ACPI firmware pass on (the values in battery-report.txt).
So, from inside the laptop:

* The gauge's instruction flash (its firmware program) cannot be read. On TI gauges it also needs the pack
  unsealed to full access and the gauge put into ROM mode, which stops the gauge until it is reset.
* The gauge's data flash (calibration, design and protection settings, lifetime and fault records) cannot be read
  either. TI gauges only return it unsealed, and most laptop makers change the unseal keys.
* Sending SMBus commands to the gauge through the EC would mean writing to the EC's SMBus registers. A wrong
  write can hang the EC or start a gauge command, so this app does not do it.

To read the gauge itself, take the pack out of the laptop and connect it to an external adapter (CP2112,
TI EV2300/EV2400 or the DIY bridge) in this app:
* Diagnose > Registers or Diagnosis reads every standard SBS register, read-only.
* Files > Data flash files reads the design fields on BQ4050 and BQ78350-R1.
* Files > EEPROM & recover > Recover takes 3 to 9 reads and votes byte by byte.
Unsealing needs the pack's own key and is a write; that stays in Service (writes) and asks you first.
"""


# ------------------------------------------------------------------------------------------------ ACPI scan ----
PNP0C0A = b"\x0c\x41\xd0\x0c\x0a"      # DWordConst EisaId("PNP0C0A"): Control Method Battery
PNP0C0D = b"\x0c\x41\xd0\x0c\x0d"      # lid, for orientation only (not reported)
OPREGION = re.compile(rb"\x5b\x80[\\^]*([A-Z_][A-Z0-9_]{3})([\x00-\x0a])")
SPACES = {0x03: "EmbeddedControl", 0x04: "SMBus", 0x0a: "PCC"}


def scan_tables(tables):
    """Look for the battery in raw AML. Returns a dict of counts and a plain verdict on the host path to the gauge."""
    found = {"control_method_battery": 0, "smart_battery_subsystem": 0, "smbus_host_controller": 0,
             "methods": {}, "regions": {}, "tables": sorted(tables)}
    for name, data in tables.items():
        found["control_method_battery"] += data.count(PNP0C0A)
        found["smart_battery_subsystem"] += data.count(b"ACPI0002")
        found["smbus_host_controller"] += data.count(b"ACPI0001")
        for m in (b"_BIF", b"_BIX", b"_BST", b"_BTP", b"_BMD", b"_BCT", b"_BTM", b"_SBS"):
            n = data.count(m)
            if n:
                found["methods"][m.decode()] = found["methods"].get(m.decode(), 0) + n
        for m in OPREGION.finditer(data):
            space = SPACES.get(m.group(2)[0])
            if space:
                found["regions"].setdefault(space, []).append("%s:%s" % (name, m.group(1).decode()))
    smbus = found["smart_battery_subsystem"] or found["smbus_host_controller"] or "SMBus" in found["regions"]
    if smbus:
        verdict = ("The ACPI firmware describes an SMBus host controller (ACPI0001/ACPI0002 or an SMBus operation "
                   "region) inside the EC. The OS can ask the EC for standard SBS values through it, but it is "
                   "still the EC's bus: no raw access to the gauge's flash from user programs.")
    elif found["control_method_battery"]:
        verdict = ("Control-method battery (PNP0C0A): the EC reads the gauge and hands the OS a summary through "
                   "_BIX/_BIF and _BST. There is no host path to the gauge's SMBus.")
    elif tables:
        verdict = "No battery device found in the saved tables (the battery may be described in a table not saved)."
    else:
        verdict = "No ACPI tables could be read."
    found["verdict"] = verdict
    return found


HEADER_LEN = 36
GAUGE_HINTS = (b"BQ20Z", b"BQ30Z", b"BQ40Z", b"BQ4050", b"BQ78350", b"BQ28Z", b"RAJ240", b"SMART BATTERY", b"SBS")


def table_check(name, data):
    """ACPI table header check: signature, declared length against bytes read, and the one-byte checksum."""
    out = {"name": name, "bytes": len(data), "signature": "", "declared_length": None, "checksum_ok": False,
           "complete": False}
    if len(data) < HEADER_LEN:
        out["problem"] = "shorter than an ACPI table header"
        return out
    out["signature"] = data[:4].decode("ascii", "replace")
    out["declared_length"] = struct.unpack_from("<I", data, 4)[0]
    out["checksum_ok"] = sum(data) & 0xFF == 0
    out["complete"] = out["declared_length"] == len(data) and out["checksum_ok"]
    if out["declared_length"] != len(data):
        out["problem"] = "declared %d bytes, read %d" % (out["declared_length"], len(data))
    elif not out["checksum_ok"]:
        out["problem"] = "checksum does not add up"
    return out


def controller_hints(tables):
    """Gauge family names written in the AML (strings or comments). A hint for the technician, never an ID."""
    hints = []
    for name, data in sorted(tables.items()):
        upper = data.upper()
        for h in GAUGE_HINTS:
            if h in upper and h not in (b"SBS",):
                hints.append("%s mentions %s" % (name, h.decode()))
    return hints


def completeness(tables, problems):
    checks = [table_check(n, d) for n, d in sorted(tables.items())]
    have_dsdt = any(c["signature"] == "DSDT" and c["complete"] for c in checks)
    incomplete = [c["name"] for c in checks if not c["complete"]]
    if not tables:
        state = "none"
    elif have_dsdt and not incomplete and not problems:
        state = "complete"
    else:
        state = "partial"
    return {"state": state, "tables": checks, "incomplete": incomplete, "dsdt": have_dsdt, "problems": list(problems)}


def scan_text(found):
    lines = ["ACPI battery scan (raw AML, best effort)", "Tables: " + (", ".join(found["tables"]) or "none"),
             "Control-method battery devices (PNP0C0A): %d" % found["control_method_battery"],
             "Smart Battery Subsystem (ACPI0002): %d" % found["smart_battery_subsystem"],
             "SMBus host controller (ACPI0001): %d" % found["smbus_host_controller"],
             "Battery methods: " + (", ".join("%s x%d" % kv for kv in sorted(found["methods"].items())) or "none")]
    for space, regs in sorted(found["regions"].items()):
        lines.append("%s operation regions: %s" % (space, ", ".join(regs[:12]) + (" ..." if len(regs) > 12 else "")))
    lines += ["", "Verdict: " + found["verdict"], "",
              "Tip: disassemble with ACPICA (iasl -d DSDT.bin) and look under the PNP0C0A device: _BIX/_BST show "
              "which EC fields hold the gauge's design capacity, cycle count, voltage and so on."]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------- table readers ----
def linux_tables(root=LINUX_TABLES):
    """DSDT and SSDT* from sysfs. Needs root; returns (tables, problems)."""
    tables, problems = {}, []
    base = Path(root)
    if not base.is_dir():
        return tables, ["%s not found" % root]
    for path in sorted(list(base.glob("DSDT*")) + list(base.glob("SSDT*")) + list(base.glob("dynamic/SSDT*"))):
        name = path.name if path.parent == base else "dynamic-" + path.name
        try:
            with open(path, "rb") as f:
                tables[name] = f.read()
        except PermissionError:
            problems.append("%s: needs root (run the app with sudo to include it)" % name)
            break
        except OSError as exc:
            problems.append("%s: %s" % (name, exc))
    return tables, problems


def windows_tables():  # pragma: no cover - needs Windows
    """DSDT and SSDT through GetSystemFirmwareTable('ACPI'). Duplicate SSDT ids return the first only."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.EnumSystemFirmwareTables.argtypes = [wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    k.GetSystemFirmwareTable.argtypes = [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    provider = struct.unpack(">I", b"ACPI")[0]
    size = k.EnumSystemFirmwareTables(provider, None, 0)
    if not size:
        return {}, ["the ACPI table list is not available (error %d)" % ctypes.get_last_error()]
    buf = ctypes.create_string_buffer(size)
    k.EnumSystemFirmwareTables(provider, buf, size)
    ids = [buf.raw[i:i + 4] for i in range(0, size, 4)]
    tables, problems, seen = {}, [], {}
    for sig in ids:
        if sig not in (b"DSDT", b"SSDT"):
            continue
        seen[sig] = seen.get(sig, 0) + 1
        if seen[sig] > 1:
            continue
        tid = struct.unpack("<I", sig)[0]
        n = k.GetSystemFirmwareTable(provider, tid, None, 0)
        if not n:
            problems.append("%s: not returned (error %d)" % (sig.decode(), ctypes.get_last_error()))
            continue
        out = ctypes.create_string_buffer(n)
        k.GetSystemFirmwareTable(provider, tid, out, n)
        tables[sig.decode()] = out.raw[:n]
    if seen.get(b"SSDT", 0) > 1:
        problems.append("Windows returns only the first of %d SSDT tables." % seen[b"SSDT"])
    return tables, problems


def acpi_tables():
    if os.name == "nt":
        return windows_tables()
    if sys.platform.startswith("linux"):
        return linux_tables()
    return {}, ["ACPI tables are read on Windows and Linux only."]


def ec_snapshot(path=LINUX_EC):
    """Linux only: 256 bytes of EC RAM from the ec_sys debugfs file, opened read-only. Returns (bytes, problem)."""
    if os.name == "nt":
        return None, "EC RAM needs a kernel driver on Windows; not read."
    if not Path(path).exists():
        return None, ("%s not available. It needs root and the ec_sys module loaded without write support "
                      "(sudo modprobe ec_sys). This app does not load modules." % path)
    try:
        with open(path, "rb") as f:   # read-only; never open this file for writing
            return f.read(256), None
    except OSError as exc:
        return None, "%s: %s" % (path, exc)


def hexdump(data, width=16):
    return "\n".join("%04X  %s  %s" % (i, " ".join("%02X" % b for b in data[i:i + width]),
                                       "".join(chr(b) if 32 <= b < 127 else "." for b in data[i:i + width]))
                     for i in range(0, len(data), width)) + "\n"


# ------------------------------------------------------------------------------------------------- extract ----
def extract(dest, batteries, include_ec=False, tables_reader=acpi_tables, ec_reader=ec_snapshot):
    """Write everything that can be read from inside the laptop into ``dest``. Returns the summary text."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    saved, problems = [], []
    (dest / "battery-report.txt").write_text(hb.to_text(batteries), encoding="utf-8")
    (dest / "battery-report.json").write_text(hb.to_json(batteries), encoding="utf-8")
    saved += ["battery-report.txt", "battery-report.json"]
    tables, issues = tables_reader()
    problems += issues
    if tables:
        (dest / "acpi").mkdir(exist_ok=True)
        for name, data in tables.items():
            (dest / "acpi" / (name + ".bin")).write_bytes(data)
            saved.append("acpi/%s.bin (%d bytes)" % (name, len(data)))
    found = scan_tables(tables)
    done = completeness(tables, issues)
    hints = controller_hints(tables)
    scan = scan_text(found) + "\nCompleteness: %s%s\n" % (done["state"], (" (incomplete: " + ", ".join(
        done["incomplete"]) + ")") if done["incomplete"] else "")
    scan += "Controller hints in AML (not an identification): " + ("; ".join(hints) or "none") + "\n"
    (dest / "acpi-battery-scan.txt").write_text(scan, encoding="utf-8")
    saved.append("acpi-battery-scan.txt")
    if include_ec:
        data, issue = ec_reader()
        if data:
            (dest / "ec-ram.bin").write_bytes(data)
            (dest / "ec-ram.txt").write_text(hexdump(data), encoding="utf-8")
            saved += ["ec-ram.bin", "ec-ram.txt"]
        if issue:
            problems.append(issue)
    import hashlib
    import json
    files = [{"file": "acpi/%s.bin" % n, "category": "acpi_reference", "sha256": hashlib.sha256(d).hexdigest(),
              "bytes": len(d), "complete": table_check(n, d)["complete"], "battery_firmware": False, "flashable": False}
             for n, d in sorted(tables.items())]
    if (dest / "ec-ram.bin").exists():
        ec = (dest / "ec-ram.bin").read_bytes()
        files.append({"file": "ec-ram.bin", "category": "ec_ram_snapshot", "sha256": hashlib.sha256(ec).hexdigest(),
                      "bytes": len(ec), "battery_firmware": False, "flashable": False})
    manifest = {"tool": "BMS Analyzer laptop extraction", "schema": 1, "completeness": done,
                "controller_hints": hints, "host_path": found["verdict"], "files": files,
                "note": "ACPI tables and EC RAM are the laptop's host data. They are not the battery gauge's firmware "
                        "or data flash and are never offered for programming or shared to the global library."}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    saved.append("manifest.json")
    summary = ["Shubietah Battery BMS Analyzer: laptop battery extraction (read-only)",
               time.strftime("%Y-%m-%d %H:%M:%S"), "", "Saved:"] + ["  " + s for s in saved]
    if problems:
        summary += ["", "Not saved:"] + ["  " + p for p in problems]
    summary += ["", "ACPI capture: %s%s" % (done["state"], ("; incomplete " + ", ".join(done["incomplete"]))
                                             if done["incomplete"] else ""),
                "Controller hints (not an identification): " + ("; ".join(hints) or "none"),
                "", "Host path to the gauge: " + found["verdict"], "", GAUGE_NOTE]
    text = "\n".join(summary) + "\n"
    (dest / "README.txt").write_text(text, encoding="utf-8")
    return text
