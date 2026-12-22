"""Client for ArduinoOBI (Makita LXT over OneWire). See firmware/dist/OBI-LICENSE.txt.

Reads are read-only. clear_errors() is the one write: the "Clear errors" sequence documented by the MIT-licensed
open-battery-information project by Martin Jansson (modules/makita_lxt.py, v0.2.3): test mode
(0x33 D9 96 A5) then reset error (0x33 DA 04). Makita packs have no unseal or seal step. Facts re-expressed
here with credit; no code copied from the GPL-3 web port."""
import hashlib
import os
import re
import time
import hw_firmware as hw
from read_until import Retry, until_found

IMAGES = {
    "uno": ("obi_uno.hex", "dd0d8c52d731ba99c6307c61b99a1b375083c106485a846644519a95a311f720", "avrdude"),
    "esp32c3": ("obi_esp32.bin", "8b5c313031ee0152dc6558259919e0999aac059c9c9e0505d057837043b03760", "esptool"),
}
# Each tuple specifies the bridge command, response length and request payload.
READS = {"version": (1, 3, b""), "message": (0x33, 40, bytes([0xaa, 0])),
         "model": (0xcc, 16, bytes([0xdc, 12])),
         "data": (0xcc, 29, bytes([0xd7, 0, 0, 255]))}


def query(port, field):
    cmd, length, args = READS[field]
    frame = bytes([1, len(args), length, cmd]) + args
    port.reset_input_buffer()
    if port.write(frame) != len(frame):
        raise IOError("Short OBI serial write")
    raw = port.read(length + 2)
    if len(raw) != length + 2 or raw[:2] != bytes([cmd, length]):
        raise IOError("Invalid OBI %s response. Check port, firmware and pack compatibility." % field)
    payload = raw[2:]
    if payload == b"\xff" * length or (field != "version" and not any(payload)):
        raise IOError("Blank OBI " + field)
    return payload


# Write frames for clear_errors (bridge command, response length, payload). Source: open-battery-information (MIT).
TESTMODE = (0x33, 9, bytes([0xd9, 0x96, 0xa5]))
RESET_ERROR = (0x33, 9, bytes([0xda, 0x04]))


def send(port, frame_def):
    cmd, length, args = frame_def
    frame = bytes([1, len(args), length, cmd]) + args
    port.reset_input_buffer()
    if port.write(frame) != len(frame):
        raise IOError("Short OBI serial write")
    raw = port.read(length + 2)
    if len(raw) != length + 2 or raw[:2] != bytes([cmd, length]):
        raise IOError("No valid OBI answer. Check port, firmware and pack contact.")
    return raw[2:]


def lock_state(msg):
    """From the 40-byte message: (status byte, locked?). Offsets as in render()."""
    return msg[27], bool(msg[28] & 15)


def clear_errors(port, confirmed, opener=None, settle=2):
    """Makita LXT after cell replacement: read -> test mode -> clear errors -> read again and compare.
    Returns a report dict. The pack must be one the user is authorised to service."""
    if confirmed is not True:
        raise ValueError("Confirm that the cells are replaced and the pack is yours to service")
    if not port:
        raise ValueError("Select the OBI serial port")
    if opener is None:
        import serial
        opener = lambda: serial.Serial(port, 9600, timeout=3, write_timeout=2)
    link = opener()
    log = []
    try:
        time.sleep(settle)
        model = query(link, "model")[:7].strip(b"\x00\xff ").decode("ascii", "replace")
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,7}", model):
            raise ValueError("Model not read. F0513-type packs are read-only in OBI; no clear-errors step is documented.")
        data = query(link, "data")
        cells = [int.from_bytes(data[i:i+2], "little") for i in range(2, 12, 2)]
        if max(cells) - min(cells) > 100 or min(cells) < 3000:
            raise ValueError("Cells not balanced (%s mV). Balance or replace cells before clearing errors." % cells)
        before = lock_state(query(link, "message"))
        log.append("Before: status 0x%02X, %s" % (before[0], "LOCKED" if before[1] else "UNLOCKED"))
        send(link, TESTMODE)
        send(link, RESET_ERROR)
        log.append("Sent test mode + clear errors")
        time.sleep(0.5)
        after = lock_state(query(link, "message"))
        log.append("After: status 0x%02X, %s" % (after[0], "LOCKED" if after[1] else "UNLOCKED"))
        ok = not after[1]
        log.append("Pack reports UNLOCKED. Now test it in a charger and under load." if ok else
                   "Pack still reports LOCKED. The fault may still be present, or this pack type does not accept the reset.")
        return {"model": model, "cells": cells, "before": before, "after": after, "ok": ok, "log": log,
                "source": "open-battery-information (Martin Jansson, MIT): Makita LXT test mode + reset error"}
    finally:
        link.close()


def read(port, version_only=False, opener=None, settle=2):
    if not port:
        raise ValueError("Select the OBI serial port")
    if opener is None:
        import serial
        opener = lambda: serial.Serial(port, 9600, timeout=3, write_timeout=2)
    link = opener()
    try:
        time.sleep(settle)
        version = ".".join(map(str, query(link, "version")))
        if version_only:
            return version
        message = query(link, "message")
        model = query(link, "model")[:7].strip(b"\x00\xff ").decode("ascii")
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,7}", model):
            raise ValueError("Unsupported model. F0513 and XGT are outside this reader.")
        return render(version, model, message, query(link, "data"))
    finally:
        link.close()


def read_until(port, cancelled, on_wait=None, opener=None, settle=2, interval=1.0):
    """Read rule: keep asking the LXT pack until it gives a usable reading, then return it.
    The OBI adapter itself must answer the version query; a pack that is missing, not seated or
    gives a blank or damaged reply is retried until cancelled() is true (read_until.Cancelled)."""
    if not port:
        raise ValueError("Select the OBI serial port")
    if opener is None:
        import serial
        opener = lambda: serial.Serial(port, 9600, timeout=3, write_timeout=2)
    link = opener()
    try:
        time.sleep(settle)
        try:
            version = ".".join(map(str, query(link, "version")))
        except IOError as exc:
            raise IOError("The OBI adapter on %s is not answering. Check the port and its firmware. %s" % (port, exc))

        def attempt():
            try:
                message = query(link, "message")
                raw_model = query(link, "model")[:7].strip(b"\x00\xff ")
                data = query(link, "data")
            except IOError as exc:
                raise Retry("No pack reply yet (%s)" % exc)
            model = raw_model.decode("ascii", "replace")
            if not re.fullmatch(r"[A-Za-z0-9_-]{3,7}", model):
                raise ValueError("Unsupported model. F0513 and XGT are outside this reader.")
            try:
                return render(version, model, message, data)
            except ValueError as exc:
                raise Retry(str(exc))
        return until_found(attempt, cancelled, on_wait, interval)
    finally:
        link.close()


def render(version, model, msg, data):
    if len(msg) != 40 or len(data) != 29:
        raise ValueError("Incomplete OBI data")
    def word(offset):
        return int.from_bytes(data[offset:offset+2], "little")
    def swap(byte):
        return ((byte & 15) << 4) | (byte >> 4)
    cells = [word(i) for i in range(2, 12, 2)]
    count = ((swap(msg[34]) << 8) + swap(msg[35])) & 4095
    temps = [word(14), word(16)]
    if any(v > 6000 for v in cells) or not any(cells) or not 0 < word(0) <= 30000:
        raise ValueError("Unusable LXT voltage response")
    lines = ["ArduinoOBI " + version + "   LXT " + model,
             "Status 0x%02X   %s   Charge count estimate %d" %
             (msg[27], "LOCKED" if msg[28] & 15 else "UNLOCKED", count),
             "Pack %d mV   Spread %d mV" % (word(0), max(cells)-min(cells)),
             "   ".join("C%d %d mV" % (i, v) for i, v in enumerate(cells, 1)),
             "Temperature channels   " + " / ".join("%.2f °C" % (v/100) if v < 20000 else "unavailable" for v in temps)]
    if abs(sum(cells) - word(0)) > 250:
        lines.append("Check readings. Cell sum differs from pack voltage by more than 250 mV.")
    return "\n".join(lines + ["Diagnostic snapshot only. Verify faults with the pack manufacturer."])


def image(board, directory=None):
    name, digest, tool = IMAGES[board]
    path = os.path.join(directory or hw.DEFAULT_FW_DIR, "dist", name)
    with open(path, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != digest:
            raise ValueError("OBI image checksum mismatch")
    return path, tool


def update(board, port, confirmed, *, tool=None, runner=None, probe=None, on_line=None, baud=None):
    if confirmed is not True or board not in IMAGES or not port:
        raise ValueError("Confirm the exact adapter and port with battery detached")
    path, kind = image(board)
    tool = tool or hw.find_tool(kind)
    if not tool:
        raise FileNotFoundError(hw.TOOL_HELP[kind])
    argv = hw.flash_argv(board, port, path, tool, baud=baud)
    rc, _ = (runner or hw._stream)(argv, on_line)
    if rc:
        raise RuntimeError("Flasher failed. Do not reconnect a pack.")
    try:
        version = (probe or read)(port, version_only=True)
    except Exception as exc:
        return "Flasher succeeded. OBI response unverified. Recheck serial port. " + str(exc)
    return "Flasher succeeded. OBI protocol responded with firmware " + version
