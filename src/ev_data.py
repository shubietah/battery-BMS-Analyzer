"""EV measurements. No battery commands or access to the SBS adapter."""
import csv
import io
import math
import re
import socket
import statistics
from dataclasses import dataclass
from pathlib import Path

HEADER = "pack,module,group,rest_mv,load_mv,step_a,temp_c,soc_pct".split(",")
LIMIT = 131072
TCP = "Wi-Fi / Ethernet • TCP"
SERIAL = "Bluetooth Classic / USB • serial"


@dataclass(frozen=True)
class Reading:
    pack: str
    module: str
    group: str
    rest: float
    load: float
    step: float
    temp: float
    soc: float

    @property
    def sag(self):
        return self.rest - self.load

    @property
    def resistance(self):
        return self.sag / self.step if self.sag >= 0 else None

    @property
    def key(self):
        return self.module, self.group


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError("Capture exceeds 128 KiB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if next(reader, []) != HEADER:
        raise ValueError("Expected CSV header: " + ",".join(HEADER))
    rows = []
    seen = set()
    for n, fields in enumerate(reader, 2):
        if len(fields) != 8 or not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", f)
                                       for f in fields[:3]):
            raise ValueError(f"Row {n}: invalid identifier or column count")
        nums = list(map(float, fields[3:]))
        if not all(map(math.isfinite, nums)):
            raise ValueError(f"Row {n}: non-finite number")
        r = Reading(*fields[:3], *nums)
        if not (0 < r.rest <= 6000 and 0 < r.load <= 6000 and 0.01 <= r.step <= 5000
                and -100 <= r.temp <= 250 and 0 <= r.soc <= 100):
            raise ValueError(f"Row {n}: check units, SOC and positive discharge step")
        if r.key in seen or len(rows) >= 512:
            raise ValueError(f"Row {n}: duplicate group or over 512 groups")
        if rows and (r.pack, r.step, r.soc) != (rows[0].pack, rows[0].step, rows[0].soc):
            raise ValueError(f"Row {n}: use one pack, current step and SOC per capture")
        seen.add(r.key)
        rows.append(r)
    if len(rows) < 2:
        raise ValueError("At least two measured groups required")
    return rows


def read_file(path):
    with Path(path).open("rb") as f:
        return parse(f.read(LIMIT + 1))


def demo(after=False):
    text = [",".join(HEADER)]
    for i in range(96):
        rest = 3712 + (i * 7 % 13) - 6
        sag = 55 + i * 3 % 11
        if i == 41 and not after:
            rest, sag = 3690, 250
        text.append(f"DEMO-96,M{i//8+1:02},G{i+1:03},{rest},{rest-sag},50,{24+i%4},62")
    return ("\n".join(text) + "\n").encode()


def rank(rows):
    """Rank relative differences. Never turn an outlier into a repair verdict."""
    center = statistics.median(r.sag for r in rows)
    return sorted(rows, key=lambda r: abs(r.sag - center), reverse=True)


def compare(before, after):
    old = {r.key: r for r in before}
    if before[0].pack != after[0].pack or old.keys() != {r.key for r in after}:
        raise ValueError("Pack ID and all module/group identifiers must match")
    if (before[0].step, before[0].soc) != (after[0].step, after[0].soc):
        raise ValueError("Match the discharge step and SOC to the baseline")
    return [(old[r.key], r) for r in after]


def drivers():
    """Inventory only. Do not execute vendor DLLs while enumerating."""
    try:
        import winreg as reg
    except ImportError:
        return ["Windows driver inventory requires Windows."]
    found = []
    for version in ("04.04", "05.00"):
        for bits, view in ((32, reg.KEY_WOW64_32KEY), (64, reg.KEY_WOW64_64KEY)):
            try:
                with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, "SOFTWARE\\PassThruSupport." + version,
                                 0, reg.KEY_READ | view) as root:
                    for i in range(reg.QueryInfoKey(root)[0]):
                        try:
                            with reg.OpenKey(root, reg.EnumKey(root, i)) as key:
                                name = reg.QueryValueEx(key, "Name")[0]
                                dll = reg.QueryValueEx(key, "FunctionLibrary")[0]
                                found.append(f"{name}   •   {version} / {bits}-bit view   •   {dll}")
                        except OSError:
                            continue
            except OSError:
                continue
    return found or ["No registered J2534 driver found in the checked registry views."]


def receive(read, stopped):
    """One UTF-8 CSV snapshot terminated by a blank line, fragmented as needed."""
    buf = bytearray()
    while not stopped.is_set():
        chunk = read()
        if not chunk:
            raise ValueError("Timeout or closed interface before complete capture")
        buf.extend(chunk)
        if len(buf) > LIMIT + 2:
            raise ValueError("Capture too large")
        data = bytes(buf).replace(b"\r\n", b"\n")
        if b"\n\n" in data:
            return parse(data.split(b"\n\n", 1)[0])
    raise ValueError("Cancelled")


def capture(mode, target, number, stopped):
    if mode == TCP:
        with socket.create_connection((target, number), timeout=5) as sock:
            return receive(lambda: sock.recv(4096), stopped)
    if mode != SERIAL:
        raise ValueError("Unknown transport")
    import serial
    with serial.Serial(port=None, baudrate=number, timeout=5) as port:
        port.dtr = port.rts = False
        port.port = target
        port.open()
        return receive(lambda: port.read(min(4096, port.in_waiting or 1)), stopped)
