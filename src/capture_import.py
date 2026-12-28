"""Open logic analyser captures from AI-Logic-Analyzer (Shubietah Logic Studio / PulseView) and decode them.

Two file types are read:
  * .sr   Sigrok session v2 (a zip with "version", "metadata" and logic-1-1, logic-1-2 ... sample chunks).
          This is what AI-Logic-Analyzer, PulseView and sigrok-cli save, and what its Pico 2 bridge exports.
  * .lac  LogicAnalyzer V6 capture (JSON "Settings" with base64 samples per channel), the file the Pico 2 /
          LogicAnalyzer software saves. Burst captures are refused, as in AI-Logic-Analyzer's own importer.

Decoders: asynchronous serial (UART, optionally inverted line, parity, LSB or MSB first) and I2C / SMBus.
Everything here only reads a file. Nothing is sent to a pack.
"""
import base64
import binascii
import bisect
import configparser
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

MAX_FILE = 64 * 1024 * 1024          # bytes of a capture file
MAX_SAMPLES = 200 * 1000 * 1000      # samples per channel after unpacking
MAX_BYTES_OUT = 200000               # decoded bytes or I2C transactions kept


@dataclass
class Capture:
    rate: int                          # samples per second
    names: list                        # channel labels
    channels: list                     # one bytes object per channel, one 0/1 byte per sample
    source: str = ""

    @property
    def samples(self):
        return len(self.channels[0]) if self.channels else 0


# ---- reading files ----

_BIT = [bytes((b >> k) & 1 for b in range(256)) for k in range(8)]
_INVERT = bytes([1, 0] + [0] * 254)


def _unpack(raw, unitsize, count):
    """Split interleaved logic samples (unitsize bytes per sample, LSB = probe 1) into per-channel 0/1 bytes."""
    if unitsize < 1 or len(raw) % unitsize:
        raise ValueError("Sample data does not match the unit size")
    if len(raw) // unitsize > MAX_SAMPLES:
        raise ValueError("Capture has too many samples for this app")
    out = []
    for probe in range(count):
        lane = raw[probe // 8::unitsize]
        out.append(lane.translate(_BIT[probe % 8]))
    return out


def read_sr(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE:
        raise ValueError("Capture is larger than 64 MB")
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "metadata" not in names:
                raise ValueError("Not a sigrok session: no metadata")
            version = z.read("version").decode("ascii", "replace").strip() if "version" in names else "2"
            if version != "2":
                raise ValueError(f"Sigrok session version {version} is not supported")
            meta = configparser.ConfigParser(interpolation=None)
            meta.read_string(z.read("metadata").decode("utf-8", "replace"))
            dev = next((s for s in meta.sections() if s.startswith("device")), None)
            if dev is None:
                raise ValueError("Sigrok metadata has no device section")
            d = meta[dev]
            base = d.get("capturefile", "logic-1")
            count = int(d.get("total probes", "0"))
            unitsize = int(d.get("unitsize", "1"))
            rate = _rate(d.get("samplerate", ""))
            if not 1 <= count <= 64 or not 1 <= unitsize <= 8 or count > unitsize * 8:
                raise ValueError("Unsupported probe count or unit size")
            labels = [d.get(f"probe{i + 1}", f"D{i}") for i in range(count)]
            parts = sorted((n for n in names if n == base or re.fullmatch(re.escape(base) + r"-\d+", n)),
                           key=lambda n: int(n.rsplit("-", 1)[1]) if n != base else 0)
            if not parts:
                raise ValueError("Sigrok session has no logic samples (analog-only captures are not read)")
            total = sum(z.getinfo(n).file_size for n in parts)
            if total > MAX_SAMPLES * unitsize or total > 4 * MAX_FILE:
                raise ValueError("Capture is too large to decode here")
            raw = b"".join(z.read(n) for n in parts)
    except zipfile.BadZipFile:
        raise ValueError("Not a sigrok .sr file (not a zip archive)") from None
    except (KeyError, configparser.Error) as exc:
        raise ValueError(f"Sigrok metadata is not readable: {exc}") from None
    return Capture(rate, labels, _unpack(raw, unitsize, count), path.name)


def _rate(text):
    m = re.fullmatch(r"\s*([0-9.]+)\s*([kKmMgG]?)\s*[Hh]z\s*", text)
    if not m:
        raise ValueError("Sigrok metadata has no sample rate")
    rate = float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6, "g": 1e9}[m.group(2).lower()]
    if not 1 <= rate <= 10e9:
        raise ValueError("Sample rate out of range")
    return int(rate)


def read_lac(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE:
        raise ValueError("Capture is larger than 64 MB")
    try:
        root = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Not a LogicAnalyzer .lac file (not JSON)") from None
    s = root.get("Settings") if isinstance(root, dict) else None
    if not isinstance(s, dict):
        raise ValueError("Not a LogicAnalyzer V6 capture: no Settings")
    if s.get("LoopCount", 0) or s.get("Bursts"):
        raise ValueError("Burst captures have gaps between bursts and are not decoded")
    rate = s.get("Frequency")
    if type(rate) is not int or not 1 <= rate <= 400_000_000:
        raise ValueError("Invalid sample rate in the .lac file")
    names, chans = [], []
    for ch in s.get("CaptureChannels") or []:
        if not isinstance(ch, dict) or not isinstance(ch.get("Samples"), str):
            raise ValueError("A channel has no samples")
        try:
            data = base64.b64decode(ch["Samples"], validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Invalid base64 samples") from None
        if data.translate(None, b"\x00\x01"):
            raise ValueError("Samples are not one 0/1 byte each")
        number = ch.get("ChannelNumber")
        label = ch.get("ChannelName") or (f"CH{number + 1}" if type(number) is int else "CH?")
        names.append(str(label)[:60])
        chans.append(data)
    if not chans or len({len(c) for c in chans}) != 1:
        raise ValueError("Channels are missing or of different lengths")
    return Capture(rate, names, chans, path.name)


def read_capture(path):
    suffix = Path(path).suffix.lower()
    if suffix == ".sr":
        return read_sr(path)
    if suffix == ".lac":
        return read_lac(path)
    raise ValueError("Open a .sr (sigrok / AI-Logic-Analyzer) or .lac (LogicAnalyzer) capture")


# ---- edges ----

def edges(samples):
    """Sample positions where the level changes, and the starting level."""
    if not samples:
        return [], 0
    out = [m.start() for m in re.finditer(rb"\x00(?=\x01)|\x01(?=\x00)", samples)]
    return [p + 1 for p in out], samples[0]


class _Level:
    def __init__(self, samples):
        self.pos, self.first = edges(samples)
        self.n = len(samples)

    def at(self, i):
        """Level at sample i (0/1)."""
        k = bisect.bisect_right(self.pos, i)
        return self.first ^ (k & 1)

    def next_edge(self, i):
        k = bisect.bisect_right(self.pos, i)
        return self.pos[k] if k < len(self.pos) else None


# ---- UART ----

@dataclass(frozen=True)
class UartByte:
    time: float
    value: int
    error: str = ""


def guess_baud(samples, rate, candidates=(2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 250000, 500000, 1000000)):
    """Shortest stable pulse -> nearest standard bit rate, or None."""
    pos, _ = edges(samples)
    widths = sorted(b - a for a, b in zip(pos, pos[1:]) if b > a)
    if len(widths) < 8:
        return None
    short = widths[len(widths) // 20]            # 5th percentile resists glitches
    if short <= 0:
        return None
    baud = rate / short
    best = min(candidates, key=lambda c: abs(c - baud) / c)
    return best if abs(best - baud) / best < 0.12 else None


def decode_uart(samples, rate, baud, *, bits=8, parity="N", stop=1, invert=False, msb_first=False):
    """Return a list of UartByte. Idle is high (or low with invert=True)."""
    if not 300 <= baud <= rate / 4:
        raise ValueError(f"{baud} bit/s needs a sample rate of at least {baud * 4} Hz (capture: {rate} Hz)")
    if bits not in (5, 6, 7, 8, 9) or parity not in ("N", "E", "O") or stop not in (1, 2):
        raise ValueError("Unsupported frame format")
    line = _Level(samples.translate(_INVERT) if invert else samples)
    spb = rate / baud
    frame_bits = 1 + bits + (parity != "N") + stop
    out, i = [], 0
    while len(out) < MAX_BYTES_OUT:
        # find a falling edge (start bit)
        k = bisect.bisect_right(line.pos, i)
        start = None
        while k < len(line.pos):
            p = line.pos[k]
            if line.at(p) == 0:
                start = p
                break
            k += 1
        if start is None or start + spb * frame_bits > line.n:
            break
        mid = lambda n: int(start + spb * (n + 0.5))
        error = "" if line.at(mid(0)) == 0 else "glitch"
        if error:
            i = start + 1
            continue
        data = [line.at(mid(1 + b)) for b in range(bits)]
        value = 0
        for b, bit in enumerate(data):
            value |= bit << ((bits - 1 - b) if msb_first else b)
        n = 1 + bits
        if parity != "N":
            p = line.at(mid(n))
            ones = sum(data) + p
            if (parity == "E" and ones % 2) or (parity == "O" and not ones % 2):
                error = "parity"
            n += 1
        if line.at(mid(n)) != 1:
            error = error or "framing"
        out.append(UartByte(start / rate, value, error))
        i = mid(n)
    return out


def uart_chunks(decoded, rate_bps, gap_bytes=3.0):
    """Group bytes into chunks where the line was quiet for more than gap_bytes character times.
    Returns (chunks [(time, bytes)], damaged_count)."""
    gap = gap_bytes * 10 / rate_bps
    chunks, cur, t0, last, bad = [], bytearray(), None, None, 0
    for b in decoded:
        if b.error:
            bad += 1
            continue
        if last is not None and b.time - last > gap and cur:
            chunks.append((t0, bytes(cur)))
            cur = bytearray()
        if not cur:
            t0 = b.time
        cur.append(b.value)
        last = b.time
    if cur:
        chunks.append((t0, bytes(cur)))
    return chunks, bad


# ---- I2C / SMBus ----

@dataclass
class I2cTransfer:
    time: float
    address: int
    read: bool
    data: list                        # bytes after the address
    acks: list                        # True = ACK for the address byte then every data byte
    restart: bool = False             # began with a repeated START

    def text(self):
        acks = "".join("A" if a else "N" for a in self.acks)
        return (f"{self.time * 1000:10.3f} ms  {'Sr' if self.restart else 'S '} 0x{self.address:02X} "
                f"{'R' if self.read else 'W'}  {' '.join(f'{b:02X}' for b in self.data)}  [{acks}]")


def decode_i2c(scl, sda, rate):
    """START/STOP aware bit-level I2C decode. Returns a list of I2cTransfer."""
    if len(scl) != len(sda):
        raise ValueError("Clock and data channels differ in length")
    c, d = _Level(scl), _Level(sda)
    events = sorted([(p, "c") for p in c.pos] + [(p, "d") for p in d.pos])
    out, cur, bits = [], None, []

    def finish_byte():
        nonlocal bits
        if cur is None or len(bits) < 9:
            return
        value = 0
        for bit in bits[:8]:
            value = value << 1 | bit
        ack = bits[8] == 0
        if cur["addr"] is None:
            cur["addr"] = value
            cur["acks"].append(ack)
        else:
            cur["data"].append(value)
            cur["acks"].append(ack)
        bits = []

    def close(restart_next=False):
        nonlocal cur
        if cur is not None and cur["addr"] is not None:
            out.append(I2cTransfer(cur["t"] / rate, cur["addr"] >> 1, bool(cur["addr"] & 1), cur["data"],
                                   cur["acks"], cur["restart"]))
        cur = None

    for pos, kind in events:
        if len(out) >= MAX_BYTES_OUT:
            break
        if kind == "d" and c.at(pos) == 1:
            if d.at(pos) == 0:                 # SDA fell while SCL high: START / repeated START
                restart = cur is not None
                close()
                cur = {"t": pos, "addr": None, "data": [], "acks": [], "restart": restart}
                bits = []
            else:                              # SDA rose while SCL high: STOP
                close()
                bits = []
        elif kind == "c" and c.at(pos) == 1 and cur is not None:   # rising clock: sample SDA
            bits.append(d.at(pos))
            if len(bits) == 9:
                finish_byte()
    close()
    return out


def smbus_reads(transfers):
    """Pair "write command" + repeated-start "read" into SMBus reads: [(time, address, command, bytes)]."""
    out = []
    for a, b in zip(transfers, transfers[1:]):
        if (not a.read and len(a.data) == 1 and b.read and b.restart and a.address == b.address and b.data):
            out.append((a.time, a.address, a.data[0], bytes(b.data)))
    return out


def smbus_table(reads):
    """Readable lines for SBS reads at 0x0B using the app's register list (bms_sbs)."""
    try:
        import bms_sbs as sbs
        names = {r[0]: r for r in sbs.REGS}
    except Exception:  # noqa: BLE001 - the table is optional
        names = {}
    lines = []
    for t, addr, cmd, data in reads:
        reg = names.get(cmd) if addr == 0x0B else None
        label = reg[1] if reg else f"command 0x{cmd:02X}"
        value = ""
        if len(data) >= 2 and (reg is None or reg[2] != "block"):
            value = f" = {int.from_bytes(data[:2], 'little')} (0x{int.from_bytes(data[:2], 'little'):04X})"
        lines.append(f"{t * 1000:10.3f} ms  0x{addr:02X} {label}: {data.hex(' ').upper()}{value}")
    return lines


def summary(cap):
    seconds = cap.samples / cap.rate if cap.rate else 0
    return (f"{cap.source}: {len(cap.channels)} channels, {cap.rate:,} samples/s, "
            f"{cap.samples:,} samples ({seconds:.3f} s)")
