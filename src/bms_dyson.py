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

LINE = "Dyson V11 / V15 • data line"
PIC = "Dyson V6 / V7 / V8 • PICkit"   # same name as controller_catalog.DYSON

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
        tag = stock_tag(data)
        if tag:
            lines.append("Dyson stock data • firmware tag " + tag)
        lines.append("Stock Dyson firmware or an unknown layout. Dyson's EEPROM layout is not public, so the "
                     "bytes are shown as read. Keep this read as a backup before any service.")
    lines += ["", dump(data), "", "Read-only decode. Nothing was written to the pack."]
    return "\n".join(lines)


# FU-Dyson-BMS EEPROM areas (tinfever firmware config: next-free pointer 0x19, runtime 0x1C-0x1F, log from 0x20)
FU_NEXT_FREE = 0x19
FU_RUNTIME = range(0x1C, 0x20)
FU_LOG_START = 0x20


def is_fu(data):
    name = bytes(data[:24]).split(b"\0")[0].decode("ascii", "replace").lower()
    return "dyson" in name and "bms" in name


def fault_count(data):
    return sum(1 for pos in range(FU_LOG_START, len(data) - 5, 6)
               if int.from_bytes(data[pos + 2:pos + 6], "big") != 0xFFFFFFFF)


def clear_fault_log(data):
    """FU-Dyson-BMS only: same EEPROM with the fault log erased (0xFF) and the next-free pointer back at 0x20.
    Firmware name and runtime counter are kept. Stock Dyson layout is not public, so it is refused."""
    data = bytes(data)
    if len(data) != EEPROM_SIZE:
        raise ValueError("Need the full 256-byte EEPROM read, not %d bytes" % len(data))
    if not is_fu(data):
        raise ValueError("This is not FU-Dyson-BMS firmware, so there is no fault log to clear here. For a stock pack "
                         "with the 31/32 red-blink lockout use Service (writes) → Cell replacement → Dyson, or Restore "
                         "backup with a pre-lockout read or the known-good image for the same PCB.")
    out = bytearray(data)
    out[FU_NEXT_FREE] = FU_LOG_START
    out[FU_LOG_START:] = b"\xff" * (EEPROM_SIZE - FU_LOG_START)
    return bytes(out)


def eeprom_hex(data):
    """Intel HEX holding only the 256-byte data EEPROM (byte address 0x1E000, one byte per word), for a PICkit
    EEPROM-only write. Holds the whole EEPROM so the programmer does not blank the bytes it does not see."""
    if len(data) != EEPROM_SIZE:
        raise ValueError("Need exactly 256 EEPROM bytes")
    lines = [":020000040001F9"]
    words = b"".join(bytes((b, 0)) for b in data)
    for off in range(0, len(words), 16):
        addr = (HEX_EEPROM_BASE & 0xFFFF) + off
        rec = bytes([16, addr >> 8, addr & 0xFF, 0]) + words[off:off + 16]
        lines.append(":" + (rec + bytes([(-sum(rec)) & 0xFF])).hex().upper())
    return "\n".join(lines + [":00000001FF"]) + "\n"


def changes(before, after):
    return [i for i in range(min(len(before), len(after))) if before[i] != after[i]]


def verify_readback(expected, got, backup=None):
    """Compare a read taken after the PICkit write with the file that was written. The runtime counter may move
    if the pack woke up in between. Returns (ok, text)."""
    if len(got) != len(expected):
        return False, "The read has %d bytes, the written file %d. Read the full EEPROM." % (len(got), len(expected))
    diff = changes(expected, got)
    moved = [i for i in diff if is_fu(expected) and i in FU_RUNTIME]
    wrong = [i for i in diff if i not in moved]
    lines = []
    if wrong:
        lines.append("NOT VERIFIED. %d byte(s) differ from the written file: %s" %
                     (len(wrong), ", ".join("0x%02X (wrote %02X, read %02X)" % (i, expected[i], got[i]) for i in wrong[:12])))
        lines.append("Check that the EEPROM write finished, then read again. Your backup is unchanged.")
    else:
        lines.append("VERIFIED. The pack's EEPROM matches the written file.")
        if moved:
            lines.append("Only the runtime counter moved, because the pack was awake.")
        if is_fu(got):
            lines.append("Fault log entries now: %d." % fault_count(got))
        if backup is not None:
            lines.append("Bytes changed from the backup: %d." % len(changes(backup, got)))
    return not wrong, "\n".join(lines)


WRITE_STEPS = """Write it to the pack (EEPROM only)
 1. Wire the PICkit as in How to connect, VDD left open, board awake (trigger button; magnet on a V7).
 2. PICkit 3 Programmer App v3.10: Device PIC16LF1847, target not powered by the PICkit.
 3. File → Import Hex → this file. Untick Program Memory, keep EEPROM Data ticked, press Write.
    Never erase or write program memory on a stock pack: Dyson's firmware is read-protected and would be lost.
 4. Read the device again, save the read, and press Verify read-back."""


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

Clear fault log / Restore backup (V6/V7/V8): the app saves a backup, shows what changes, makes an EEPROM-only
HEX file for the PICkit and checks the read-back. Firmware replacement is one-way; the Firmware button lists the
matching files and steps, and the app does not flash.
High current: these packs can deliver well over 100 A into a short. Work on an isolated fixture."""


WIRING_LINE = """How to connect • Dyson V11 / V15 (read) and V10 / V11 / V15 (firmware)

READ: 3.3 V USB-serial adapter (CP2102, CH340 or FT232 set to 3.3 V)
  Adapter pin     Goes to                           Note
  RX              pack data line, via 1 kΩ          the one wire the pack and vacuum talk on
  GND             pack negative (B−)                common ground is required
  TX              not connected                     the app only listens
  5V / 3V3        not connected                     never power anything from the adapter
• Finding the data line: it idles near 3.3 V and shows short bursts at 115200 baud when the trigger is
  pulled or the vacuum is docked. Check with a scope or logic probe before connecting RX. The V11 notes in the
  V10_Dyson_BMS wiki call it the red wire of their pack-to-vacuum harness; confirm on your pack.
• Pack state: fitted to the vacuum (or tapped between pack and vacuum on a fixture). Then pull the trigger or
  put the vacuum on its dock. On the bench, without the vacuum, the pack stays silent.

FIRMWARE (V10 / V11 / V15, SAMD20): SWD probe
  Probe           BMS board (SAMD20 signal)
  SWDIO           SWDIO (PA31)
  SWCLK           SWCLK (PA30)
  RESET           RESET (nRST)
  GND             GND
  VTref           board 3.3 V (sense only; do not power the board from the probe)
• Probes: J-Link, Atmel-ICE, or a Raspberry Pi Pico running debugprobe, driven by OpenOCD.
• Find the pads by tracing them to the SAMD20 pins; the programming header also carries the debug UART
  (PA10 TX, PA11 RX). Pack must be awake: press the trigger first.
• Safety: these packs deliver over 100 A into a short. Open pack on an insulated mat, nothing on the output."""

WIRING_PIC = """How to connect • Dyson V6 / V7 / V8 (PIC16LF1847): PICkit 3 or 4

  PICkit pin      BMS pad          Note
  1  VPP/MCLR     VPP              the pad row at the board edge (V7 PCB 279857: VPP, ICSPCLK, ICSPDAT, VDD)
  2  VDD          leave OPEN       tinfever: the ISL94208 tends to fail when the PICkit powers the board
  3  GND          GND              near the pack connector
  4  ICSPDAT      ICSPDAT (PGD)
  5  ICSPCLK      ICSPCLK (PGC)
  6  —            not connected
Pin 1 is the PICkit pin under the white triangle.

Before reading or writing
• All cells above 3.0 V. Charge flat groups slowly (50–100 mA) from a current-limited supply first.
• Remove the conformal coating from the pads. Keep the wires under light tension or use pogo pins.
• Wake the board: press the trigger button; a V7 (SV11) also needs a magnet on the reed switch. The LED lights.
• In the PICkit software set the tool NOT to power the target. Device: PIC16LF1847.

Reading: PICkit 3 Programmer App v3.10 or MPLAB IPE → Read → export HEX (or copy the EEPROM window as hex).
Writing EEPROM only (Clear fault log / Restore backup): use the PICkit 3 Programmer App v3.10, Import HEX,
untick Program Memory, keep EEPROM Data ticked, then Write. EEVblog users report that only this app version
writes the EEPROM without erasing program memory; on a stock pack an erase wipes Dyson's firmware for good.
• Safety: over 100 A into a short. Insulated mat, nothing on the output, never leave a charging pack alone."""

FIRMWARE_GUIDE = """Dyson firmware and EEPROM files (flashing is one-way: Dyson's firmware cannot be read or restored)

Bundled with the app (firmware/dyson/)
  FW-Dyson-BMS_V1.hex    tinfever FU-Dyson-BMS V1 for PIC16LF1847 packs: V6 PCB 61462 and 188002, V7 PCB 279857
                         and 228499, V8 PCB 180207 (V8 not listed upstream). GPL-3 + hardware addendum, COPYING beside it.
Your library (Firmware → Import my stock file…): stock files you import once into the app's private firmware
library on this computer (Tools → Firmware library); never shipped with the app (Dyson's code and data)
  Known-good stock EEPROM images: DC59 61462, SV03 188002, SV04 188002, SV10 180207, HH11 SV11 228499.
  Use them with Restore backup… on a stock pack with the same PCB number (the stock-firmware lockout fix).
  Two V10 S-record images from v10.7z (stock V10 per the owner; source not documented).
At flash time the picker offers the bundled open firmware, your stock files, or another file you choose.
Upstream releases: V10 v1.2 (reference-only without a publisher digest), V11/V15 v1.0.1 momentary and
  V12 v1.0.1 toggle (separate SHA-256-pinned asset). Match ATSAMD20E15, BQ7693003 at 0x08 and 7S for V12.
  Extract private ZIP/RAR/7z archives locally and import only the matching image; do not execute archive scripts.
  Additional V6/V7/V8 projects are research references, not validated firmware.

Flash a PIC pack (V6/V7/V8) with FU-Dyson-BMS
 1. Cells above 3.0 V and within 0.1 V; replace a dead group first.
 2. Read the PIC and keep the EEPROM backup (open it here; Restore backup… can put it back on a stock pack later,
    but not Dyson's program code, which reads as zeros).
 3. PICkit 3 Programmer App v3.10, target not powered by the PICkit, board awake → Import FW-Dyson-BMS_V1.hex
    (Check firmware file… must say MATCH) → Write (program memory and EEPROM).
 4. Red-green-blue LEDs at the next trigger pull mean the new firmware runs. Test charge and run on a fixture.
Unlock a stock PIC pack without new firmware
 • Fix the cells, then Restore backup… with a pre-lockout read of the same pack or the known-good image for the
   same PCB, EEPROM only, then Verify read-back…
Flash a SAMD20 pack (V10/V11/V15)
 1. Same cell checks. Wire the SWD probe (How to connect).
 2. The security bit is set, so OpenOCD must chip-erase first; that removes Dyson's firmware for good:
    openocd -f <the project's openocd_samd20 .cfg for your probe> -c "init; reset halt; at91samd chip-erase"
    openocd -f <same .cfg> -c "program <firmware.elf> verify reset exit"   (a .bin also needs the address 0x0)
 3. Pull the trigger and check the LEDs, then test charge and run on a fixture before use.
The app does not flash. Check firmware file… shows a file's SHA-256 and what it is."""


def manifest(directory=None):
    import json
    if directory is None:
        import hw_firmware
        directory = hw_firmware.DEFAULT_FW_DIR
    base = directory
    with open(os.path.join(base, "dyson", "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def known(digest, eeprom_digest=None, data=None):
    """Find a file (or its EEPROM content) in the manifest. Returns (section, entry) or (None, None)."""
    data = manifest() if data is None else data
    for section in ("firmware", "stock_eeprom", "other_images"):
        for entry in data.get(section, []):
            if digest and entry.get("sha256") == digest:
                return section, entry
            if digest and section == "firmware":
                for asset in entry.get("assets", []):
                    if asset.get("sha256") == digest:
                        return section, dict(entry, name=asset["name"], sha256=digest)
            if eeprom_digest and entry.get("eeprom_sha256") == eeprom_digest:
                return section, entry
    return None, None


def stock_tag(data):
    """Dyson's own EEPROM starts with a firmware tag such as 'PS1 V16.000.09'."""
    head = bytes(data[:16])
    if not head.startswith(b"PS1 V"):
        return None
    return head[:14].decode("ascii", "replace").strip()       # "PS1 Vnn.nnn.nn"


def check_firmware(path, data=None):
    """Identify a firmware or EEPROM image and compare its SHA-256 with the manifest. Never flashes."""
    import hashlib
    if os.path.getsize(path) > 1024 * 1024:
        raise ValueError("Too large for a Dyson BMS firmware file")
    with open(path, "rb") as f:
        raw = f.read()
    digest = hashlib.sha256(raw).hexdigest()
    text = raw.decode("ascii", "ignore")
    eeprom_digest, eeprom = None, None
    section, matched = known(digest, None, data)
    if section == "firmware" and matched.get("chip") == "ATSAMD20":
        chip = "SAMD20 replacement firmware (matched publisher SHA-256)"
    elif text.lstrip().startswith(":"):
        memory = intel_hex(text)
        program = [a for a in memory if a < 0x10000]
        filled = sum(1 for a in program if memory[a] not in (0, 0xFF))
        if any(HEX_EEPROM_BASE <= a < HEX_EEPROM_BASE + 2 * EEPROM_SIZE for a in memory):
            eeprom = eeprom_from_hex(text)
            eeprom_digest = hashlib.sha256(eeprom).hexdigest()
        if program and filled:
            chip = "PIC16(L)F1xxx firmware • %d program bytes" % len(program)
        elif program:
            chip = "PIC full read with protected (blank) program memory"
        elif eeprom is not None:
            chip = "PIC EEPROM image only"
        else:
            chip = "unknown HEX layout"
    elif text.lstrip().startswith("S0") or text.lstrip().startswith("S1"):
        chip = "Motorola S-record image (ARM, V10/V11 SAMD20?)"
    elif raw[:4] == b"\x7fELF":
        chip = "ELF image (V10/V11 SAMD20 build) • %d bytes" % len(raw)
    else:
        chip = "raw binary • %d bytes" % len(raw)
    lines = ["File  " + os.path.basename(path), "SHA-256  " + digest, "Looks like  " + chip]
    if eeprom is not None:
        tag = stock_tag(eeprom)
        lines.append("EEPROM  " + (tag and "Dyson stock data, tag " + tag or
                                   is_fu(eeprom) and "FU-Dyson-BMS initial data" or "unknown layout"))
    section, e = known(digest, eeprom_digest, data)
    if section == "firmware":
        lines.append("MATCH  replacement firmware %s %s for %s" % (e["project"], e["release"], ", ".join(e["packs"])))
        lines.append("Licence  " + e["licence"])
    elif section == "stock_eeprom":
        lines.append("MATCH  known-good stock EEPROM for PCB %s (%s, %s). Use it with Restore backup, same PCB only."
                     % (e["pcb"], e["model"], e["tag"]))
    elif section == "other_images":
        lines.append("MATCH  " + e["note"])
    else:
        lines.append("Not in the manifest. Compare the SHA-256 with the project's release page before use.")
    lines.append("Checked only. Nothing was flashed.")
    return "\n".join(lines)
