"""BQ40Z50-R4 diagnostics. TI SLUUCH2, ManufacturerAccess 0051, 0053, 0054."""
from datetime import datetime, timezone
from bms_core import decode_sec

COPYRIGHT = "© 2026 Shubietah"
PROFILE = "BQ40Z50-R4"
PF = (
    "SUV cell undervoltage", "SOV cell overvoltage", "SOCC charge overcurrent",
    "SOCD discharge overcurrent", "SOT cell overheating", "COVL overvoltage latch",
    "SOTF FET overheating", "QIM QMax imbalance", "CB balancing fault",
    "IMP impedance fault", "CD capacity degradation", "VIMR voltage imbalance at rest",
    "VIMA voltage imbalance under load", "AOLDL overload latch", "ASCCL charge short latch",
    "ASCDL discharge short latch", "CFETF charge FET", "DFETF discharge FET",
    "OCDL discharge current latch", "FUSE fuse fault (physical state unverified)",
    "AFER analog front-end register", "AFEC analog front-end communication",
    "2LVL secondary protector", "PTC protection fault", "IFC instruction flash checksum",
    "FORCE manual permanent failure", "DFW data flash wear", None,
    "TS1 open thermistor", "TS2 open thermistor", "TS3 open thermistor", "TS4 open thermistor",
)
SAFETY = (
    "CUV cell undervoltage", "COV cell overvoltage", "OCC1 charge overcurrent 1",
    "OCC2 charge overcurrent 2", "OCD1 discharge overcurrent 1", "OCD2 discharge overcurrent 2",
    "AOLD discharge overload", "AOLDL overload latch", "ASCC charge short",
    "ASCCL charge short latch", "ASCD discharge short", "ASCDL discharge short latch",
    "OTC hot during charge", "OTD hot during discharge", "CUVC compensated undervoltage",
    None, "OTF FET overheating", None, "PTO precharge timeout", None, "CTO charge timeout",
    None, "OC overcharge", "CHGC excess charge current", "CHGV excess charge voltage",
    "PCHGC excess precharge current", "UTC cold during charge", "UTD cold during discharge",
    "COVL overvoltage latch", "OCDL discharge overcurrent latch", None, None,
)


def snapshot(adapter, profile):
    if profile != PROFILE:
        raise ValueError("Confirm the exact R4 revision before reading.")
    result = {"profile": profile, "adapter": adapter.name,
              "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for name, sub in (("SafetyStatus", 0x51), ("PFStatus", 0x53), ("OperationStatus", 0x54)):
        value = adapter.read_mac_block(sub)
        if type(value) is not int or not 0 <= value < 0xffffffff:
            raise ValueError("Invalid " + name)
        result[name] = value
    if decode_sec(result["OperationStatus"])[0] == 0:
        raise ValueError("Reserved security mode. Check the profile and transport.")
    return result


def report(now, before=None):
    lines = [COPYRIGHT, "Selected profile " + now["profile"], now["adapter"], now["utc"]]
    if before:
        lines.append("Previous reading " + before["utc"] + " (verify same pack)")
    for name, table in (("SafetyStatus", SAFETY), ("PFStatus", PF), ("OperationStatus", None)):
        value = now[name]
        lines.append("\n%s  0x%08X" % (name, value))
        if before:
            lines.append("Previous 0x%08X   Changed bits 0x%08X" % (before[name], before[name] ^ value))
        if table:
            for bit, label in enumerate(table):
                if value & (1 << bit):
                    lines.append("  %d   %s" % (bit, label or "Reserved / unknown — verify revision"))
            if not value:
                lines.append("No flags in this register")
        else:
            lines.append("Security mode " + decode_sec(value)[1])
    if now["PFStatus"] or now["SafetyStatus"]:
        lines.append("\nFault recorded. Keep pack out of service. Review the OEM fault log and repair procedure.")
    lines.append("Snapshot only. It cannot establish the original cause or certify a safe pack.")
    return "\n".join(lines)
