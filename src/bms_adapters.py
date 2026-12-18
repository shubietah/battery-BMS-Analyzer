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
    ("diy", "DIY bridge (Arduino / ESP32)"),
    ("usbiss", "Devantech USB-ISS"),
    ("ev2400", "TI EV2300 / EV2400 (Windows, BQ80xRW)"),
]

# TI bq40z50-family DAStatus1 block: per-cell voltages are the first words of MAC 0x0071 (TI SLUUBC1).
DASTATUS1 = 0x0071


class SimAdapter:
    """A simulated SBS pack for demos and the logic tests. No hardware, no drivers."""
    name = "simulated pack (no hardware)"
    DEMO = {0x08: 2982, 0x09: 15950, 0x0A: 0, 0x0B: 0, 0x0D: 78, 0x0E: 76,
            0x0F: 3100, 0x10: 4000, 0x16: 0x00C0, 0x17: 42, 0x18: 4000, 0x19: 14400}
    CELLS = [3990, 3985, 3992, 3983]   # mV, 4S

    def __init__(self):
        self.writes = []
        self._mac = {0x0051: 0x0000, 0x0053: 0x0400, 0x0054: 0x0300}  # Safety clear; PF fuse bit; SEALED

    def probe(self):
        return {"adapter": self.name, "detail": "4S simulated pack, 15.95 V"}

    def read_word(self, k):
        return self.DEMO.get(k, 0)

    def read_mac_block(self, sub):
        self.write_mac_word(sub)
        return self._mac.get(sub, 0)

    def read_cells(self):
        return list(self.CELLS)

    def write_mac_word(self, word):
        self.writes.append(word)
        if word == 0x0029:
            self._mac[0x0053] = 0x0000            # PF Data Reset clears the flags
        if word == 0x0030:
            self._mac[0x0054] = 0x0300            # Seal -> SEALED
        elif word == 0xFFFF:
            self._mac[0x0054] = 0x0100            # full-access default -> FULL ACCESS
        elif word not in (0x0029, 0x0041, 0x0051, 0x0053, 0x0054, 0x0071):
            self._mac[0x0054] = 0x0200            # a key word -> UNSEALED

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
    raise NotImplementedError(
        "per-cell voltages need a DAStatus1 (MAC 0x0071) block read; the word drivers do not implement "
        "block reads yet. Read pack voltage/current/temperature now, or use TI bqStudio for per-cell until "
        "a block-capable driver is bench-verified.")
