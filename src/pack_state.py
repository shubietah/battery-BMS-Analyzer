"""Independent battery status: lock, gauge security, permanent failure, charge/discharge path and communication.

Each state is kept separately with the evidence that set it. Rules (issue #71):
  * "Sealed" is a gauge security mode. It never implies "locked", and "unsealed" never implies "unlocked".
  * Permanent failure is "clear" only after a register that reports it was actually read as zero.
  * A reading that was not taken, or that this controller cannot report, stays UNKNOWN.
  * Disconnecting, or a different pack serial, clears every state back to NOT CONNECTED / UNKNOWN.
"""
import time

import bms_core as core

UNKNOWN, NOT_CONNECTED = "UNKNOWN", "NOT CONNECTED"
LOCK_STATES = ("LOCKED", "UNLOCKED", UNKNOWN, NOT_CONNECTED)
SECURITY_STATES = ("SEALED", "UNSEALED", "FULL ACCESS", UNKNOWN, NOT_CONNECTED)
PF_STATES = ("ACTIVE", "CLEAR", UNKNOWN, NOT_CONNECTED)
PATH_STATES = ("BLOCKED", "ALLOWED", UNKNOWN, NOT_CONNECTED)
COMM_STATES = ("NOT CONNECTED", "CONNECTED", "SIMULATED", "SBS OK", "NO ANSWER", "ERROR")


class PackState:
    KEYS = ("lock", "security", "pf", "path", "comm")

    def __init__(self):
        self.listeners = []
        self.reset(connected=False)

    # ---- bookkeeping ----
    def reset(self, connected=False):
        base = UNKNOWN if connected else NOT_CONNECTED
        self.values = {k: base for k in ("lock", "security", "pf", "path")}
        self.values["comm"] = "CONNECTED" if connected else NOT_CONNECTED
        self.evidence = {k: "" for k in self.KEYS}
        self.when = {k: None for k in self.KEYS}
        self.serial = None
        self._notify()

    def subscribe(self, fn):
        self.listeners.append(fn)
        fn(self)

    def _notify(self):
        for fn in list(getattr(self, "listeners", ())):
            try:
                fn(self)
            except Exception:  # noqa: BLE001  a broken view must not stop a read
                pass

    def set(self, key, value, evidence):
        allowed = {"lock": LOCK_STATES, "security": SECURITY_STATES, "pf": PF_STATES, "path": PATH_STATES,
                   "comm": COMM_STATES}[key]
        if value not in allowed:
            raise ValueError("%s is not a %s state" % (value, key))
        self.values[key], self.evidence[key], self.when[key] = value, evidence, time.time()
        self._notify()

    def get(self, key):
        return self.values[key]

    def snapshot(self):
        return {k: {"state": self.values[k], "evidence": self.evidence[k], "time": self.when[k]} for k in self.KEYS}

    # ---- evidence ----
    def pack_serial(self, serial):
        """A different pack answered: forget states that belonged to the previous one."""
        if serial and self.serial and serial != self.serial:
            comm = self.values["comm"]
            self.reset(connected=True)
            self.values["comm"] = comm
        self.serial = serial or self.serial

    def from_security_read(self, mode, chip, op=None):
        """Result of a documented gauge security read (e.g. TI OperationStatus SEC bits)."""
        mode = (mode or "").upper()
        if mode in ("SEALED", "UNSEALED", "FULL ACCESS"):
            self.set("security", mode, "%s OperationStatus SEC bits" % chip)
        else:
            self.set("security", UNKNOWN, "%s security bits not decoded (%s)" % (chip, mode or "no answer"))
        if op is not None:
            self.from_operation_status(op, chip)

    def from_operation_status(self, op, chip):
        """TI bq-family OperationStatus: PF bit 12, XDSG bit 13, XCHG bit 14 (bms_core.OP_*)."""
        src = "%s OperationStatus 0x%08X" % (chip, op)
        xchg, xdsg, pf = bool(op & core.OP_XCHG), bool(op & core.OP_XDSG), bool(op & core.OP_PF)
        if xchg or xdsg:
            self.set("path", "BLOCKED", src + (" XCHG" if xchg else "") + (" XDSG" if xdsg else ""))
        else:
            self.set("path", "ALLOWED", src + " XCHG and XDSG clear")
        if pf:
            self.set("pf", "ACTIVE", src + " PF mode bit set")
        self._derive_lock(src)

    def from_pf_status(self, pf_status, chip):
        """PFStatus (TI MAC 0x0053) read: zero is the only evidence for CLEAR."""
        if pf_status is None:
            return
        src = "%s PFStatus 0x%08X" % (chip, pf_status)
        self.set("pf", "ACTIVE" if pf_status else "CLEAR", src)
        self._derive_lock(src)

    def from_service_readback(self, result, chip):
        """A service read-back dict from manual_service / bms_service (mode, pf, op)."""
        self.from_security_read(result.get("mode"), chip, result.get("op"))
        self.from_pf_status(result.get("pf"), chip)

    def from_profile(self, lock=None, pf=None, evidence=""):
        """Dedicated profile readers (Makita, Dyson, smart BMS) report their own documented lock / fault flags."""
        if lock in ("LOCKED", "UNLOCKED"):
            self.set("lock", lock, evidence)
        if pf in ("ACTIVE", "CLEAR"):
            self.set("pf", pf, evidence)

    def _derive_lock(self, src):
        """Battery lock = the pack refuses service: permanent failure active, or charge AND discharge disabled.
        UNLOCKED needs both a clear PF read and an enabled charge/discharge path. Security mode is never used."""
        pf, path = self.values["pf"], self.values["path"]
        if pf == "ACTIVE":
            self.set_quiet("lock", "LOCKED", "permanent failure active (" + self.evidence["pf"] + ")")
        elif path == "BLOCKED" and "XCHG" in self.evidence["path"] and "XDSG" in self.evidence["path"]:
            self.set_quiet("lock", "LOCKED", "charge and discharge disabled (" + self.evidence["path"] + ")")
        elif pf == "CLEAR" and path == "ALLOWED":
            self.set_quiet("lock", "UNLOCKED", "PF clear and charge/discharge enabled")
        self._notify()

    def set_quiet(self, key, value, evidence):
        self.values[key], self.evidence[key], self.when[key] = value, evidence, time.time()

    # ---- communication ----
    def connected(self, simulated):
        self.reset(connected=True)
        self.set("comm", "SIMULATED" if simulated else "CONNECTED", "adapter opened")

    def disconnected(self):
        self.reset(connected=False)

    def sbs_answer(self, ok_count, total, simulated=False):
        if self.values["comm"] == NOT_CONNECTED:
            return
        if ok_count:
            self.set("comm", "SIMULATED" if simulated else "SBS OK", "%d of %d SBS registers answered" % (ok_count, total))
        else:
            self.set("comm", "NO ANSWER", "no SBS register answered")
