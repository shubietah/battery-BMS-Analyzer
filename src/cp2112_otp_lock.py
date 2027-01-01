"""Advanced OTP Hardware Lock for NEW CP2112 adapters (issue #74, scope addition of 1 January 2027).

Separate from the Recovery Center and disabled by default. It can only CLEAR bits of the one-time-programmable
lock byte (AN495 section 8.1, report 0x20: bit = 1 field still programmable, bit = 0 locked; bit 0 VID, 1 PID,
2 max power, 3 power mode, 4 release version, 5 manufacturer string, 6 product string, 7 serial string).
A cleared bit can never be set again, so this is permanent.

Rules enforced here:
  * explicit device selection, part 0x0C and a supported revision, identity read twice and identical, and
    identical to the local backup taken in this workflow;
  * the operator picks the fields (none preselected), reads the irreversible warning and types the exact
    confirmation phrase;
  * the new value only clears the selected bits and keeps every bit already cleared (new = current & ~selected);
  * USB identity (0x21) and strings (0x22-0x24) are never written; no other report is sent by this module;
  * exactly one write, no retries; then readback of 0x20 and 0x21, reconnect and re-validation. Anything that
    cannot be confirmed is reported as UNKNOWN, never as success.
  * Physical writes stay OFF until the owner has validated the workflow on a sacrificial adapter. They can be
    switched on for that bench session only with the environment variable BENCH_ENV set to BENCH_PHRASE.
Clone behaviour and compatibility with vendor tools (for example BE2Works) are unverified. Locking fields does not
protect against changes in any software's licensing or authentication.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import cp2112_recovery as rc

LOCK_REPORT = 0x20
USB_CONFIG_REPORT = 0x21
SUPPORTED_REVISIONS = (2,)          # the owner's adapters (part 0x0C revision 2); others are refused
FIELDS = rc.LOCK_FIELDS              # bit order from AN495 section 8.1
CONFIRM_PREFIX = "PERMANENTLY LOCK "
BENCH_ENV = "BMS_CP2112_OTP_BENCH"
BENCH_PHRASE = "SACRIFICIAL-ADAPTER-BENCH-TEST"
PHYSICAL_WRITES_ENABLED = False      # switch on only in a release after bench validation (docs/v1.9-status.md)


class LockRefused(rc.Refused):
    pass


def writes_allowed(env=None):
    env = os.environ if env is None else env
    return PHYSICAL_WRITES_ENABLED or env.get(BENCH_ENV) == BENCH_PHRASE


def mask_for(fields):
    fields = list(fields)
    unknown = [f for f in fields if f not in FIELDS]
    if unknown:
        raise LockRefused("Unknown field(s): %s" % ", ".join(unknown))
    if not fields:
        raise LockRefused("Select at least one field to lock; none is preselected.")
    m = 0
    for f in fields:
        m |= 1 << FIELDS.index(f)
    return m


def new_value(current, fields):
    """Only clears the selected bits; bits already cleared stay cleared."""
    return current & ~mask_for(fields) & 0xFF


def confirmation_phrase(usb_id, fields):
    return CONFIRM_PREFIX + usb_id + " " + "+".join(f.upper().replace(" ", "_") for f in fields)


def identity(session):
    """(usb_id, serial, revision, raw 0x20, raw 0x21) read from the device now."""
    v = session.identify()
    lock = session._get(LOCK_REPORT, 2)
    usb = session._get(USB_CONFIG_REPORT, 10)
    return {"usb_id": v["usb_id"], "serial": session.candidate.get("serial", ""), "revision": v["revision"],
            "lock": lock[1], "usb_config": bytes(usb[:10]).hex()}


class LockWorkflow:
    """One adapter, one lock attempt. Steps: prepare() -> plan() -> execute()."""

    def __init__(self, session, backup_dir, env=None):
        self.s, self.backup_dir, self.env = session, Path(backup_dir), env
        self.before = None
        self.backup_path = None
        self.planned = None

    def prepare(self):
        """Validate, read identity twice, check support, save the local backup. Sends nothing."""
        first = identity(self.s)
        second = identity(self.s)
        if first != second:
            raise LockRefused("Identity changed between two reads; check the connection. Nothing was written.")
        if first["revision"] not in SUPPORTED_REVISIONS:
            raise LockRefused("Revision %d is not a supported CP2112 revision for locking." % first["revision"])
        self.before = first
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        name = "cp2112-%s-otp-backup-%s.json" % (first["usb_id"].replace(":", ""), stamp)
        record = dict(first, taken_at=stamp, decoded_lock=rc.decode_lock([0x20, first["lock"]]),
                      decoded_usb=rc.decode_usb_config(list(bytes.fromhex(first["usb_config"]))))
        record["sha256"] = hashlib.sha256(json.dumps(first, sort_keys=True).encode()).hexdigest()
        self.backup_path = rc.save_json(record, self.backup_dir / name)
        return record

    def plan(self, fields):
        if self.before is None or self.backup_path is None or not Path(self.backup_path).is_file():
            raise LockRefused("Take the local backup first.")
        fields = list(fields)
        target = new_value(self.before["lock"], fields)
        already = [f for f in fields if not self.before["lock"] >> FIELDS.index(f) & 1]
        if target == self.before["lock"]:
            raise LockRefused("The selected fields are already locked; nothing to write.")
        self.planned = {"fields": fields, "current": self.before["lock"], "target": target,
                        "already_locked": already,
                        "phrase": confirmation_phrase(self.before["usb_id"], fields)}
        return dict(self.planned)

    def execute(self, typed, settle=None):
        """One write of report 0x20, no retry. Returns {"result": locked|unknown|failed, ...}."""
        p = self.planned
        if not p:
            raise LockRefused("Plan the lock first.")
        if typed != p["phrase"]:
            raise LockRefused("The confirmation text does not match; nothing was written.")
        if not writes_allowed(self.env):
            raise LockRefused("Physical OTP writes are disabled in this build until the workflow is validated on a "
                              "sacrificial adapter. Nothing was written.")
        now = identity(self.s)
        if now != self.before:
            raise LockRefused("The adapter's identity or lock byte changed since the backup; nothing was written.")
        try:
            self.s.dev.send_feature_report([LOCK_REPORT, p["target"]])     # the only OTP write in the application
            sent = True
        except Exception as exc:                                          # noqa: BLE001 - outcome unknown, no retry
            sent, error = False, str(exc)
        out = {"planned": p, "backup": str(self.backup_path)}
        try:
            self.s.close()
            if settle:
                settle()
            self.s.open()
            after = identity(self.s)
        except Exception as exc:                                          # noqa: BLE001
            return dict(out, result="unknown", detail="Could not read the adapter back after the write (%s). "
                        "Treat the lock state as UNKNOWN; do not retry." % exc)
        out["after"] = after
        if after["usb_config"] != self.before["usb_config"]:
            return dict(out, result="unknown", detail="USB configuration reads differently after the write; stop and "
                                                      "compare with the backup.")
        if after["lock"] == p["target"]:
            return dict(out, result="locked", detail="Lock byte reads back as 0x%02X as planned; adapter re-validated."
                        % after["lock"], sent=sent)
        if after["lock"] == p["current"] and not sent:
            return dict(out, result="failed", detail="The write was not accepted (%s); lock byte unchanged." % error)
        return dict(out, result="unknown", detail="Lock byte reads 0x%02X, expected 0x%02X. Treat as UNKNOWN; do not "
                                                  "retry." % (after["lock"], p["target"]))
