"""This laptop's battery: read-only readers for the battery of the computer the app runs on.

On a laptop the battery's fuel gauge sits on an SMBus that only the embedded controller (EC) talks to. Windows and
Linux see what the EC and the ACPI firmware pass on: capacities, cycle count, voltage, rate, names, serial and so on.
This module reads exactly that, through the documented OS interfaces, and never writes anything:

* Windows: the battery class driver (IOCTL_BATTERY_QUERY_TAG / QUERY_INFORMATION / QUERY_STATUS, the same source
  powercfg uses). The device is opened for read access only. If that fails, the root\\wmi battery classes are read
  through PowerShell.
* Linux: /sys/class/power_supply/<battery>/uevent, plus tp_smapi on older ThinkPads when it is loaded.

Every reader returns a list of battery dicts in one common shape (see ``blank``); ``derive`` adds wear and health.
"""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

# Common fields, in display order: (key, label).
FIELDS = (
    ("name", "Battery"), ("source", "Read through"), ("state", "State"), ("manufacturer", "Manufacturer"),
    ("model", "Model / device name"), ("serial", "Serial number"), ("chemistry", "Chemistry"),
    ("manufacture_date", "Manufacture date"), ("design_capacity", "Design capacity"),
    ("full_capacity", "Full-charge capacity"), ("remaining", "Remaining capacity"), ("percent", "Charge"),
    ("health", "Health (full ÷ design)"), ("wear", "Wear"), ("cycles", "Cycle count"), ("voltage", "Voltage"),
    ("design_voltage", "Design voltage"), ("current", "Current"), ("rate", "Power (rate)"),
    ("temperature", "Temperature"), ("time_left", "Time left"), ("ac", "Charger connected"),
)


def blank(name, source):
    """One battery reading. Capacities are kept in the unit the OS gives: ``cap_unit`` is mWh or mAh."""
    return {"name": name, "source": source, "state": None, "manufacturer": None, "model": None, "serial": None,
            "chemistry": None, "manufacture_date": None, "design_capacity": None, "full_capacity": None,
            "remaining": None, "cap_unit": None, "percent": None, "cycles": None, "voltage_mv": None,
            "design_voltage_mv": None, "current_ma": None, "rate_mw": None, "temperature_c": None,
            "time_left_s": None, "ac": None, "extra": {}, "raw": {}}


def derive(b):
    """Add health and wear (full-charge ÷ design). Labelled as the OS figures, not a measurement."""
    d, f = b.get("design_capacity"), b.get("full_capacity")
    b["health_pct"] = round(100.0 * f / d, 1) if d and f else None
    b["wear_pct"] = round(max(0.0, 100.0 - b["health_pct"]), 1) if b["health_pct"] is not None else None
    if b.get("percent") is None and f and b.get("remaining") is not None:
        b["percent"] = round(100.0 * b["remaining"] / f, 1)
    if b.get("current_ma") is None and b.get("rate_mw") is not None and b.get("voltage_mv"):
        b["current_ma"] = round(1000.0 * b["rate_mw"] / b["voltage_mv"])
        b["extra"]["Current"] = "worked out from power ÷ voltage"
    return b


def has_data(b):
    """A reading 'arrived' once the battery answers with any live or capacity figure."""
    return any(b.get(k) is not None for k in ("voltage_mv", "full_capacity", "design_capacity", "remaining",
                                                "percent", "cycles"))


def text_value(b, key):
    """Display text for one field (n/a when the OS does not expose it)."""
    unit = b.get("cap_unit") or ""
    fmt = {
        "design_capacity": lambda v: "%d %s" % (v, unit), "full_capacity": lambda v: "%d %s" % (v, unit),
        "remaining": lambda v: "%d %s" % (v, unit), "percent": lambda v: "%g %%" % v,
        "cycles": lambda v: str(v),
    }
    if key in fmt:
        v = b.get(key)
        return fmt[key](v) if v is not None else "n/a"
    if key == "health":
        return "%.1f %%" % b["health_pct"] if b.get("health_pct") is not None else "n/a"
    if key == "wear":
        return "%.1f %%" % b["wear_pct"] if b.get("wear_pct") is not None else "n/a"
    if key == "voltage":
        return "%.3f V" % (b["voltage_mv"] / 1000.0) if b.get("voltage_mv") is not None else "n/a"
    if key == "design_voltage":
        return "%.3f V" % (b["design_voltage_mv"] / 1000.0) if b.get("design_voltage_mv") else "n/a"
    if key == "current":
        v = b.get("current_ma")
        return "n/a" if v is None else "%.3f A%s" % (v / 1000.0, " (from power ÷ voltage)"
                                                    if "Current" in b.get("extra", {}) else "")
    if key == "rate":
        return "%.2f W" % (b["rate_mw"] / 1000.0) if b.get("rate_mw") is not None else "n/a"
    if key == "temperature":
        return "%.1f °C" % b["temperature_c"] if b.get("temperature_c") is not None else "n/a (not exposed)"
    if key == "time_left":
        s = b.get("time_left_s")
        return "n/a" if s is None else "%d h %02d min" % (s // 3600, (s % 3600) // 60)
    if key == "ac":
        return "n/a" if b.get("ac") is None else ("yes" if b["ac"] else "no")
    v = b.get(key)
    return "n/a" if v in (None, "") else str(v)


def to_text(batteries, when=None):
    lines = ["Shubietah Battery BMS Analyzer: this laptop's battery (read-only)",
             when or time.strftime("%Y-%m-%d %H:%M:%S"), ""]
    if not batteries:
        lines.append("No battery found.")
    for b in batteries:
        width = max(len(label) for _, label in FIELDS)
        for key, label in FIELDS:
            lines.append("%-*s  %s" % (width, label, text_value(b, key)))
        for k, v in sorted(b.get("extra", {}).items()):
            lines.append("%-*s  %s" % (width, k, v))
        if b.get("raw"):
            lines += ["", "Raw values from the OS:"] + ["  %s = %s" % (k, v) for k, v in sorted(b["raw"].items())]
        lines.append("")
    return "\n".join(lines) + "\n"


def to_json(batteries):
    return json.dumps(batteries, indent=2, sort_keys=True, default=str)


# ---------------------------------------------------------------------------------------------------- Linux ----
SYSFS = "/sys/class/power_supply"
TP_SMAPI = "/sys/devices/platform/smapi"


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def parse_uevent(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().replace("POWER_SUPPLY_", "").lower()] = v.strip()
    return out


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def from_sysfs(name, props, ac=None):
    """Map one power_supply battery's properties (lower-case keys, kernel units) to the common shape."""
    b = blank(name, "Linux power_supply (/sys/class/power_supply/%s)" % name)
    b["raw"] = dict(props)
    g = lambda k: _int(props.get(k))  # noqa: E731
    b["state"] = props.get("status")
    b["manufacturer"] = props.get("manufacturer")
    b["model"] = props.get("model_name")
    b["serial"] = props.get("serial_number")
    b["chemistry"] = props.get("technology")
    y, m, d = g("manufacture_year"), g("manufacture_month"), g("manufacture_day")
    if y:
        b["manufacture_date"] = "%04d-%02d-%02d" % (y, m or 1, d or 1) if m else str(y)
    if g("energy_full_design") is not None or g("energy_full") is not None:
        b["cap_unit"] = "mWh"
        conv = [(k, g("energy_" + s)) for k, s in (("design_capacity", "full_design"), ("full_capacity", "full"),
                                                    ("remaining", "now"))]
    else:
        b["cap_unit"] = "mAh"
        conv = [(k, g("charge_" + s)) for k, s in (("design_capacity", "full_design"), ("full_capacity", "full"),
                                                    ("remaining", "now"))]
    for k, v in conv:
        b[k] = v // 1000 if v is not None else None
    if b["design_capacity"] == 0:
        b["design_capacity"] = None
    b["percent"] = g("capacity")
    cyc = g("cycle_count")
    b["cycles"] = cyc if cyc is not None and cyc >= 0 else None   # some drivers report -1 for unknown
    v = g("voltage_now")
    b["voltage_mv"] = v // 1000 if v is not None else None
    dv = g("voltage_min_design") or g("voltage_max_design")
    b["design_voltage_mv"] = dv // 1000 if dv else None
    cur = g("current_now")
    if cur is not None:
        b["current_ma"] = cur // 1000
    p = g("power_now")
    if p is not None:
        b["rate_mw"] = p // 1000
    # The kernel reports current_now/power_now as positive on most ACPI batteries; sign it from the status.
    sign = -1 if (props.get("status") or "").lower() == "discharging" else 1
    for k in ("current_ma", "rate_mw"):
        if b[k] is not None:
            b[k] = sign * abs(b[k])
    t = g("temp")
    b["temperature_c"] = t / 10.0 if t is not None else None
    for k in ("time_to_empty_now", "time_to_full_now"):
        if g(k):
            b["time_left_s"] = g(k)
    b["ac"] = ac
    for k, label in (("health", "Health (driver)"), ("capacity_level", "Capacity level"),
                     ("charge_control_start_threshold", "Charge start threshold %"),
                     ("charge_control_end_threshold", "Charge stop threshold %"), ("charge_behaviour", "Charge behaviour")):
        if props.get(k):
            b["extra"][label] = props[k]
    return derive(b)


def read_tp_smapi(b, root=TP_SMAPI):
    """Older ThinkPads with tp_smapi loaded: the EC hands over a few more gauge fields (temperature, dates...)."""
    idx = "".join(c for c in b["name"] if c.isdigit()) or "0"
    base = Path(root) / ("BAT" + idx)
    if not base.is_dir():
        return b
    vals = {p.name: _read(p) for p in base.iterdir() if p.is_file()}
    b["raw"].update({"tp_smapi." + k: v for k, v in vals.items() if v is not None})
    b["source"] += " + tp_smapi"
    if vals.get("manufacture_date") and not b["manufacture_date"]:
        b["manufacture_date"] = vals["manufacture_date"]
    if vals.get("first_use_date"):
        b["extra"]["First use date"] = vals["first_use_date"]
    t = _int(vals.get("temperature"))
    if t is not None and b["temperature_c"] is None:
        b["temperature_c"] = t / 1000.0
    for key, field in (("cycle_count", "cycles"),):
        if b[field] is None and _int(vals.get(key)) is not None:
            b[field] = _int(vals.get(key))
    return b


def read_linux(root=SYSFS, smapi=TP_SMAPI):
    base = Path(root)
    if not base.is_dir():
        return []
    ac, out = None, []
    entries = sorted(base.iterdir())
    for e in entries:
        props = parse_uevent(_read(e / "uevent") or "")
        if props.get("type") == "Mains" and props.get("online") is not None:
            ac = bool(_int(props["online"])) or bool(ac)
    for e in entries:
        props = parse_uevent(_read(e / "uevent") or "")
        if props.get("type") != "Battery" or props.get("scope", "").lower() == "device":
            continue   # skip mice, keyboards and other device batteries
        if props.get("present") == "0":
            b = blank(e.name, "Linux power_supply")
            b["state"] = "not present"
            out.append(b)
            continue
        out.append(read_tp_smapi(from_sysfs(e.name, props, ac), smapi))
    return out


# -------------------------------------------------------------------------------------------------- Windows ----
FILE_DEVICE_BATTERY, METHOD_BUFFERED, FILE_READ_ACCESS = 0x29, 0, 1


def ctl_code(function):
    return (FILE_DEVICE_BATTERY << 16) | (FILE_READ_ACCESS << 14) | (function << 2) | METHOD_BUFFERED


IOCTL_BATTERY_QUERY_TAG = ctl_code(0x10)            # 0x294040
IOCTL_BATTERY_QUERY_INFORMATION = ctl_code(0x11)    # 0x294044
IOCTL_BATTERY_QUERY_STATUS = ctl_code(0x13)         # 0x29404C
LEVELS = {"information": 0, "granularity": 1, "temperature": 2, "estimated_time": 3, "device_name": 4,
          "manufacture_date": 5, "manufacture_name": 6, "unique_id": 7, "serial": 8}
UNKNOWN = 0xFFFFFFFF
UNKNOWN_RATE = -0x80000000
CHEMISTRY = {"PBAC": "Lead acid", "LION": "Li-ion", "LI-I": "Li-ion", "NICD": "NiCd", "NIMH": "NiMH",
             "NIZN": "NiZn", "LIP": "Li-polymer", "LIPO": "Li-polymer", "RAM": "Rechargeable alkaline"}
WMI_CHEMISTRY = {1: "Other", 2: "Unknown", 3: "Lead acid", 4: "NiCd", 5: "NiMH", 6: "Li-ion", 7: "Zinc air",
                 8: "Li-polymer"}


def parse_information(data):
    """BATTERY_INFORMATION (36 bytes)."""
    caps, tech, chem, design, full, a1, a2, bias, cycles = struct.unpack("<IB3x4sIIIIII", data[:36])
    chem = chem.rstrip(b"\0 ").decode("ascii", "replace")
    return {"capabilities": caps, "rechargeable": bool(tech), "chemistry_code": chem,
            "chemistry": CHEMISTRY.get(chem.upper(), chem or None), "design": design, "full": full,
            "relative": bool(caps & 0x40000000), "cycles": cycles, "alert1": a1, "alert2": a2, "bias": bias}


def parse_status(data):
    """BATTERY_STATUS (16 bytes): PowerState, Capacity, Voltage, Rate."""
    state, cap, volt, rate = struct.unpack("<IIIi", data[:16])
    return {"power_state": state, "online": bool(state & 1), "discharging": bool(state & 2),
            "charging": bool(state & 4), "critical": bool(state & 8),
            "capacity": None if cap == UNKNOWN else cap, "voltage": None if volt == UNKNOWN else volt,
            "rate": None if rate == UNKNOWN_RATE else rate}


def parse_date(data):
    """BATTERY_MANUFACTURE_DATE: Day, Month (bytes), Year (word)."""
    day, month, year = struct.unpack("<BBH", data[:4])
    return "%04d-%02d-%02d" % (year, month, day) if year and 1 <= month <= 12 and 1 <= day <= 31 else None


def parse_wstr(data):
    return data.decode("utf-16-le", "replace").split("\0")[0].strip() or None


def from_ioctl(name, info, status, strings, temperature=None, seconds=None, date=None):
    """Map the class-driver answers to the common shape."""
    b = blank(name, "Windows battery driver (IOCTL, read-only)")
    b["raw"].update({"Information." + k: v for k, v in info.items()})
    b["raw"].update({"Status." + k: v for k, v in status.items()})
    b["manufacturer"] = strings.get("manufacture_name")
    b["model"] = strings.get("device_name")
    b["serial"] = strings.get("serial")
    if strings.get("unique_id"):
        b["extra"]["Unique ID"] = strings["unique_id"]
    b["chemistry"] = info.get("chemistry")
    b["manufacture_date"] = date
    b["cap_unit"] = "%" if info.get("relative") else "mWh"
    b["design_capacity"] = info.get("design") or None
    b["full_capacity"] = info.get("full") or None
    b["remaining"] = status.get("capacity")
    b["cycles"] = info.get("cycles")
    b["voltage_mv"] = status.get("voltage")
    b["rate_mw"] = status.get("rate")
    b["ac"] = status.get("online")
    b["state"] = ("Charging" if status.get("charging") else "Discharging" if status.get("discharging")
                  else "Idle / full" if status.get("online") else "Unknown") + (" (critical)" if status.get("critical") else "")
    if temperature not in (None, 0, UNKNOWN):
        b["temperature_c"] = round(temperature / 10.0 - 273.15, 1)
    if seconds not in (None, UNKNOWN):
        b["time_left_s"] = seconds
    return derive(b)


def read_windows_ioctl():  # pragma: no cover - needs Windows
    import ctypes
    from ctypes import wintypes
    setupapi, kernel32 = ctypes.WinDLL("setupapi", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wintypes.DWORD),
                    ("Reserved", ctypes.c_void_p)]

    guid = GUID(0x72631E54, 0x78A4, 0x11D0, (ctypes.c_ubyte * 8)(0xBC, 0xF7, 0x00, 0xAA, 0x00, 0xB7, 0xB3, 0x2A))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), ctypes.c_wchar_p, ctypes.c_void_p, wintypes.DWORD]
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                     wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                          ctypes.c_void_p, wintypes.DWORD,
                                                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    kernel32.DeviceIoControl.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                         ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    INVALID = ctypes.c_void_p(-1).value
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x2 | 0x10)  # PRESENT | DEVICEINTERFACE
    if not hdev or hdev == INVALID:
        raise OSError("battery device list unavailable (error %d)" % ctypes.get_last_error())
    out = []
    try:
        for index in range(8):
            did = SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid), index, ctypes.byref(did)):
                break
            need = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), None, 0, ctypes.byref(need), None)
            if not need.value:
                continue
            buf = ctypes.create_string_buffer(need.value + 4)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize: 8 on 64-bit, 6 on 32-bit Python.
            struct.pack_into("<I", buf, 0, 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), buf, need, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            # GENERIC_READ only: every query used here is defined with FILE_READ_ACCESS.
            h = kernel32.CreateFileW(path, 0x80000000, 0x1 | 0x2, None, 3, 0x80, None)
            if not h or h == INVALID:
                raise OSError("could not open the battery for reading (error %d)" % ctypes.get_last_error())
            try:
                def ioctl(code, inp, out_size):
                    ob = ctypes.create_string_buffer(out_size)
                    got = wintypes.DWORD(0)
                    ib = ctypes.create_string_buffer(inp, len(inp))
                    if not kernel32.DeviceIoControl(h, code, ib, len(inp), ob, out_size, ctypes.byref(got), None):
                        return None
                    return ob.raw[:got.value]

                tag_raw = ioctl(IOCTL_BATTERY_QUERY_TAG, struct.pack("<I", 0), 4)
                tag = struct.unpack("<I", tag_raw)[0] if tag_raw and len(tag_raw) >= 4 else 0
                if not tag:
                    continue

                def query(level, size, at_rate=0):
                    return ioctl(IOCTL_BATTERY_QUERY_INFORMATION, struct.pack("<IIi", tag, LEVELS[level], at_rate), size)

                info_raw = query("information", 36)
                info = parse_information(info_raw) if info_raw and len(info_raw) >= 36 else {}
                st_raw = ioctl(IOCTL_BATTERY_QUERY_STATUS, struct.pack("<IIIII", tag, 0, 0, 0, 0), 16)
                status = parse_status(st_raw) if st_raw and len(st_raw) >= 16 else {}
                strings = {}
                for level in ("device_name", "manufacture_name", "serial", "unique_id"):
                    raw = query(level, 512)
                    if raw:
                        strings[level] = parse_wstr(raw)
                t = query("temperature", 4)
                e = query("estimated_time", 4)
                d = query("manufacture_date", 4)
                out.append(from_ioctl("Battery %d" % (index + 1), info, status, strings,
                                      struct.unpack("<I", t)[0] if t and len(t) >= 4 else None,
                                      struct.unpack("<I", e)[0] if e and len(e) >= 4 else None,
                                      parse_date(d) if d and len(d) >= 4 else None))
            finally:
                kernel32.CloseHandle(h)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return out


WMI_SCRIPT = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$o=@{};foreach($c in 'BatteryStaticData','BatteryFullChargedCapacity','BatteryStatus','BatteryCycleCount',"
    "'BatteryTemperature'){$o[$c]=@(Get-CimInstance -Namespace root/wmi -ClassName $c | "
    "Select-Object * -ExcludeProperty Cim*,PSComputerName)};"
    "$o['Win32_Battery']=@(Get-CimInstance Win32_Battery | Select-Object Name,DeviceID,Chemistry,DesignVoltage,"
    "EstimatedChargeRemaining,EstimatedRunTime,BatteryStatus);$o | ConvertTo-Json -Depth 4 -Compress")


# Windows 7 ships PowerShell 2.0 (no Get-CimInstance, no ConvertTo-Json). Same classes through Get-WmiObject,
# printed as one "@Class" line per instance followed by "Property=value" lines.
LEGACY_WMI_SCRIPT = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$skip='Scope','Path','Options','ClassPath','Properties','SystemProperties','Qualifiers','Site','Container','PSComputerName';"
    "function Emit($c,$items){foreach($i in @($items)){if($i -eq $null){continue};Write-Output ('@'+$c);"
    "foreach($p in $i.PSObject.Properties){if($p.Name -notlike '__*' -and $skip -notcontains $p.Name -and $p.Value -ne $null){"
    "Write-Output ($p.Name+'='+(([string]$p.Value) -replace '[\\r\\n]',' '))}}}};"
    "foreach($c in 'BatteryStaticData','BatteryFullChargedCapacity','BatteryStatus','BatteryCycleCount',"
    "'BatteryTemperature'){Emit $c (Get-WmiObject -Namespace root\\wmi -Class $c)};"
    "Emit 'Win32_Battery' (Get-WmiObject Win32_Battery)")


def parse_wmi_lines(text, singles=()):
    """Turn LEGACY_WMI_SCRIPT-style output into {class: [instance dicts]} (or one dict for names in singles)."""
    data, item = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("@"):
            group, item = line[1:], {}
            if group in singles:
                data[group] = item
            else:
                data.setdefault(group, []).append(item)
        elif item is not None and "=" in line:
            key, value = line.split("=", 1)
            if value in ("True", "False"):
                value = value == "True"
            elif value.lstrip("-").isdigit():
                value = int(value)
            item[key] = value
    return data


def legacy_windows():
    """Windows 7 / Server 2008 R2 or older, where PowerShell may be 2.0."""
    return os.name == "nt" and tuple(sys.getwindowsversion()[:2]) <= (6, 1)


def from_wmi(data):
    """Map the PowerShell/CIM answer (dict of class -> list of instances) to the common shape."""
    first = lambda c: (data.get(c) or [{}])[0] if isinstance(data.get(c), list) else (data.get(c) or {})  # noqa: E731
    st, full, stat, cyc, temp, w32 = (first(c) for c in ("BatteryStaticData", "BatteryFullChargedCapacity",
                                                        "BatteryStatus", "BatteryCycleCount", "BatteryTemperature",
                                                        "Win32_Battery"))
    if not any((st, full, stat, w32)):
        return []
    b = blank(st.get("DeviceName") or w32.get("Name") or "Battery 1", "Windows WMI (root\\wmi, read-only)")
    for name, inst in (("Static", st), ("Full", full), ("Status", stat), ("Cycle", cyc), ("Temp", temp), ("Win32", w32)):
        b["raw"].update({"%s.%s" % (name, k): v for k, v in inst.items() if v not in (None, "")})
    b["manufacturer"] = st.get("ManufactureName")
    b["model"] = st.get("DeviceName") or w32.get("Name")
    b["serial"] = st.get("SerialNumber")
    if st.get("UniqueID"):
        b["extra"]["Unique ID"] = st["UniqueID"]
    chem = st.get("Chemistry")
    if isinstance(chem, int) and chem > 0:
        chem = struct.pack("<I", chem).rstrip(b"\0").decode("ascii", "replace")
    b["chemistry"] = CHEMISTRY.get(str(chem).upper(), chem) if chem else WMI_CHEMISTRY.get(w32.get("Chemistry"))
    md = str(st.get("ManufactureDate") or "")
    if len(md) >= 8 and md[:8].isdigit() and not md.startswith("0000"):
        b["manufacture_date"] = "%s-%s-%s" % (md[:4], md[4:6], md[6:8])
    b["cap_unit"] = "mWh"
    b["design_capacity"] = st.get("DesignedCapacity") or None
    b["full_capacity"] = full.get("FullChargedCapacity") or None
    b["remaining"] = stat.get("RemainingCapacity")
    b["percent"] = w32.get("EstimatedChargeRemaining") if b["remaining"] is None else None
    b["cycles"] = cyc.get("CycleCount")
    b["voltage_mv"] = stat.get("Voltage") or None
    if w32.get("DesignVoltage"):
        b["design_voltage_mv"] = w32["DesignVoltage"]
    rate = stat.get("ChargeRate") or 0
    dis = stat.get("DischargeRate") or 0
    if stat:
        b["rate_mw"] = rate if rate else -dis
        b["ac"] = bool(stat.get("PowerOnline"))
        b["state"] = "Charging" if stat.get("Charging") else "Discharging" if stat.get("Discharging") else "Idle / full"
    t = temp.get("Temperature")
    if t:
        b["temperature_c"] = round(t / 10.0 - 273.15, 1)
    return [derive(b)]


def _system32(exe, *sub):
    path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", *(sub + (exe,)))
    return path if os.path.isfile(path) else exe


def read_windows_wmi():  # pragma: no cover - needs Windows
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    res = subprocess.run([_system32("powershell.exe", "WindowsPowerShell", "v1.0"), "-NoProfile", "-NonInteractive", "-Command", WMI_SCRIPT],
                         capture_output=True, text=True, timeout=30, creationflags=flags)
    out = res.stdout.strip()
    if out or not legacy_windows():
        return from_wmi(json.loads(out)) if out else []
    res = subprocess.run([_system32("powershell.exe", "WindowsPowerShell", "v1.0"), "-NoProfile", "-NonInteractive", "-Command",
                          LEGACY_WMI_SCRIPT], capture_output=True, text=True, timeout=30, creationflags=flags)
    return from_wmi(parse_wmi_lines(res.stdout))


def read_windows():  # pragma: no cover - needs Windows
    errors = []
    try:
        found = read_windows_ioctl()
        if any(has_data(b) for b in found):
            return found
    except Exception as exc:  # noqa: BLE001
        errors.append("battery driver: %s" % exc)
    try:
        return read_windows_wmi()
    except Exception as exc:  # noqa: BLE001
        errors.append("WMI: %s" % exc)
        raise OSError("; ".join(errors))


def read_all():
    """Read every system battery once. Raises OSError on an unsupported platform."""
    if os.name == "nt":
        return read_windows()
    if sys.platform.startswith("linux"):
        return read_linux()
    raise OSError("Reading this computer's battery is supported on Windows and Linux.")


def battery_report(dest):  # pragma: no cover - needs Windows
    """Windows only: ask powercfg for its battery report (capacity history), read-only, saved as HTML."""
    flags = 0x08000000 if os.name == "nt" else 0
    res = subprocess.run([_system32("powercfg.exe"), "/batteryreport", "/output", str(dest)], capture_output=True, text=True,
                         timeout=60, creationflags=flags)
    if res.returncode != 0 or not Path(dest).is_file():
        raise OSError((res.stdout + res.stderr).strip() or "powercfg did not write a report")
    return dest
