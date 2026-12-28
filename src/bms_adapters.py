"""Shubietah BMS Workbench — adapter layer.

The real hardware drivers (CP2112, USB-ISS, DIY Arduino/ESP32 bridge, TI EV2300/EV2400) live in the
vendored module hw_adapters.py, which mirrors the Shubietah Firmware Studio drivers
(tools/fwstudio/helper/fwstudio_adapters.py). Keeping a copy here makes this project self-contained so it can
live in its own repo (shubietah/battery-BMS-Analyzer). Here we add:
  * a simulated adapter (no hardware) so the logic can be exercised and the app demoed, and
  * a per-cell block read (DAStatus1, MAC 0x0071) which the simple word drivers do not implement — it is
    marked needs-hardware until a block-capable driver is bench-verified.

Every driver writes ONLY to ManufacturerAccess (SMBus command 0x00); see fwstudio_adapters for the surface.
"""
import os

ADAPTERS = [
    ("sim", "Simulated pack (no hardware)"),
    ("cp2112", "Silicon Labs CP2112 (USB-HID to SMBus)"),
    ("mcp2221", "Microchip MCP2221(A) (SBS read-only)"),
    ("diy", "DIY bridge (Arduino / ESP32)"),
    ("usbiss", "Devantech USB-ISS"),
    ("ev2400", "TI EV2300 / EV2400 (Windows, BQ80xRW)"),
]

# TI bq40z50-family DAStatus1 block: per-cell voltages are the first words of MAC 0x0071 (TI SLUUBC1).
DASTATUS1 = 0x0071


class SimAdapter:
    """A simulated SBS pack for demos and the logic tests. No hardware, no drivers."""
    name = "simulated pack (no hardware)"
    DEMO = {0x00: 0, 0x01: 400, 0x02: 10, 0x03: 0x0080, 0x04: 1200, 0x05: 216, 0x06: 0xFFFF, 0x07: 1,
            0x08: 2982, 0x09: 15950, 0x0A: 0, 0x0B: 0, 0x0C: 2, 0x0D: 78, 0x0E: 76,
            0x0F: 3100, 0x10: 4000, 0x11: 0xFFFF, 0x12: 0xFFFF, 0x13: 0xFFFF, 0x14: 1540, 0x15: 16800,
            0x16: 0x00C0, 0x17: 42, 0x18: 4000, 0x19: 14400, 0x1A: 0x0021,
            0x1B: (41 << 9) | (8 << 5) | 3, 0x1C: 2037,        # 3-Aug-2021
            0x3C: 3983, 0x3D: 3992, 0x3E: 3985, 0x3F: 3990}
    BLOCKS = {0x20: b"SIMMAKER", 0x21: b"SIM-4S1P", 0x22: b"LION",
              0x23: bytes.fromhex("5517DC060000F40F")}
    CELLS = [3990, 3985, 3992, 3983]   # mV, 4S

    # Simulator-only demo key for the SHA-1/HMAC handshake (bq30z554-R1 style). NOT a real pack key.
    DEMO_HMAC_KEY = b"SIMULATOR-ONLY!!"

    def __init__(self, swapped=False, hmac=False):
        """swapped: emit the bq30z554/bq78z100 security code order (0,1 Unsealed, 1,0 Full Access).
        hmac: unseal/full access only through the 0x0031/0x0032 challenge with DEMO_HMAC_KEY."""
        self.writes = []
        self._mac = {0x0051: 0x0000, 0x0053: 0x0400, 0x0054: 0x0300}  # Safety clear; R4 PF capacity degradation; SEALED
        self._unsealed = 0x0100 if swapped else 0x0200
        self._full = 0x0200 if swapped else 0x0100
        self.hmac = hmac
        self._challenge = None
        self._last = 0

    def probe(self):
        return {"adapter": self.name, "detail": "4S simulated pack, 15.95 V"}

    def read_word(self, k):
        return self.DEMO.get(k, 0)

    def read_block(self, k):
        if k not in self.BLOCKS:
            raise RuntimeError("block 0x%02X not supported" % k)
        return self.BLOCKS[k]

    def read_mac_block(self, sub):
        self.write_mac_word(sub)
        return self._mac.get(sub, 0)

    def read_cells(self):
        return list(self.CELLS)

    def read_df_block(self, address):
        """Simulated data flash (0x4000-0x5FFF): readable only when unsealed, like a real gauge."""
        if not 0x4000 <= address <= 0x5FFF or address % 32:
            raise ValueError("Data flash address outside 0x4000-0x5FFF")
        if self._mac[0x0054] & 0x0300 == 0x0300:
            raise IOError("Data flash count or address echo mismatch (sealed gauge?)")
        return bytes((address + i * 7) & 0xFF for i in range(32))

    def write_mac_word(self, word):
        self.writes.append(word)
        self._last = word
        sec = self._mac[0x0054] & 0x0300
        if word == 0x0029:
            if sec == self._full:
                self._mac[0x0053] = 0x0000        # PF Data Reset needs FULL ACCESS (simulated)
        elif word in (0x0041, 0x0012):
            self._mac[0x0054] = 0x0300            # Device Reset: a sealed gauge comes back SEALED
        elif word == 0x0030:
            self._mac[0x0054] = 0x0300            # Seal -> SEALED
        elif self.hmac:
            if word in (0x0031, 0x0032):
                import os as _os
                self._challenge = (word, _os.urandom(20))
        elif word == 0xFFFF:
            self._mac[0x0054] = self._full        # full-access default -> FULL ACCESS
        elif word not in (0x0051, 0x0053, 0x0054, 0x0071, 0x0076):
            self._mac[0x0054] = self._unsealed    # a key word -> UNSEALED

    # ---- SHA-1/HMAC challenge on ManufacturerInput 0x2F (simulated) ----
    def read_input_block(self):
        if not self._challenge:
            raise RuntimeError("no challenge pending")
        return self._challenge[1]

    def write_input_block(self, data):
        import bms_core
        self.writes.append("0x2F block")
        sub, m = self._challenge or (None, None)
        self._challenge = None
        if sub and bytes(data) == bms_core.hmac_bq30z(self.DEMO_HMAC_KEY, m):
            self._mac[0x0054] = self._unsealed if sub == 0x0031 else self._full
        else:
            self._mac[0x0054] = 0x0000            # wrong answer: SEC 0,0 until reset

    # ---- I2C gauge at 0x55 (AltManufacturerAccess 0x3E) (simulated) ----
    def i2c_write_altmac(self, word):
        self.write_mac_word(word)

    def i2c_read(self, reg, n):
        if reg != 0x3E or n != 36:
            return bytes(n)
        sub = self._last
        data = (self._mac.get(sub, 0)).to_bytes(4, "little")
        body = sub.to_bytes(2, "little") + data
        frame = bytearray(36)
        frame[0:len(body)] = body
        frame[34] = 0xFF - (sum(body) & 0xFF)
        frame[35] = len(data) + 4
        return bytes(frame)

    def close(self):
        pass


def open_adapter(kind):
    """Open an adapter by kind. 'sim' (or FWSTUDIO_BMS_FAKE) returns the simulator; the rest defer to the
    shared Firmware Studio drivers, which are copied next to this file in the packaged build."""
    if kind == "sim" or os.environ.get("FWSTUDIO_BMS_FAKE"):
        return SimAdapter()
    import hw_adapters as fa              # vendored drivers, bundled with the app
    if kind == "cp2112":
        return fa.CP2112Adapter()
    if kind == "mcp2221":
        from mcp2221a import MCP2221Adapter
        return MCP2221Adapter()
    if kind == "usbiss":
        return fa.UsbIssAdapter(os.environ.get("FWSTUDIO_USBISS_PORT", ""))
    if kind == "diy":
        return fa.DiyBridgeAdapter(os.environ.get("FWSTUDIO_DIY_PORT", ""))
    if kind in ("ev2400", "ev2300"):
        return fa.EV2400Adapter()
    raise ValueError("unknown adapter: %s" % kind)


def read_cells(adapter):
    """Per-cell voltages. The simulator provides them; the simple word drivers do not implement the
    DAStatus1 block read yet, so this raises a clear needs-hardware message for real adapters."""
    if hasattr(adapter, "read_cells"):
        return adapter.read_cells()
    # manufacturer-specific but widely used cell registers: Cell1..Cell4 = 0x3F..0x3C (plain word reads)
    cells = []
    for k in (0x3F, 0x3E, 0x3D, 0x3C):
        try:
            v = adapter.read_word(k)
        except Exception:  # noqa: BLE001
            v = 0
        if v not in (0, 0xFFFF):
            cells.append(v)
    if len(cells) >= 2:
        return cells
    raise NotImplementedError(
        "this gauge does not answer the common cell-voltage registers (0x3C-0x3F). Read pack voltage now, or "
        "use the maker's tool for per-cell values; DAStatus1 (MAC 0x0071) block reads are not implemented yet.")
