"""CP2112 Recovery Center backend (issue #74). Desktop only: Windows 7, Windows 10/11 and Linux.

Report layouts follow Silicon Labs AN495 (CP2112 Interface Specification):
  0x01 Reset Device (feature out, byte 1 = 0x01)   0x05 Get Version (part 0x0C, device version)
  0x06 SMBus Configuration (clock big-endian, address, auto-send, write/read timeout ms, SCL low, retries)
  0x11 Data Write Read Request   0x12 Data Read Force Send   0x13 Data Read Response
  0x15/0x16 Transfer Status       0x17 Cancel Transfer
  0x20 Lock Byte (bit = 1 still programmable)   0x21 USB Configuration (VID/PID low byte first)
  0x22/0x23/0x24 Manufacturer / Product / Serial string (length+2, 0x03, UTF-16LE)

Rules enforced here, not only in the window:
  * Nothing is sent to a HID device before the operator picked it explicitly AND it answered report 0x05 with
    part number 0x0C. Unknown or non-answering devices receive no reset, cancel, configuration or data report.
  * One-time-programmable customisation (0x20 lock byte, 0x21 USB configuration, 0x22-0x24 strings) is read only.
    No code path sends those report IDs as output or feature-set, including the advanced console.
  * GPIO writes (0x02, 0x04) and SMBus data writes (0x14) are not offered; battery writes belong to the
    documented service tools.
  * Cancel and reset need an explicit confirmation token from the caller (the window asks the operator) and the
    app must not hold the adapter open. After a reset the device is found again and re-validated before use.
  * Every read-only snapshot can be saved as a backup; a later snapshot is compared to prove the
    customisation bytes did not change.
Physical validation on the owner's 89C4:001D and 45EB:1451 adapters is still pending.
"""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

PART_CP2112 = 0x0C
KNOWN_IDS = ((0x10C4, 0xEA90), (0x89C4, 0x001D), (0x45EB, 0x1451))
READ_FEATURES = (0x02, 0x03, 0x05, 0x06, 0x20, 0x21, 0x22, 0x23, 0x24)
OTP_REPORTS = (0x20, 0x21, 0x22, 0x23, 0x24)
CONSOLE_OUT = (0x10, 0x11, 0x12, 0x15, 0x17)   # interrupt-out reports the console may send (no 0x14 writes)
NEVER_SEND = set(OTP_REPORTS) | {0x01, 0x02, 0x04, 0x06, 0x14}   # never from the console; reset/0x06 have guarded paths
CONFIRM_CANCEL = "CANCEL TRANSFER"
CONFIRM_RESET = "RESET ADAPTER"
MAX_CLOCK = 100000

# Historical voltage test from the owner's bench evidence (issue #74): 100 kHz, SBS address 0x0B (wire 0x16),
# command 0x09 Voltage, two bytes little-endian. FF 2A -> 11007 mV, FC 2A -> 11004 mV.
VOLTAGE_PRESET = {"clock_hz": 100000, "address7": 0x0B, "command": 0x09, "length": 2}


class RecoveryError(Exception):
    """A refused or failed recovery step. Nothing further was sent."""


class Refused(RecoveryError):
    """The step is not allowed (safety rule), so it was not attempted."""


def wire_address(address7):
    """7-bit SMBus address -> 8-bit wire address used by the CP2112 (LSB 0)."""
    if not isinstance(address7, int) or not 0x01 <= address7 <= 0x7B:
        raise Refused("7-bit address must be 0x01-0x7B")
    return address7 << 1


def seven_bit(wire):
    if not isinstance(wire, int) or wire & 1 or not 0x02 <= wire <= 0xF6:
        raise Refused("Wire address must be even, 0x02-0xF6")
    return wire >> 1


def decode_word_le(data):
    if len(data) != 2:
        raise RecoveryError("Expected two bytes, got %d" % len(data))
    return data[0] | data[1] << 8


def describe(item):
    vid, pid = int(item.get("vendor_id") or 0), int(item.get("product_id") or 0)
    return {"usb_id": "%04X:%04X" % (vid, pid), "vendor_id": vid, "product_id": pid,
            "path": item.get("path"), "interface": item.get("interface_number"),
            "manufacturer": str(item.get("manufacturer_string") or ""),
            "product": str(item.get("product_string") or ""),
            "serial": str(item.get("serial_number") or ""),
            "known_cp2112_id": (vid, pid) in KNOWN_IDS,
            "usage_page": item.get("usage_page")}


def _vendor_hid(item):
    """Vendor-defined HID interfaces only; keyboards, mice and consumer controls are never listed."""
    page = item.get("usage_page")
    return page is None or page == 0 or page >= 0xFF00


def inventory(hid):
    """Every vendor-defined HID interface with its metadata. Listing sends no report to any device."""
    out, seen = [], set()
    for item in hid.enumerate(0, 0):
        if not _vendor_hid(item):
            continue
        key = item.get("path")
        if key in seen:
            continue
        seen.add(key)
        out.append(describe(item))
    out.sort(key=lambda d: (not d["known_cp2112_id"], d["usb_id"], str(d["path"])))
    return out


def decode_config(cfg):
    if len(cfg) < 14 or cfg[0] != 0x06:
        raise RecoveryError("Incomplete SMBus configuration report 0x06")
    return {"clock_hz": int.from_bytes(bytes(cfg[1:5]), "big"), "own_address_wire": cfg[5] & 0xFE,
            "auto_send_read": cfg[6], "write_timeout_ms": cfg[7] << 8 | cfg[8],
            "read_timeout_ms": cfg[9] << 8 | cfg[10], "scl_low_timeout": cfg[11], "retry_time": cfg[12] << 8 | cfg[13]}


LOCK_FIELDS = ("VID", "PID", "max power", "power mode", "release version", "manufacturer string",
               "product string", "serial string")


def decode_lock(rep):
    if len(rep) < 2 or rep[0] != 0x20:
        raise RecoveryError("Invalid lock byte report 0x20")
    b = rep[1]
    return {"raw": b, "programmable": [n for i, n in enumerate(LOCK_FIELDS) if b >> i & 1],
            "locked_or_customised": [n for i, n in enumerate(LOCK_FIELDS) if not b >> i & 1]}


def decode_usb_config(rep):
    if len(rep) < 10 or rep[0] != 0x21:
        raise RecoveryError("Invalid USB configuration report 0x21")
    return {"vid": "%04X" % (rep[1] | rep[2] << 8), "pid": "%04X" % (rep[3] | rep[4] << 8),
            "max_power_ma": rep[5] * 2, "power_mode": {0: "bus powered", 1: "self powered (regulator off)",
                                                       2: "self powered (regulator on)"}.get(rep[6], "unknown %d" % rep[6]),
            "release": "%d.%d" % (rep[7], rep[8]), "mask": rep[9]}


def decode_string(rep, rid):
    if len(rep) < 3 or rep[0] != rid:
        raise RecoveryError("Invalid string report 0x%02X" % rid)
    n = rep[1] - 2
    if rep[1] < 2 or n > 60 or (n > 0 and rep[2] != 0x03) or 3 + n > len(rep):
        raise RecoveryError("Malformed string report 0x%02X" % rid)
    return bytes(rep[3:3 + n]).decode("utf-16-le", "replace") if n else ""


class Session:
    """One explicitly chosen HID interface. Opened only for the duration of a recovery step."""

    def __init__(self, hid, candidate, app_holds_adapter=False, clock=time.monotonic, sleep=time.sleep):
        if not isinstance(candidate, dict) or not candidate.get("path"):
            raise Refused("Pick one device from the list first.")
        if app_holds_adapter:
            raise Refused("Disconnect the adapter in the top bar first; recovery needs the adapter to itself.")
        self.hid, self.candidate, self.clock, self.sleep = hid, dict(candidate), clock, sleep
        self.dev = None
        self.validated = None
        self.log = []

    # ---- low level ----
    def _note(self, text):
        self.log.append("%s %s" % (datetime.now(timezone.utc).strftime("%H:%M:%S"), text))

    def open(self):
        if self.dev is None:
            dev = self.hid.device()
            try:
                dev.open_path(self.candidate["path"])
            except Exception as exc:
                raise RecoveryError("Could not open %s: %s (unplugged or in use by another program?)"
                                    % (self.candidate.get("usb_id"), exc))
            self.dev = dev
        return self

    def close(self):
        if self.dev is not None:
            try:
                self.dev.close()
            except Exception:
                pass
            self.dev = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()

    def _get(self, rid, minimum):
        if rid not in READ_FEATURES:
            raise Refused("Report 0x%02X is not a readable feature report" % rid)
        if rid != 0x05 and not self.validated:
            raise Refused("Validate the device (report 0x05, part 0x0C) before reading other reports.")
        if self.dev is None:
            raise RecoveryError("Device is not open")
        try:
            data = list(self.dev.get_feature_report(rid, 64) or [])
        except Exception as exc:
            raise RecoveryError("Reading report 0x%02X failed: %s" % (rid, exc))
        if len(data) < minimum or data[0] != rid:
            raise RecoveryError("Invalid or short HID report 0x%02X (%d bytes)" % (rid, len(data)))
        return data

    def _need_validated(self):
        if not self.validated:
            raise Refused("This device has not been validated as a CP2112 (report 0x05).")

    def _out(self, report):
        rid = report[0]
        if rid in NEVER_SEND:
            raise Refused("Report 0x%02X is never sent by this tool." % rid)
        self._need_validated()
        try:
            n = self.dev.write(list(report) + [0] * (64 - len(report)))
        except Exception as exc:
            raise RecoveryError("Write of report 0x%02X failed: %s" % (rid, exc))
        if n is not None and n < 0:
            raise RecoveryError("Write of report 0x%02X failed" % rid)

    def _read_in(self, timeout_ms):
        try:
            return list(self.dev.read(64, timeout_ms) or [])
        except Exception as exc:
            raise RecoveryError("Adapter stopped answering: %s" % exc)

    # ---- steps ----
    def identify(self):
        """Report 0x05 only. Sets validated when the part number is 0x0C."""
        part = self._get(0x05, 3)
        if part[1] != PART_CP2112:
            self.validated = None
            raise Refused("Part number 0x%02X is not a CP2112 (0x0C); nothing else will be sent." % part[1])
        self.validated = {"part": part[1], "revision": part[2], "usb_id": self.candidate.get("usb_id"),
                          "serial": self.candidate.get("serial", "")}
        self._note("validated %s part 0x0C rev %d" % (self.candidate.get("usb_id"), part[2]))
        return dict(self.validated)

    def snapshot(self):
        """Read-only report of configuration and one-time-programmable status."""
        if not self.validated:
            self.identify()
        snap = {"taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "device": {k: self.candidate.get(k) for k in ("usb_id", "manufacturer", "product", "serial",
                                                              "interface", "known_cp2112_id")},
                "part": self.validated["part"], "revision": self.validated["revision"], "raw": {}, "errors": {}}
        for rid, minimum in ((0x06, 14), (0x20, 2), (0x21, 10), (0x22, 3), (0x23, 3), (0x24, 3)):
            try:
                snap["raw"]["%02X" % rid] = bytes(self._get(rid, minimum)).hex()
            except Refused:
                raise
            except RecoveryError as exc:
                snap["errors"]["%02X" % rid] = str(exc)
        raw = {k: list(bytes.fromhex(v)) for k, v in snap["raw"].items()}
        decoded = {}
        for key, name, fn in (("06", "smbus", decode_config), ("20", "lock", decode_lock), ("21", "usb", decode_usb_config)):
            if key in raw:
                try:
                    decoded[name] = fn(raw[key])
                except RecoveryError as exc:
                    snap["errors"][key] = str(exc)
        for rid, name in ((0x22, "manufacturer_string"), (0x23, "product_string"), (0x24, "serial_string")):
            key = "%02X" % rid
            if key in raw:
                try:
                    decoded[name] = decode_string(raw[key], rid)
                except RecoveryError as exc:
                    snap["errors"][key] = str(exc)
        snap["decoded"] = decoded
        self._note("snapshot read (%d reports, %d errors)" % (len(snap["raw"]), len(snap["errors"])))
        return snap

    def cancel_transfer(self, confirm):
        if confirm != CONFIRM_CANCEL:
            raise Refused("Cancel needs the operator's confirmation.")
        self._need_validated()
        self._out([0x17, 0x01])
        drained = 0
        for _ in range(8):
            if not self._read_in(15):
                break
            drained += 1
        self._note("cancel transfer sent, %d stale reports discarded" % drained)
        return {"cancelled": True, "discarded_reports": drained}

    def soft_reset(self, confirm, wait_s=8.0):
        """AN495 0x01 reset (volatile settings only; OTP untouched). Re-finds and re-validates the device."""
        if confirm != CONFIRM_RESET:
            raise Refused("Reset needs the operator's confirmation.")
        self._need_validated()
        before = dict(self.validated)
        try:
            self.dev.send_feature_report([0x01, 0x01])
        except Exception:
            pass   # the device drops off the bus while resetting; a send error here is expected
        self.close()
        self.validated = None
        self._note("reset sent, waiting for re-enumeration")
        found = self.wait_for(before, wait_s)
        self.candidate = found
        self.open()
        again = self.identify()
        if again["revision"] != before["revision"]:
            raise RecoveryError("Device came back with a different revision; stop and check the adapter.")
        return {"reset": True, "revalidated": again}

    def wait_for(self, before, wait_s):
        deadline = self.clock() + wait_s
        self.sleep(0.5)
        while self.clock() < deadline:
            matches = [d for d in inventory(self.hid) if d["usb_id"] == before["usb_id"]
                       and (not before.get("serial") or d["serial"] == before["serial"])]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise RecoveryError("More than one identical adapter is connected; unplug the others.")
            self.sleep(0.25)
        raise RecoveryError("Adapter did not reconnect within %.0f s. Unplug and replug it, then scan again." % wait_s)

    def configure_bounded(self, clock_hz=100000):
        """Volatile 0x06 settings: <=100 kHz, manual read, 500 ms timeouts, SCL-low timeout on, 3 retries."""
        self._need_validated()
        if not 10000 <= int(clock_hz) <= MAX_CLOCK:
            raise Refused("Clock must be 10-100 kHz")
        cfg = self._get(0x06, 14)
        own = cfg[5] & 0xFE
        if own == wire_address(VOLTAGE_PRESET["address7"]):
            own = 0x02
        settings = [0x06] + list(int(clock_hz).to_bytes(4, "big")) + [own, 0, 0x01, 0xF4, 0x01, 0xF4, 1, 0, 3]
        try:
            self.dev.send_feature_report(settings)
        except Exception as exc:
            raise RecoveryError("SMBus configuration was not accepted: %s" % exc)
        actual = self._get(0x06, 14)
        if actual[:14] != settings:
            raise RecoveryError("CP2112 did not accept bounded SMBus settings (read back %s)" % bytes(actual[:14]).hex(" "))
        self._note("bounded SMBus settings applied (%d Hz)" % clock_hz)
        return decode_config(actual)

    def _status(self, deadline):
        while self.clock() < deadline:
            self._out([0x15, 0x01])
            r = self._read_in(100)
            if not r or r[0] == 0x13:
                continue   # nothing yet, or a late data report from an earlier request
            if len(r) < 7 or r[0] != 0x16:
                raise RecoveryError("Unexpected transfer-status report")
            if r[1] == 0x01:
                self.sleep(0.01)
                continue
            return r
        self.cancel_transfer(CONFIRM_CANCEL)
        raise RecoveryError("Bus busy or no response; transfer cancelled.")

    def smbus_read(self, address7, command, length, timeout_s=1.5):
        """One bounded write-read (0x11 + 0x12 + 0x13). No battery write is possible through this call."""
        self._need_validated()
        if not 1 <= length <= 32 or not 0 <= command <= 0xFF:
            raise Refused("Read 1-32 bytes of one command byte")
        wire = wire_address(address7)
        deadline = self.clock() + timeout_s
        self._out([0x11, wire, 0, length, 1, command])
        r = self._status(deadline)
        if r[1] != 0x02:
            self.cancel_transfer(CONFIRM_CANCEL)
            raise RecoveryError("Transfer failed: status %d/%d (NACK, timeout or arbitration)" % (r[1], r[2]))
        got = r[5] << 8 | r[6]
        if got != length:
            raise RecoveryError("Adapter received %d of %d bytes" % (got, length))
        self._out([0x12, 0, length])
        data = []
        while len(data) < length and self.clock() < deadline:
            rep = self._read_in(100)
            if not rep or rep[0] != 0x13:
                continue
            if rep[1] == 0x03:
                raise RecoveryError("Read completed with error")
            data += rep[3:3 + rep[2]]
        if len(data) != length:
            self.cancel_transfer(CONFIRM_CANCEL)
            raise RecoveryError("Read response incomplete")
        return bytes(data)

    def voltage_test(self):
        p = VOLTAGE_PRESET
        cfg = self.configure_bounded(p["clock_hz"])
        raw = self.smbus_read(p["address7"], p["command"], p["length"])
        mv = decode_word_le(raw)
        self._note("voltage test %s -> %d mV" % (raw.hex(" "), mv))
        return {"raw": raw.hex(" ").upper(), "millivolts": mv, "address7": "0x%02X" % p["address7"],
                "wire": "0x%02X" % wire_address(p["address7"]), "command": "0x%02X" % p["command"],
                "clock_hz": cfg["clock_hz"], "plausible": 2500 <= mv <= 60000}

    # ---- advanced console ----
    def console(self, action, report_id, payload=b""):
        """Restricted console. 'get' = feature get (read-only IDs); 'out' = interrupt out, allow-listed IDs only."""
        self._need_validated()
        if action == "get":
            return {"in": bytes(self._get(report_id, 1)).hex(" ")}
        if action == "out":
            if report_id in NEVER_SEND:
                raise Refused("Report 0x%02X is blocked: one-time programmable, reset, configuration, GPIO or "
                              "battery write." % report_id)
            if report_id not in CONSOLE_OUT:
                raise Refused("Interrupt report 0x%02X is not on the console allow-list." % report_id)
            payload = bytes(payload)
            if len(payload) > 20:
                raise Refused("Console payload limited to 20 bytes")
            if report_id in (0x10, 0x11):
                if not payload:
                    raise Refused("Address byte required")
                seven_bit(payload[0])
            self._out([report_id] + list(payload))
            back = self._read_in(200)
            self._note("console out %02X %s" % (report_id, payload.hex(" ")))
            return {"out": bytes([report_id]).hex() + (" " + payload.hex(" ") if payload else ""),
                    "in": bytes(back).hex(" ")}
        raise Refused("Unknown console action")


def compare_snapshots(before, after):
    """The customisation reports must be byte-identical; volatile 0x06 may differ."""
    changed = [k for k in ("20", "21", "22", "23", "24")
               if before.get("raw", {}).get(k) != after.get("raw", {}).get(k)]
    missing = [k for k in ("20", "21") if k not in after.get("raw", {}) or k not in before.get("raw", {})]
    return {"otp_unchanged": not changed and not missing, "changed": changed, "not_read": missing}


def profiles_path():
    try:
        import theme
        return Path(theme.settings_path()).with_name("cp2112_profiles.json")
    except Exception:
        return Path(os.path.expanduser("~")) / ".config" / "shubietah-bms" / "cp2112_profiles.json"


def save_profile(snapshot, path=None):
    """Remember a validated non-standard adapter (VID:PID, part, revision, strings) locally."""
    if snapshot.get("part") != PART_CP2112:
        raise Refused("Only validated CP2112 adapters can be saved.")
    path = Path(path or profiles_path())
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
        rows = rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        rows = []
    dev = snapshot["device"]
    dec = snapshot.get("decoded", {})
    row = {"usb_id": dev["usb_id"], "part": snapshot["part"], "revision": snapshot["revision"],
           "product": dec.get("product_string", dev.get("product", "")),
           "manufacturer": dec.get("manufacturer_string", dev.get("manufacturer", "")),
           "verified_at": snapshot["taken_at"]}
    rows = [r for r in rows if isinstance(r, dict) and r.get("usb_id") != row["usb_id"]] + [row]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    tmp.replace(path)
    return row


def load_profiles(path=None):
    try:
        rows = json.loads(Path(path or profiles_path()).read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and r.get("part") == PART_CP2112]
    except (OSError, ValueError, TypeError):
        return []


def save_json(data, path):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)
    return path


def export_diagnostics(session, snapshot, path, extra=None):
    return save_json({"tool": "BMS Analyzer CP2112 Recovery Center", "snapshot": snapshot, "log": session.log,
                      "extra": extra or {}}, path)
