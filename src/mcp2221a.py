"""Experimental MCP2221(A) read-only SBS transport (Microchip DS20005565E).
No flash, GPIO configuration, arbitrary addresses or pack service writes.
"""
import time
import threading

USB_ID = (0x04D8, 0x00DD)
ERROR_STATES = {0x12, 0x23, 0x25, 0x44, 0x52, 0x62}


def enumerate_mcp2221(hid_module=None):
    if hid_module is None:
        import hid as hid_module
    return [r for r in hid_module.enumerate(*USB_ID)
            if (r.get("vendor_id"), r.get("product_id")) == USB_ID
            and (not r.get("usage_page") or r["usage_page"] >= 0xff00)
            and r.get("path")]


class MCP2221Adapter:
    name = "Microchip MCP2221(A) USB-HID (experimental read-only)"
    read_only = True

    def __init__(self):
        import hid
        found = enumerate_mcp2221(hid)
        if len(found) != 1:
            raise RuntimeError("Connect exactly one MCP2221(A); found %d" % len(found))
        self.dev = hid.device()
        self.lock = threading.RLock()
        self.failed = False
        try:
            self.dev.open_path(found[0]["path"])
            self._cancel()
            # Volatile divider: 12 MHz / (117 + 3) = 100 kHz.
            r = self._exchange([0x10, 0, 0, 0x20, 117])
            if r[1] != 0 or r[3] != 0x20 or r[8] != 0:
                raise RuntimeError("MCP2221 did not accept 100 kHz configuration")
        except Exception:
            self.close()
            raise

    def _exchange(self, command):
        # HIDAPI requires a leading zero for an unnumbered report.
        packet = bytes([0] + command + [0] * (64 - len(command)))
        if self.dev.write(packet) != len(packet):
            raise IOError("Incomplete MCP2221 HID write")
        r = bytes(self.dev.read(64, 200))
        if len(r) != 64 or r[0] != command[0]:
            raise IOError("MCP2221 timeout or unexpected HID response")
        return r

    def _status(self):
        r = self._exchange([0x10])
        if r[1] != 0 or r[8] in ERROR_STATES or r[20] & 0x40:
            raise IOError("MCP2221 bus error (state 0x%02X)" % r[8])
        return r[8]

    def _wait_state(self, state):
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            if self._status() == state:
                return
            time.sleep(0.005)
        raise TimeoutError("MCP2221 bus did not reach state 0x%02X" % state)

    def _cancel(self):
        # Discard any stale input left by a timed-out transaction.
        for _ in range(4):
            if not self.dev.read(64, 10):
                break
        r = self._exchange([0x10, 0, 0x10])
        if r[1] != 0 or r[2] not in (0x10, 0x11):
            raise IOError("MCP2221 cancellation failed")
        self._wait_state(0)

    def _read_fixed(self, k, size):
        if type(k) is not int or not 0 <= k <= 255 or not 1 <= size <= 33:
            raise ValueError("Invalid SBS request")
        with self.lock:
            if self.failed:
                raise IOError("MCP2221 recovery failed; disconnect and reconnect")
            try:
                r = self._exchange([0x94, 1, 0, 0x16, k])
                if r[1] != 0:
                    raise IOError("MCP2221 command phase rejected")
                self._wait_state(0x45)  # write finished, bus held for repeated START
                r = self._exchange([0x93, size, 0, 0x17])
                if r[1] != 0:
                    raise IOError("MCP2221 repeated START rejected")
                end = time.monotonic() + 0.6
                while time.monotonic() < end:
                    r = self._exchange([0x40])
                    if r[1] != 0 or r[2] in ERROR_STATES or r[3] > 60:
                        raise IOError("MCP2221 read error")
                    if r[3]:
                        if r[2] != 0x55 or r[3] != size:
                            raise IOError("MCP2221 incomplete I2C response")
                        self._wait_state(0)
                        return r[4:4+size]
                    time.sleep(0.005)
                raise TimeoutError("MCP2221 no read data")
            except Exception:
                try:
                    self._cancel()
                except Exception:
                    self.failed = True
                raise

    def read_word(self, k):
        # Only standard SBS and existing cell-map word commands.
        if k not in (*range(0x00, 0x20), *range(0x3c, 0x40)):
            raise ValueError("MCP2221 word command not supported")
        return int.from_bytes(self._read_fixed(k, 2), "little")

    def read_block(self, k):
        if k not in (0x20, 0x21, 0x22, 0x23):
            raise ValueError("MCP2221 supports SBS identity blocks only")
        with self.lock:
            n = self._read_fixed(k, 1)[0]
            if not 1 <= n <= 32:
                raise IOError("Invalid SBS block count")
            data = self._read_fixed(k, n + 1)
            if data[0] != n:
                raise IOError("SBS block count changed")
            return data[1:]

    def read_mac_block(self, sub):
        raise RuntimeError("MCP2221 manufacturer-specific status not verified; SBS only")

    def write_mac_word(self, word):
        raise RuntimeError("MCP2221 is read-only; service writes are unavailable")

    def probe(self):
        if self.failed:
            raise RuntimeError("MCP2221 session unavailable; reconnect adapter")
        return {"adapter": self.name, "detail": "04D8:00DD, 100 kHz, SBS read-only"}

    def close(self):
        with self.lock:
            if self.dev is not None:
                try:
                    self.dev.close()
                finally:
                    self.dev = None
                    self.failed = True
