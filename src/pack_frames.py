"""Bounded frame splitting, checksums and normalised telemetry for battery pack protocols.

This module never opens a port and never builds a request. Every value that a protocol does not
carry stays None. Current is positive while the pack discharges, as in pack_status.py.
"""
from dataclasses import dataclass, field, fields
from typing import Optional

MAX_FRAME = 2048

FROM_PACK = "<"
TO_PACK = ">"
UNKNOWN = "?"


@dataclass(frozen=True)
class Telemetry:
    voltage: Optional[float] = None         # V
    current: Optional[float] = None         # A, + discharge
    power: Optional[float] = None           # W
    soc: Optional[float] = None             # %
    soh: Optional[float] = None             # %
    cells: Optional[tuple] = None           # mV per series group
    temperatures: Optional[tuple] = None    # (label, degrees C)
    cycles: Optional[int] = None
    remaining_ah: Optional[float] = None
    full_ah: Optional[float] = None
    design_ah: Optional[float] = None
    charge_fet: Optional[bool] = None
    discharge_fet: Optional[bool] = None
    faults: Optional[tuple] = None          # texts; () means "the pack reported none"
    state: Optional[str] = None
    model: Optional[str] = None
    serial: Optional[str] = None
    firmware: Optional[str] = None
    extra: tuple = ()                       # (label, text), including raw values with unconfirmed units

    def __post_init__(self):
        limits = (("voltage", 0, 1000), ("current", -4000, 4000), ("power", -400000, 400000),
                  ("soc", 0, 100), ("soh", 0, 150))
        for name, low, high in limits:
            value = getattr(self, name)
            if value is not None and not low <= value <= high:
                raise ValueError(f"{name} {value:g} is outside {low} to {high}")
        if any(not 0 <= mv <= 6000 for mv in self.cells or ()):
            raise ValueError("Cell voltage above 6 V")
        if any(not -100 <= t <= 200 for _, t in self.temperatures or ()):
            raise ValueError("Temperature outside -100 to 200 °C")

    def merged(self, newer):
        """Newer reported values win. A value the newer frame does not carry is kept."""
        values = {f.name: getattr(newer, f.name) if getattr(newer, f.name) is not None
                  else getattr(self, f.name) for f in fields(self) if f.name != "extra"}
        extra = dict(self.extra)
        extra.update(newer.extra)
        return Telemetry(extra=tuple(extra.items()), **values)


@dataclass(frozen=True)
class Decoded:
    name: str                               # what the frame is
    telemetry: Telemetry = field(default_factory=Telemetry)
    known: bool = True                      # False: valid frame, meaning not documented


@dataclass(frozen=True)
class Frame:
    raw: bytes
    direction: str = UNKNOWN
    error: str = ""                         # empty when framing and checksum are good
    can_id: Optional[int] = None


class Codec:
    """One wire format. Subclasses describe framing; they never send anything."""
    starts = ()                             # accepted first bytes of a frame

    def length(self, data):
        """Frame size, 0 when `data` cannot start a frame, None when more bytes are needed."""
        raise NotImplementedError

    def check(self, raw):
        """Empty text when the frame is intact, otherwise the reason."""
        raise NotImplementedError

    def decode(self, frame, context):
        """Decoded for an intact frame. `context` is a per-session dict (last request, scale)."""
        raise NotImplementedError


class Splitter:
    """Cuts a byte stream into frames and finds the next frame again after damaged data.

    Memory is bounded: a frame longer than MAX_FRAME is refused, so at most one incomplete frame
    is buffered per direction.
    """

    def __init__(self, codec):
        self.codec = codec
        self.pending = {}
        self.skipped = 0

    def feed(self, data, direction=UNKNOWN):
        buf = self.pending.pop(direction, b"") + bytes(data)
        frames, rest = self._cut(buf, direction)
        if rest:
            self.pending[direction] = rest
        return frames

    def _cut(self, buf, direction):
        frames = []
        pos = 0
        while pos < len(buf):
            if buf[pos] not in self.codec.starts:
                pos += 1
                self.skipped += 1
                continue
            size = self.codec.length(buf[pos:pos + MAX_FRAME])
            if size is None:
                return frames, buf[pos:]
            if not 0 < size <= MAX_FRAME:
                pos += 1
                self.skipped += 1
                continue
            if pos + size > len(buf):
                return frames, buf[pos:]
            raw = buf[pos:pos + size]
            error = self.codec.check(raw)
            frames.append(Frame(raw, direction, error))
            # A damaged frame may hide the start of a good one, so advance by one byte only.
            pos += 1 if error else size
        return frames, b""

    def flush(self):
        """The line went quiet: report incomplete data and recover whole frames behind it."""
        frames = []
        for direction in list(self.pending):
            buf = self.pending.pop(direction)
            frames.append(Frame(buf, direction, "Truncated frame"))
            while buf:
                found, buf = self._cut(buf[1:], direction)
                frames += found
        return frames


def sum16(data):
    return sum(data) & 0xffff


def flags(value, names):
    """Texts of the set bits. `names` maps bit to text; undocumented bits are listed by number."""
    if not isinstance(names, dict):
        names = dict(enumerate(names))
    return tuple(names.get(bit) or f"Undocumented bit {bit}"
                 for bit in range(value.bit_length()) if value >> bit & 1)


def text(raw):
    """Printable ASCII from a fixed-size field, or None when the field is empty."""
    value = bytes(raw).split(b"\0")[0].decode("ascii", "replace").strip()
    return "".join(c for c in value if c.isprintable()) or None
