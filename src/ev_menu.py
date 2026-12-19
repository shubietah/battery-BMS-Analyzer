"""EV Workshop navigation and offline analysis helpers. No device I/O."""
from collections import Counter
import csv
import hashlib
import io
import re
from pathlib import Path

MENU = (
    ("Vehicle Identification", "Setup"),
    ("Full Vehicle Scan", "Import"),
    ("BMS Live Data", "Read only"),
    ("Battery Pack Visualizer", "Chart"),
    ("Cell Health Analyzer", "Analysis"),
    ("Battery Capacity Test", "Log analysis"),
    ("Cell & Module Replacement", "Verify"),
    ("Balancing Assessment", "Analysis"),
    ("BMS Configuration", "OEM record"),
    ("Calibration & Relearning", "OEM record"),
    ("Fault Diagnosis & Repair", "Guided"),
    ("High-Voltage System", "OEM record"),
    ("Charging System", "OEM record"),
    ("Thermal Management", "Analysis"),
    ("BMS Board Repair", "Worksheet"),
    ("EEPROM & Firmware Analyzer", "File analysis"),
    ("CAN Analyzer", "Log analysis"),
    ("Bench Diagnostics", "Worksheet"),
    ("AI Troubleshooting Assistant", "Rules only"),
    ("Battery Health Certificate", "Draft only"),
    ("Repair History", "Reports"),
    ("Vehicle & BMS Database", "Catalog"),
)

FORMS = {
    9: ("Record the approved configuration from an external OEM tool. No coding is sent.",
        ("Controller identifier", "Software version", "Original configuration reference", "OEM procedure", "Verified configuration result")),
    10: ("Record an external manufacturer procedure. No relearn is initiated.",
         ("Procedure and revision", "Required conditions", "Initial values", "Final values", "Completion evidence")),
    12: ("Qualified HV service records only. Refer isolation, crash and interlock faults to the OEM process.",
         ("Isolation test reference", "Interlock status", "Precharge / contactor findings", "DTC evidence", "Technician disposition")),
    13: ("Use measured values and codes from an approved charging diagnostic tool.",
         ("AC / DC and charger ID", "Requested power (kW)", "Delivered power (kW)", "Charge inhibition reason", "OBC / EVSE codes")),
    15: ("Document board inspection and external findings. No programming or pin control.",
         ("Board and revision", "Monitor IC / controller", "Affected channels", "Reference schematic", "Finding and repair evidence")),
    18: ("Document independent bench results. No power supply or load control.",
         ("Fixture ID", "Instrument and calibration date", "Test reference", "Expected result", "Measured result and units")),
}

FILES = {
    2: "Import an external scan CSV with columns ecu,dtc,status. No active vehicle scan.",
    6: "Import a discharge CSV with columns seconds,volts,amps. Positive discharge only. No load control.",
    16: "Inspect a local binary image. File size, SHA-256 and byte counts only. No flashing.",
    17: "Import CSV with columns id,data. Use hexadecimal IDs and hexadecimal payloads. No bus access.",
}


def inspect_file(number, path):
    with Path(path).open("rb") as stream:
        raw = stream.read(8388609)
    if not raw or len(raw) > 8388608:
        raise ValueError("Select a nonempty file up to 8 MiB.")
    if number == 16:
        return (f"{len(raw):,} bytes\nSHA-256  {hashlib.sha256(raw).hexdigest()}\n"
                f"00 bytes  {raw.count(bytes([0])):,}\nFF bytes  {raw.count(bytes([255])):,}\n"
                "These counts do not establish image validity or compatibility.")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    header = {2: ["ecu", "dtc", "status"], 6: ["seconds", "volts", "amps"], 17: ["id", "data"]}[number]
    if next(reader, None) != header:
        raise ValueError("Expected " + ",".join(header))
    n = 0
    codes, frames = [], Counter()
    prev = None
    ah = wh = 0.0
    for n, fields in enumerate(reader, 1):
        if n > 100000 or len(fields) != len(header):
            raise ValueError("Invalid column count or more than 100,000 rows")
        if number == 2:
            if not all(x.strip() and x.isprintable() and len(x) <= 100 for x in fields):
                raise ValueError(f"Invalid scan row {n}")
            if n <= 250:
                codes.append("   /   ".join(fields))
        elif number == 17:
            ident, data = fields
            if not re.fullmatch(r"(0[xX])?[0-9a-fA-F]{1,8}", ident) or int(ident,16) > 0x1fffffff:
                raise ValueError(f"Invalid CAN identifier in row {n}")
            size = len(bytes.fromhex(data))
            if size > 8 and size not in (12,16,20,24,32,48,64):
                raise ValueError(f"Invalid frame size in row {n}")
            frames[int(ident,16)] += 1
        else:
            t, v, a = map(float, fields)
            if not (0 <= t <= 1e12 and 0 < v <= 5000 and 0 <= a <= 10000):
                raise ValueError(f"Invalid time, voltage or discharge current in row {n}")
            if prev:
                dt = t - prev[0]
                if not 0 < dt <= 60:
                    raise ValueError("Use increasing times with gaps no longer than 60 seconds.")
                ah += dt*(a+prev[2])/7200
                wh += dt*(v*a+prev[1]*prev[2])/7200
            prev = t,v,a
    if not n or (number == 6 and n < 2):
        raise ValueError("Insufficient samples")
    if number == 6:
        return (f"{n:,} samples   •   {ah:.3f} Ah   •   {wh:.2f} Wh\n"
                "Integrated discharge over this interval only. Full capacity and SOH are unverified.")
    if number == 2:
        return f"{n:,} external records, showing first {len(codes)}\n" + "\n".join(codes)
    return (f"{n:,} frames   •   {len(frames):,} distinct numeric IDs   •   top 100 by count\n" +
            "\n".join(f"0x{i:X}     {count:,}" for i,count in frames.most_common(100)))
