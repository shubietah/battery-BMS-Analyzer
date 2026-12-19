"""Dyson cordless vacuum packs. Read-only: this module never writes to a pack or its BMS chip.

Two real hardware paths (see docs/DYSON.md):

1. V11 / V15 (SAMD20 BMS) data line. The pack and the vacuum talk half-duplex at 115200 8N1 on one
   wire. A 3.3 V USB-serial adapter with only its RX pin (and GND) on that wire listens while the pack sits
   on the vacuum or its dock. listen_until() opens the port, never transmits, and returns the first pack
   data reply whose CRC checks out: state of charge, runtime estimate, trigger and charger state.
   The app never sends the vacuum's handshake, because that frame switches the pack output on.

2. V6 / V7 / V8 (PIC16LF1847 + ISL94208). There is no data line. A PICkit reads the PIC's 256-byte data
   EEPROM; load_eeprom() takes that read (Intel HEX export, the PICkit 3 app or MPLAB X table copied as
   text, or a raw .bin) and decode_eeprom() shows it. Packs running tinfever's FU-Dyson-BMS firmware keep a
   runtime counter and a fault log there, which is decoded. The stock Dyson layout is not public, so stock
   reads are shown as a hex dump.

Facts re-expressed with credit, no code copied:
- Frame delimiter 0x12, byte stuffing 0x12 -> DB DE and 0xDB -> DB DD, the pack data reply (type 0xC1,
  length 0x38) with its reflected CRC-32 (init 0xA92549BD), the vacuum data request (type 0x53) with the
  Dyson CRC-16 (reflected poly 0xE593, init 0xF69C), and the field meanings: V11_Dyson_BMS firmware by
  David Pye and Vladislav Gyurov (GPL-3), protocol.c / crc.c and the doc/ bus captures. The CRCs and TLV
  layout were checked here against more than 9,000 recorded pack replies.
- EEPROM layout of FU-Dyson-BMS (firmware name, 32 ms runtime ticks, 6-byte fault records, fault bits):
  tinfever, EEPROM-parsing-tool (GPL-3).
"""
import os
import re
import time

from read_until import Retry, until_found

LINE = "Dyson V11/V15 • data line"
PIC = "Dyson V6/V7/V8 • PIC EEPROM"

# ---------------------------------------------------------------- V11 / V15 data line
BAUD = 115200
DELIM, ESC, ESC_DELIM, ESC_ESC = 0x12, 0xDB, 0xDE, 0xDD
PACK_DATA = 0xC1          # frame type of the pack's answer to the vacuum's data request
VACUUM_DATA = 0x53        # frame type of the vacuum's data request
CRC32_INIT_PACK_DATA = 0xA92549BD
CRC16_INIT_VACUUM_DATA = 0xF69C
# Parameter keys seen in the pack data reply (3 bytes) -> (label, kind)
PARAMS = {
    bytes((0x10, 0x00, 0x81)): ("Trigger", "flag"),
    bytes((0x10, 0x01, 0x21)): ("Charger connected", "flag"),
    bytes((0x10, 0x0D, 0x25)): ("State of charge", "pct100"),
    bytes((0x10, 0x02, 0x22)): ("Runtime estimate", "seconds"),
    bytes((0x10, 0x05, 0x81)): ("Second charge field (meaning unconfirmed)", "pct100"),
    bytes((0x10, 0x06, 0x81)): ("Status byte 0x1006 (meaning unconfirmed)", "raw"),
}


def crc32_dyson(data, init=CRC32_INIT_PACK_DATA):
    """Reflected CRC-32 (poly 0x04C11DB7, no final XOR) with Dyson's per-message start value."""
    crc = init
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc


def crc16_dyson(data, init=CRC16_INIT_VACUUM_DATA):
    """Dyson CRC-16, poly 0xC9A7 processed reflected (0xE593)."""
    crc = init
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xE593 if crc & 1 else 0)
    return crc


def stuff(frame):
    """Inverse of unstuff(), for building test frames. The first and last byte stay as delimiters."""
    out = bytearray([frame[0]])
    for byte in frame[1:-1]:
        if byte == DELIM:
            out += bytes((ESC, ESC_DELIM))
        elif byte == ESC:
            out += bytes((ESC, ESC_ESC))
        else:
            out.append(byte)
    out.append(frame[-1])
    return bytes(out)


def unstuff(raw):
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i] == ESC and i + 1 < len(raw) and raw[i + 1] in (ESC_DELIM, ESC_ESC):
            out.append(DELIM if raw[i + 1] == ESC_DELIM else ESC)
            i += 2
            continue
        out.append(raw[i])
        i += 1
    return bytes(out)


class FrameSplitter:
    """Cuts the byte stream into frames that start and end with 0x12. Returns unstuffed frames."""
    MAX = 200

    def __init__(self):
        self.buf = None

    def feed(self, chunk):
        frames = []
        for byte in chunk:
            if self.buf is None:
                if byte == DELIM:
                    self.buf = bytearray([byte])
                continue
            self.buf.append(byte)
            if byte == DELIM:
                if len(self.buf) == 2:          # "12 12": the first was an end we missed
                    self.buf = bytearray([byte])
                    continue
                frames.append(unstuff(bytes(self.buf)))
                self.buf = None
            elif len(self.buf) > self.MAX:
                self.buf = None
        return frames


def frame_ok(frame):
    """Length byte matches and, for the two message types we know, the CRC matches."""
    if len(frame) < 10 or frame[0] != DELIM or frame[-1] != DELIM or frame[1] + 5 != len(frame):
        return False
    if frame[3] == PACK_DATA:
        return crc32_dyson(frame[1:-5]).to_bytes(4, "little") == frame[-5:-1]
    if frame[3] == VACUUM_DATA:
        return crc16_dyson(frame[1:-3]).to_bytes(2, "little") == frame[-3:-1]
    return False


def parse_tlv(frame):
    """Records after the 9-byte header: status(1) key(3) length(2, LE) value(length)."""
    body = frame[9:-5]
    out = []
    i = 0
    while i < len(body):
        if i + 6 > len(body):
            raise ValueError("Truncated record")
        status, key = body[i], bytes(body[i + 1:i + 4])
        size = body[i + 4] | body[i + 5] << 8
        value = bytes(body[i + 6:i + 6 + size])
        if len(value) != size:
            raise ValueError("Truncated value")
        out.append((status, key, value))
        i += 6 + size
    return out


def decode_pack_data(frame):
    """Decode a CRC-checked pack data reply. Returns a dict or None if it is not one."""
    if not frame_ok(frame) or frame[3] != PACK_DATA:
        return None
    fields, unknown = {}, []
    for status, key, value in parse_tlv(frame):
        number = int.from_bytes(value, "little") if value else None
        if key in PARAMS:
            fields[PARAMS[key][0]] = (PARAMS[key][1], number, value)
        else:
            unknown.append((key, value))
    if "State of charge" not in fields:
        return None
    soc = fields["State of charge"][1]
    if soc is None or soc > 10000:
        return None
    return {"fields": fields, "unknown": unknown, "counter": frame[8], "raw": frame}


def _show(kind, number, value):
    if number is None:
        return "—"
    if kind == "flag":
        return "yes" if number else "no"
    if kind == "pct100":
        return "%.2f %%" % (number / 100)
    if kind == "seconds":
        return "%d min %02d s" % divmod(number, 60) if number else "0 (shown only while the motor runs)"
    return "0x" + value.hex().upper()


def render_line(rec, port, stats):
    lines = ["Dyson data line on %s • %d baud, listen only" % (port, BAUD),
             "Pack data reply, CRC-32 verified • rolling counter 0x%02X" % rec["counter"]]
    order = ["State of charge", "Runtime estimate", "Charger connected", "Trigger"]
    names = order + [n for n in rec["fields"] if n not in order]
    for name in names:
        if name in rec["fields"]:
            lines.append("%-42s %s" % (name, _show(*rec["fields"][name])))
    for key, value in rec["unknown"]:
        lines.append("Unknown field %s  %s" % (key.hex().upper(), value.hex().upper()))
    lines.append("Frames heard %d • pack data replies %d • vacuum requests %d • failed checks %d" % stats)
    lines.append("Raw " + rec["raw"].hex(" ").upper())
    lines.append("The pack reports no cell voltages on this line. For cells, measure them or use the "
                 "4S–23S CSV profile. Diagnostic snapshot only.")
    return "\n".join(lines)


class ListenOnly:
    """Serial port wrapper that cannot transmit."""
    def __init__(self, port):
        self._port = port

    def read(self, size=1):
        return self._port.read(size)

    def write(self, *_):
        raise PermissionError("The Dyson reader never transmits on the data line")

    def close(self):
        self._port.close()


def listen_until(port, cancelled, on_wait=None, opener=None, poll=0.25, clock=time.monotonic):
    """Read rule for the data line: listen until the pack sends a CRC-checked data reply, then return
    the report. Raises read_until.Cancelled when cancelled() becomes true."""
    if not port:
        raise ValueError("Select the USB-serial port wired to the pack's data line")
    if opener is None:
        import serial
        opener = lambda: serial.Serial(port, BAUD, bytesize=8, parity="N", stopbits=1, timeout=poll)
    link = ListenOnly(opener())
    splitter = FrameSplitter()
    counts = {"frames": 0, "pack": 0, "vacuum": 0, "bad": 0, "bytes": 0}
    try:
        def attempt():
            deadline = clock() + 1.0
            while clock() < deadline:
                if cancelled():
                    raise Retry("Stopping")
                chunk = link.read(256)
                counts["bytes"] += len(chunk)
                for frame in splitter.feed(chunk):
                    counts["frames"] += 1
                    if not frame_ok(frame):
                        counts["bad"] += 1
                        continue
                    if frame[3] == VACUUM_DATA:
                        counts["vacuum"] += 1
                        continue
                    rec = decode_pack_data(frame)
                    if rec:
                        counts["pack"] += 1
                        stats = (counts["frames"], counts["pack"], counts["vacuum"], counts["bad"])
                        return render_line(rec, port, stats)
            if not counts["bytes"]:
                raise Retry("Line silent. Fit the pack to the vacuum, then pull the trigger or dock it")
            raise Retry("%d frames heard, no pack data reply yet (%d failed checks)" % (counts["frames"], counts["bad"]))
        report, _ = until_found(attempt, cancelled, on_wait, interval=0)
        return report
    finally:
        link.close()


# ---------------------------------------------------------------- V6 / V7 / V8 PIC EEPROM
EEPROM_SIZE = 256
# PIC16(L)F1xxx: data EEPROM sits at word address 0xF000, byte address 0x1E000 in an Intel HEX file,
# one EEPROM byte per program word (high byte 0x00).
HEX_EEPROM_BASE = 0x1E000
TICK_S = 0.032
FU_BITS = {15: "ISL_INT_OVERTEMP_FLAG", 14: "ISL_EXT_OVERTEMP_FLAG", 13: "ISL_INT_OVERTEMP_PICREAD",
           12: "THERMISTOR_OVERTEMP_PICREAD", 11: "UNDERTEMP_FLAG", 10: "CHARGE_OC_FLAG",
           9: "DISCHARGE_OC_FLAG", 8: "DISCHARGE_SC_FLAG", 7: "DISCHARGE_OC_SHUNT_PICREAD",
           6: "CHARGE_ISL_INT_OVERTEMP_PICREAD", 5: "CHARGE_THERMISTOR_OVERTEMP_PICREAD",
           4: "TEMP_HYSTERESIS", 3: "ISL_BROWN_OUT", 2: "CRITICAL_I2C_ERROR"}
FU_MODE = {0: "none", 1: "trigger", 2: "charger"}


def intel_hex(text):
    """Parse Intel HEX (types 00, 01, 02, 04) with checksums. Returns {address: byte}."""
    memory, base = {}, 0
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(":") or not re.fullmatch(r":[0-9A-Fa-f]{10,}", line) or len(line) % 2 == 0:
            raise ValueError("Not an Intel HEX record on line %d" % number)
        rec = bytes.fromhex(line[1:])
        if len(rec) != rec[0] + 5 or sum(rec) & 0xFF:
            raise ValueError("Bad Intel HEX length or checksum on line %d" % number)
        addr, kind, data = rec[1] << 8 | rec[2], rec[3], rec[4:-1]
        if kind == 0:
            for i, byte in enumerate(data):
                memory[base + addr + i] = byte
        elif kind == 1:
            break
        elif kind == 2:
            base = int.from_bytes(data, "big") << 4
        elif kind == 4:
            base = int.from_bytes(data, "big") << 16
    return memory


def eeprom_from_hex(text):
    memory = intel_hex(text)
    if not any(HEX_EEPROM_BASE <= a < HEX_EEPROM_BASE + 2 * EEPROM_SIZE for a in memory):
        raise ValueError("This HEX file has no EEPROM data (address 0x1E000). Read the device with EEPROM "
                         "selected, then export again.")
    return bytes(memory.get(HEX_EEPROM_BASE + 2 * i, 0xFF) for i in range(EEPROM_SIZE))


def eeprom_from_text(text):
    """Hex bytes copied from the PICkit 3 app or exported from MPLAB X: optional address column,
    tabs or spaces, or 32 hex digits per line, with or without a zero byte after each value."""
    data = []
    for line in text.splitlines():
        tokens = re.findall(r"[0-9A-Fa-f]+", line.split(";")[0])
        if not tokens:
            continue
        if len(tokens) == 1 and len(tokens[0]) % 2 == 0 and len(tokens[0]) >= 8:
            tokens = re.findall("..", tokens[0])
        if len(tokens) == 17 and int(tokens[0], 16) == len(data):
            tokens = tokens[1:]                   # address column
        if any(len(t) > 2 for t in tokens):
            raise ValueError("Unexpected value %r. Copy the EEPROM bytes as hex only." % next(t for t in tokens if len(t) > 2))
        data.extend(int(t, 16) for t in tokens)
    return normalise(bytes(data))


def normalise(data):
    if len(data) >= 2 * EEPROM_SIZE and not any(data[1:2 * EEPROM_SIZE:2]):
        data = data[0:2 * EEPROM_SIZE:2]          # one zero byte after each value
    if len(data) < 32:
        raise ValueError("Too little EEPROM data (%d bytes). The PIC16LF1847 has 256." % len(data))
    if len(data) > EEPROM_SIZE:
        raise ValueError("More than 256 EEPROM bytes. Export only the EEPROM area.")
    return data


def load_eeprom(path):
    if os.path.getsize(path) > 2 * 1024 * 1024:
        raise ValueError("File too large for a PIC EEPROM read")
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("ascii", "ignore") if all(b in b"\t\r\n :;,0123456789ABCDEFabcdefx" or 32 <= b < 127 for b in raw[:4096]) else None
    if text is not None and text.lstrip().startswith(":"):
        return eeprom_from_hex(text)
    if text is not None and path.lower().endswith((".txt", ".csv", ".tsv")):
        return eeprom_from_text(text)
    return normalise(raw)


def dump(data):
    return "\n".join("%02X  %s" % (i, " ".join("%02X" % b for b in data[i:i + 16])) for i in range(0, len(data), 16))


def decode_eeprom(data):
    data = bytes(data)
    name = data[:24].split(b"\0")[0].decode("ascii", "replace").strip()
    lines = ["PIC16LF1847 data EEPROM • %d bytes" % len(data)]
    if not any(data):
        lines.append("All bytes are 0x00. The EEPROM is probably read-protected (CPD), or the read failed. "
                     "Check the PICkit wiring and that the board was awake.")
    elif all(b == 0xFF for b in data):
        lines.append("All bytes are 0xFF: the EEPROM is blank.")
    elif "dyson" in name.lower() and "bms" in name.lower():
        runtime = int.from_bytes(data[28:32], "big") * TICK_S if len(data) >= 32 else 0
        lines += ["Firmware  " + name + "  (tinfever FU-Dyson-BMS layout)",
                  "Total runtime since flashing  %.1f s (%.2f h)" % (runtime, runtime / 3600)]
        faults = []
        for index, pos in enumerate(range(32, len(data) - 5, 6)):
            code = int.from_bytes(data[pos:pos + 2], "big")
            ticks = int.from_bytes(data[pos + 2:pos + 6], "big")
            if ticks == 0xFFFFFFFF:
                continue
            names = [FU_BITS[b] for b in sorted(FU_BITS, reverse=True) if code & (1 << b)] or ["no fault bits"]
            faults.append("#%-2d %9.1f s  %-8s %s" % (index, ticks * TICK_S, FU_MODE.get(code & 3, "?"), ", ".join(names)))
        lines.append("Logged faults  %d" % len(faults))
        lines += faults or ["No faults logged."]
    else:
        lines.append("Stock Dyson firmware or an unknown layout. Dyson's EEPROM layout is not public, so the "
                     "bytes are shown as read. Keep this read as a backup before any service.")
    lines += ["", dump(data), "", "Read-only decode. Nothing was written to the pack."]
    return "\n".join(lines)


LED_GUIDE = """Dyson V6 / V7 / V8 LED codes

Stock Dyson firmware
• 32 red blinks: the pack has locked itself out, usually after the cells drifted about 300 mV apart.
  No command clears it. Check every cell with a meter first; a weak or dead cell group is the usual cause.
• No light at all: deeply discharged cells or a sleeping BMS. Measure the cells before charging.

tinfever FU-Dyson-BMS firmware (replacement firmware)
• Red-green-blue at trigger pull: the replacement firmware is running.
• Green flashes after release: rough charge, 1 (≈3.0–3.2 V lowest cell) to 6 (≈4.0–4.2 V).
• Yellow flashes on charger connect or disconnect: cell imbalance, one flash per 50 mV.
• White flashes (trigger held while connecting the charger): firmware version.
• Red flashes, error code:
   4 ISL internal over-temperature flag      5 ISL external (thermistor) over-temperature flag
   6 ISL internal temperature over limit      7 thermistor over limit
   8 charge over-current                       9 discharge over-current
  10 discharge short circuit                  11 discharge over-current (shunt, PIC read)
  12 ISL over-temperature while charging      13 thermistor over-temperature while charging
  14 under-temperature                        15 I²C error between PIC and ISL94208
  16 ISL94208 brown-out (often a hard short)  20 unidentified error
  Remove the charger, release the trigger and wait 60 s for the code to clear.

For the exact fault log with timestamps, read the PIC EEPROM with a PICkit and open the read here.
Source: tinfever FU-Dyson-BMS README (GPL-3), re-expressed."""


SERVICE_NOTES = """Dyson packs (Controller menu → Dyson)

V11 / V15 data line (listen only)
• Adapter: any 3.3 V USB-serial adapter (CP2102, CH340, FT232 set to 3.3 V).
• Wiring: adapter RX through a 1 kΩ resistor to the pack's data pin, adapter GND to pack negative.
  Leave adapter TX unconnected. Never connect the adapter's 5 V or 3.3 V supply pin.
• The pack only talks when the vacuum talks to it, so fit the pack to the vacuum (or tap the wire between
  them) and pull the trigger or put the vacuum on its dock. The app listens, checks the CRC of the pack's
  data reply, beeps once and shows state of charge, runtime estimate, charger and trigger state.
• The app never sends the vacuum's handshake: that frame switches the pack output on.

V6 / V7 / V8 (PIC16LF1847 + ISL94208)
• No data line. Read the PIC with a PICkit 3 or 4 on the ICSP pads, EEPROM selected.
• Power the board from its own cells. Do not let the PICkit power the target: it can damage the ISL94208.
• Wake the board first (press the trigger button; a V7 may need a magnet on the reed switch).
• Save the read as HEX, or copy the EEPROM bytes as text, and open it in BMS profiles.
• Cell voltages are not available digitally on these packs. Measure the 6 cell groups and use the
  4S–23S CSV profile.

Firmware replacement (tinfever FU-Dyson-BMS, V10/V11 open firmware) is one-way and is not part of this app.
High current: these packs can deliver well over 100 A into a short. Work on an isolated fixture."""
