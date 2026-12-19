"""Dyson V6 / V7 / V8 (PIC16LF1847 + ISL94208) stock-firmware lockout clear, file-based.

The app never drives the chip. The technician reads the PIC's 256-byte data EEPROM with a PICkit 3/4
(EEPROM only, program memory unticked), opens the read here, and the app:

1. checks it is a stock Dyson EEPROM (first six bytes "PS1 V1"), not blank, not read-protected;
2. saves an unchanged backup HEX of the read;
3. writes a patched EEPROM-only Intel HEX in which only bytes 0x1E..0x21 change, to 00 00 7F 00;
4. after the technician writes that file with the PICkit and reads the EEPROM again, checks the re-read.

Source of the header check and the four-byte value (facts only, re-expressed, no code copied; this app
stays MIT): kumdzio, PIC16LF1847arduino-programmer, "Dyson_original_firmware_unlocker_with_eeprom_check"
(GPL-3), tested on stock packs by its users (repository issue #2). Dyson has not published what these
bytes mean. EEPROM address in HEX files (byte address 0x1E000, one byte per program word) from Microchip
DS41439A, PIC16F/LF1847 memory programming specification.
"""
import os
import re
import time

SIZE = 256
HEADER = b"PS1 V1"                      # first six EEPROM bytes of the stock firmware the fix was tested on
LOCK_AT = 0x1E
LOCK_CLEARED = bytes((0x00, 0x00, 0x7F, 0x00))
HEX_BASE = 0x1E000                       # data EEPROM in a PIC16(L)F1847 HEX file: word 0xF000 x 2 bytes
SPREAD_MAX_MV, CELL_MIN_MV = 100, 3000

SOURCE = ("kumdzio/PIC16LF1847arduino-programmer (GPL-3): stock-firmware unlocker with EEPROM check. "
          "Facts only; no code copied.")


class EepromError(ValueError):
    pass


# ---------------------------------------------------------------- reading files
def _from_intel_hex(text):
    mem, upper = {}, 0
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise EepromError("line %d is not Intel HEX" % n)
        try:
            raw = bytes.fromhex(line[1:])
        except ValueError:
            raise EepromError("line %d has bad hex digits" % n)
        if len(raw) < 5 or len(raw) != raw[0] + 5:
            raise EepromError("line %d has the wrong length" % n)
        if sum(raw) & 0xFF:
            raise EepromError("line %d fails its checksum" % n)
        count, addr, kind, data = raw[0], (raw[1] << 8) | raw[2], raw[3], raw[4:4 + raw[0]]
        if kind == 0:
            for i, b in enumerate(data):
                mem[upper + addr + i] = b
        elif kind == 1:
            break
        elif kind == 4:
            upper = ((data[0] << 8) | data[1]) << 16
        elif kind == 2:
            upper = ((data[0] << 8) | data[1]) << 4
    if not any(HEX_BASE <= a < HEX_BASE + 2 * SIZE for a in mem):
        raise EepromError("the HEX file has no EEPROM data (expected at byte address 0x1E000). "
                          "Read with EEPROM ticked, then export.")
    # one EEPROM byte per program word: low byte holds the data; unwritten addresses read as erased 0xFF
    return bytes(mem.get(HEX_BASE + 2 * i, 0xFF) for i in range(SIZE))


def _from_text(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        toks = re.split(r"[\s,;:|]+", line)
        # an address column: a first token of 3+ hex digits, or of 2 digits followed by 16 more values
        if toks and re.fullmatch(r"(0x)?[0-9A-Fa-f]{3,4}", toks[0]):
            toks = toks[1:]
        elif len(toks) == 17 and re.fullmatch(r"[0-9A-Fa-f]{2}", toks[0]):
            toks = toks[1:]
        for t in toks:
            t = t[2:] if t.lower().startswith("0x") else t
            if not t:
                continue
            if not re.fullmatch(r"[0-9A-Fa-f]{1,2}", t):
                raise EepromError("unexpected text %r: use the PICkit HEX export or plain hex bytes" % t)
            out.append(int(t, 16))
    if len(out) == 2 * SIZE and all(out[i] == 0 for i in range(1, 2 * SIZE, 2)):
        out = out[::2]                     # pasted as 16-bit words: value then a zero byte
    if len(out) != SIZE:
        raise EepromError("found %d byte values, expected %d" % (len(out), SIZE))
    return bytes(out)


def load_eeprom(path):
    """Return the 256 EEPROM bytes from a PICkit/IPE HEX export, hex text, or a raw 256-byte .bin."""
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) == SIZE and not path.lower().endswith((".hex", ".txt")):
        return raw
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        raise EepromError("not a text HEX file and not a 256-byte .bin (%d bytes)" % len(raw))
    if text.lstrip().startswith(":"):
        return _from_intel_hex(text)
    return _from_text(text)


# ---------------------------------------------------------------- checks and patch
def check(data):
    """Read-only verdict on one EEPROM read. 'ok' means the lockout clear may be offered."""
    data = bytes(data)
    lock = data[LOCK_AT:LOCK_AT + 4]
    r = {"size_ok": len(data) == SIZE, "header": data[:6], "lock": lock, "ok": False, "cleared": False}
    if len(data) != SIZE:
        r["why"] = "read is %d bytes, expected %d" % (len(data), SIZE)
    elif data == b"\xff" * SIZE:
        r["why"] = "EEPROM is blank (all 0xFF): nothing to clear, or the read failed"
    elif data == b"\x00" * SIZE:
        r["why"] = "EEPROM reads all 0x00: data protection (CPD) on, or the PICkit did not reach the chip"
    elif data[:6] != HEADER:
        r["why"] = ("first bytes are %s, not the stock 'PS1 V1' header: not stock Dyson firmware (or an FU-Dyson-BMS "
                    "pack), so the clear is not offered" % data[:6].hex(" ").upper())
    elif lock == LOCK_CLEARED:
        r.update(ok=True, cleared=True, why="stock EEPROM; bytes 0x1E-0x21 already hold the cleared value")
    else:
        r.update(ok=True, why="stock EEPROM ('PS1 V1'); bytes 0x1E-0x21 = %s" % lock.hex(" ").upper())
    return r


def patch(data):
    """The patched image: identical to the read except bytes 0x1E..0x21."""
    if not check(data)["ok"]:
        raise EepromError(check(data)["why"])
    out = bytearray(data)
    out[LOCK_AT:LOCK_AT + 4] = LOCK_CLEARED
    return bytes(out)


def changed(a, b):
    """[(address, before, after)] for every byte that differs."""
    return [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]


def verify(before, reread):
    """Check the read taken after the PICkit write. Returns (ok, lines)."""
    lines, ok = [], True
    if len(reread) != SIZE:
        return False, ["re-read is %d bytes, expected %d" % (len(reread), SIZE)]
    if reread[:6] != HEADER:
        ok = False
        lines.append("FAIL header is %s, not 'PS1 V1'" % reread[:6].hex(" ").upper())
    if reread[LOCK_AT:LOCK_AT + 4] == LOCK_CLEARED:
        lines.append("OK   bytes 0x1E-0x21 = 00 00 7F 00")
    else:
        ok = False
        lines.append("FAIL bytes 0x1E-0x21 = %s (expected 00 00 7F 00)" % reread[LOCK_AT:LOCK_AT + 4].hex(" ").upper())
    other = [c for c in changed(before, reread) if not LOCK_AT <= c[0] < LOCK_AT + 4]
    if other:
        lines.append("NOTE %d other byte(s) differ from the first read (the pack's own firmware may have logged "
                     "since): %s" % (len(other), ", ".join("0x%02X %02X->%02X" % c for c in other[:12])
                                     + (" ..." if len(other) > 12 else "")))
    else:
        lines.append("OK   every other byte matches the first read")
    return ok, lines


def cells_verdict(cells_mv):
    """Technician-measured cell-group voltages (mV). Returns (ok, text). The clear does not fix weak cells."""
    if len(cells_mv) < 2:
        return False, "enter every cell group voltage (V6/V7/V8 packs have 6 groups)"
    spread, low = max(cells_mv) - min(cells_mv), min(cells_mv)
    ok = spread <= SPREAD_MAX_MV and low >= CELL_MIN_MV
    return ok, "%d groups, lowest %d mV (min %d), spread %d mV (max %d)" % (
        len(cells_mv), low, CELL_MIN_MV, spread, SPREAD_MAX_MV)


def parse_cells(text):
    """'3.91 3.90 3.92' or '3910, 3905' -> [mV]. Values under 10 are taken as volts."""
    vals = []
    for t in re.split(r"[\s,;/]+", text.strip()):
        if not t:
            continue
        v = float(t)
        vals.append(int(round(v * 1000)) if v < 10 else int(round(v)))
    return vals


# ---------------------------------------------------------------- writing files
def _rec(addr, kind, data):
    body = bytes((len(data), (addr >> 8) & 0xFF, addr & 0xFF, kind)) + bytes(data)
    return ":" + (body + bytes(((-sum(body)) & 0xFF,))).hex().upper()


def to_hex(data):
    """EEPROM-only Intel HEX: data at byte address 0x1E000, each EEPROM byte as a (byte, 0x00) word."""
    if len(data) != SIZE:
        raise EepromError("need %d bytes" % SIZE)
    words = bytearray()
    for b in data:
        words += bytes((b, 0x00))
    lines = [_rec(0, 4, ((HEX_BASE >> 24) & 0xFF, (HEX_BASE >> 16) & 0xFF))]
    for off in range(0, len(words), 16):
        lines.append(_rec((HEX_BASE + off) & 0xFFFF, 0, words[off:off + 16]))
    lines.append(":00000001FF")
    return "\n".join(lines) + "\n"


def save_job(data, src_path, out_dir=None, serial=""):
    """Write the backup and the patched HEX next to the read (or in out_dir). Returns (backup, patched)."""
    patched = patch(data)
    out_dir = out_dir or os.path.dirname(os.path.abspath(src_path))
    stem = os.path.splitext(os.path.basename(src_path))[0]
    tag = time.strftime("%Y%m%d-%H%M%S") + ("_" + re.sub(r"[^A-Za-z0-9-]", "", serial) if serial else "")
    backup = os.path.join(out_dir, "%s_backup_%s.hex" % (stem, tag))
    fixed = os.path.join(out_dir, "%s_lockclear_%s.hex" % (stem, tag))
    for path, img in ((backup, data), (fixed, patched)):
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(to_hex(img))
    return backup, fixed


def report(serial, cells_text, before, reread=None, files=()):
    lines = ["Dyson V6/V7/V8 lockout clear (PICkit, EEPROM only)", time.strftime("%Y-%m-%d %H:%M:%S"),
             "Pack serial: %s" % serial, "Cell groups: %s" % cells_text,
             "Before: header %s, bytes 0x1E-0x21 %s" % (before[:6].hex(" ").upper(), before[LOCK_AT:LOCK_AT + 4].hex(" ").upper())]
    lines += ["File: %s" % f for f in files]
    if reread is not None:
        ok, v = verify(before, reread)
        lines += ["After (re-read): " + ("PASS" if ok else "FAIL")] + ["  " + x for x in v]
    lines += ["Source: " + SOURCE, "Bench-test the pack (charge, discharge under load, temperature) before use."]
    return "\n".join(lines)
