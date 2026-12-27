"""Captures, replay, simulation and live links for pack protocols.

Two live modes exist. "Listen" only receives. "Read" sends nothing but the constant read requests
of the selected codec: ReadLink refuses every other packet, so no caller can turn it into a write.
"""
import csv
import io
import re
import socket
import struct
import sys
import time
from dataclasses import dataclass
from typing import Optional

import pack_decoders
from pack_frames import FROM_PACK, TO_PACK, UNKNOWN, Frame, Splitter, Telemetry

MAX_CAPTURE = 4 * 1024 * 1024
MAX_CHUNKS = 200000
QUIET = 0.4                                 # s without data that ends a frame
HEADER = "# SBMS capture 1"


@dataclass(frozen=True)
class Chunk:
    data: bytes
    direction: str = UNKNOWN
    can_id: Optional[int] = None
    time: Optional[float] = None


# ---- capture files ----

def _hex(value):
    clean = re.sub(r"0[xX]|[\s,:;.-]", "", value)
    if len(clean) % 2 or re.search(r"[^0-9a-fA-F]", clean):
        raise ValueError("not hexadecimal bytes")
    return bytes.fromhex(clean)


def _can(ident, payload):
    ident = int(ident, 16)
    data = _hex(payload)
    if ident > 0x1FFFFFFF or len(data) > 8:
        raise ValueError("not a classic CAN frame")
    return ident, data


CAN_LINE = re.compile(r"^(?:\((?P<time>\d+(?:\.\d+)?)\)\s+\S+\s+)?(?P<id>[0-9A-Fa-f]{3,8})#(?P<data>[0-9A-Fa-f]*)$")


def _csv(rows):
    """Logic analyser and CAN logger exports: a data column, optionally an ID and a time column."""
    head = [c.strip().lower() for c in rows[0]]

    def column(*names):
        return next((i for i, c in enumerate(head) if c in names), None)

    data = column("data_hex", "data", "value", "hex")
    if data is None:
        raise ValueError("CSV needs a column named data, data_hex, hex or value")
    ident, remote = column("id_hex", "id", "can_id"), column("rtr")
    when, scale = column("t_ms"), 1000
    if when is None:
        when, scale = column("time [s]", "time", "start_time"), 1
    chunks = []
    for number, row in enumerate(rows[1:], 2):
        if not row or remote is not None and row[remote].strip() == "1":
            continue
        try:
            stamp = float(row[when]) / scale if when is not None and row[when].strip() else None
            if ident is None:
                chunks.append(Chunk(_hex(row[data]), time=stamp))
            else:
                key, body = _can(row[ident], row[data])
                chunks.append(Chunk(body, FROM_PACK, key, stamp))
        except (ValueError, IndexError):
            raise ValueError(f"CSV line {number} is not readable") from None
    return chunks


def parse_capture(source):
    """Return (metadata, chunks) from our own files, plain hex text, candump logs or CSV exports."""
    if len(source) > MAX_CAPTURE:
        raise ValueError("Capture is larger than 4 MB")
    lines = source.lstrip("\ufeff").splitlines()
    meta = {}
    for line in lines:
        found = re.match(r"^#\s*(codec|origin|source|licence|note|profile):\s*(.*)$", line)
        if found:
            meta[found.group(1)] = found.group(2).strip()
    body = [(n, line.strip()) for n, line in enumerate(lines, 1) if line.strip() and not line.lstrip().startswith("#")]
    if not body:
        raise ValueError("The capture holds no data")
    if len(body) > MAX_CHUNKS:
        raise ValueError("Capture has too many lines")
    if "," in body[0][1] and re.search(r"(?i)\b(data|data_hex|hex|value)\b", body[0][1]):
        return meta, _csv(list(csv.reader(io.StringIO("\n".join(line for _, line in body)))))
    chunks = []
    for number, line in body:
        found = re.match(r"^(?:@(\d+(?:\.\d+)?)\s+)?([<>])?\s*(.+)$", line)
        stamp, direction, payload = found.groups() if found else (None, None, line)
        direction = direction or UNKNOWN
        stamp = float(stamp) if stamp else None
        try:
            can = CAN_LINE.match(payload)
            if can:
                key, data = _can(can.group("id"), can.group("data"))
                stamp = float(can.group("time")) if can.group("time") else stamp
                chunks.append(Chunk(data, direction, key, stamp))
            else:
                chunks.append(Chunk(_hex(payload), direction, None, stamp))
        except ValueError:
            raise ValueError(f"Line {number} is not a hex or CAN record") from None
    return meta, chunks


def format_chunk(chunk):
    stamp = "" if chunk.time is None else f"@{chunk.time:.3f} "
    arrow = "" if chunk.direction == UNKNOWN else chunk.direction + " "
    data = chunk.data.hex().upper()
    if chunk.can_id is not None:
        return f"{stamp}{arrow}{chunk.can_id:03X}#{data}"
    return stamp + arrow + " ".join(data[i:i + 2] for i in range(0, len(data), 2))


def format_capture(chunks, **meta):
    head = [HEADER] + [f"# {key}: {' '.join(str(value).split())}" for key, value in meta.items() if value]
    return "\n".join(head + [format_chunk(c) for c in chunks]) + "\n"


# ---- decoding session ----

class Session:
    """Feeds chunks to one codec and keeps the latest value of every reported field."""

    def __init__(self, codec):
        if codec not in pack_decoders.CODECS:
            raise ValueError("Unknown pack protocol")
        self.codec = pack_decoders.CODECS[codec]()
        self.splitter = Splitter(self.codec)
        self.context = {}
        self.telemetry = Telemetry()
        self.good = self.damaged = self.unknown = 0

    @property
    def skipped(self):
        return self.splitter.skipped

    def feed(self, chunk):
        """Return [(Frame, Decoded or None, error text)]."""
        if chunk.can_id is not None:
            return self._decode([Frame(chunk.data, chunk.direction, can_id=chunk.can_id)])
        if not self.codec.starts:
            raise ValueError("This profile needs a CAN capture")
        return self._decode(self.splitter.feed(chunk.data, chunk.direction))

    def quiet(self):
        return self._decode(self.splitter.flush())

    def _decode(self, frames):
        results = []
        for frame in frames:
            if frame.can_id is not None and self.codec.starts:
                raise ValueError("This profile needs a serial capture, not CAN")
            error, decoded = frame.error, None
            if not error:
                try:
                    decoded = self.codec.decode(frame, self.context)
                    merged = self.telemetry.merged(decoded.telemetry)
                except (ValueError, IndexError, struct.error) as exc:
                    error, decoded = str(exc) or "Damaged contents", None
                else:
                    self.telemetry = merged
            if error:
                self.damaged += 1
            else:
                self.good += 1
                self.unknown += not decoded.known
            results.append((frame, decoded, error))
        return results


def replay(codec, chunks):
    """Decode a whole capture. Returns (session, results)."""
    session = Session(codec)
    results = []
    for chunk in chunks:
        results += session.feed(chunk)
    return session, results + session.quiet()


# ---- live links ----

REVERSED = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


class SerialLink:
    """USB serial adapter or a raw TCP serial bridge."""

    def __init__(self, target, rate, parity="N", msb_first=False, tcp=False):
        self.msb_first = msb_first
        if tcp:
            host, _, port = target.rpartition(":")
            if not host or not port.isdigit():
                raise ValueError("Enter the bridge as address:port")
            self.port = socket.create_connection((host, int(port)), timeout=4)
            self.port.settimeout(0.1)
        else:
            import serial
            self.port = serial.Serial(None, rate, parity=parity, timeout=0.1, write_timeout=2)
            self.port.dtr = self.port.rts = False
            self.port.port = target
            self.port.open()
        self.tcp = tcp

    def receive(self):
        if self.tcp:
            try:
                data = self.port.recv(4096)
            except socket.timeout:
                return b""
            if not data:
                raise OSError("The serial bridge closed the connection")
        else:
            data = self.port.read(max(1, min(self.port.in_waiting, 4096)))
        return data.translate(REVERSED) if self.msb_first else data

    def send(self, data):
        if self.msb_first:
            data = data.translate(REVERSED)
        if self.tcp:
            self.port.sendall(data)
        else:
            self.port.write(data)

    def close(self):
        self.port.close()


class CanLink:
    """Linux SocketCAN receive. The interface must already be set to listen-only."""

    def __init__(self, interface):
        if not sys.platform.startswith("linux") or not hasattr(socket, "AF_CAN"):
            raise ValueError("Live CAN needs Linux SocketCAN. Open a CAN log file on this computer.")
        self.port = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self.port.settimeout(0.1)
        self.port.bind((interface,))

    def receive(self):
        """(identifier, data) of a data frame, or None."""
        try:
            raw = self.port.recv(16)
        except socket.timeout:
            return None
        ident, size = struct.unpack("=IB", raw[:5])
        if ident & 0x60000000:              # remote request or bus error
            return None
        return ident & 0x1FFFFFFF, raw[8:8 + min(size, 8)]

    def close(self):
        self.port.close()


class SimulatedLink:
    """Answers the codec's read requests from a stored capture. Used by the demo and the tests."""

    def __init__(self, chunks, echo=False):
        self.answers = {}
        self.stream = []
        self.echo = echo
        self.queue = b""
        request = None
        for chunk in chunks:
            if chunk.direction == TO_PACK:
                request = chunk.data
            elif chunk.direction == FROM_PACK and request is not None:
                self.answers.setdefault(request, b"")
                self.answers[request] += chunk.data
            else:
                self.stream.append(chunk.data)

    def receive(self):
        if self.queue:
            data, self.queue = self.queue[:7], self.queue[7:]
            return data
        return self.stream.pop(0) if self.stream else b""

    def send(self, data):
        self.queue += (data if self.echo else b"") + self.answers.get(bytes(data), b"")

    def close(self):
        pass


class ReadLink:
    """The only object that may transmit. Accepts this codec's constant read requests, nothing else."""

    def __init__(self, link, codec, address=0):
        self.link = link
        self.requests = pack_decoders.requests(codec, address)
        self.allowed = frozenset(self.requests)

    def send(self, packet):
        if bytes(packet) not in self.allowed:
            raise PermissionError("Blocked: not a documented read request of this profile")
        self.link.send(bytes(packet))


def listen(link, stop, deliver, clock=time.monotonic):
    """Receive only. deliver(chunk) for data, deliver(None) when the line goes quiet."""
    start = last = clock()
    pending = False
    while not stop.is_set():
        got = link.receive()
        now = clock()
        if got:
            if isinstance(got, tuple):
                deliver(Chunk(got[1], FROM_PACK, got[0], now - start))
            else:
                deliver(Chunk(got, UNKNOWN, None, now - start))
                pending = True
            last = now
        elif pending and now - last > QUIET:
            deliver(None)
            pending = False


def poll(link, codec, stop, deliver, address=0, timeout=1.5, interval=1.0, rounds=None, clock=time.monotonic):
    """Send each fixed read request, collect the reply, repeat until stopped. Returns replies seen."""
    sender = ReadLink(link, codec, address)
    if not sender.requests:
        raise ValueError("This profile can only listen")
    start = clock()
    replies = 0
    while not stop.is_set() and rounds != 0:
        for packet in sender.requests:
            if stop.is_set():
                break
            sender.send(packet)
            deliver(Chunk(packet, TO_PACK, None, clock() - start))
            reply = b""
            sent = last = clock()
            while not stop.is_set():
                got = link.receive()
                now = clock()
                if got:
                    reply += got
                    last = now
                    if len(reply) > 65536:
                        raise ValueError("The line is flooded with data. Check speed and wiring.")
                elif now - last > QUIET and len(reply) > len(packet) or now - sent > timeout:
                    break
            # On a one-wire bus the adapter also hears its own request.
            if reply.startswith(packet):
                reply = reply[len(packet):]
            if reply:
                replies += 1
                deliver(Chunk(reply, FROM_PACK, None, clock() - start))
            deliver(None)
        if rounds is not None:
            rounds -= 1
        elif not stop.is_set():
            stop.wait(interval)
    return replies


def report(session, title, note):
    """Plain-text summary for saving."""
    rows = [title, note, ""] + [f"{name}: {value}" for name, value in describe(session.telemetry)]
    return "\n".join(rows + ["", counters(session)]) + "\n"


def counters(session):
    return (f"{session.good} good frames, {session.damaged} damaged, {session.unknown} not documented, "
            f"{session.skipped} stray bytes")


def describe(t):
    """(label, text) rows for the values the pack really reported."""
    rows = []

    def add(label, value, form="{}"):
        if value is not None:
            rows.append((label, form.format(value)))

    add("Voltage", t.voltage, "{:.2f} V")
    if t.current is not None:
        side = "discharge" if t.current > 0 else "charge" if t.current < 0 else "idle"
        rows.append(("Current", f"{abs(t.current):.2f} A ({side})"))
    add("Power", t.power, "{:g} W")
    add("State of charge", t.soc, "{:g} %")
    add("State of health", t.soh, "{:g} %")
    add("State", t.state)
    if t.faults is not None:
        rows.append(("Reported faults", ", ".join(t.faults) or "none reported"))
    for label, value in (("Remaining", t.remaining_ah), ("Full charge", t.full_ah), ("Design", t.design_ah)):
        add(label + " capacity", value, "{:.2f} Ah")
    add("Cycles", t.cycles)
    for label, value in (("Charge MOSFET", t.charge_fet), ("Discharge MOSFET", t.discharge_fet)):
        add(label, None if value is None else "on" if value else "off")
    for label, value in t.temperatures or ():
        rows.append((f"Temperature, {label}", f"{value:.1f} °C"))
    if t.cells:
        live = [v for v in t.cells if v]
        if live:
            rows.append(("Cell difference", f"{max(live) - min(live)} mV"))
        rows += [(f"Cell {i}", f"{v} mV") for i, v in enumerate(t.cells, 1)]
    add("Model", t.model)
    add("Serial number", t.serial)
    add("Firmware", t.firmware)
    return rows + [(k, v) for k, v in t.extra]
