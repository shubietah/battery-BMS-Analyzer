"""Transport wrappers so one service flow drives every documented TI gauge.

* SMBus gauges (address 0x0B): ManufacturerAccess 0x00, used as-is.
* I2C gauges (address 0x55: bq28z610, bq78z100): AltManufacturerAccess 0x3E (TI SLUUA65E 12.1.28-12.2,
  SLUUB63A). A subcommand is written to 0x3E as a little-endian word; the answer is read back as one block
  from 0x3E to 0x61: 2 command bytes, up to 32 data bytes (0x40-0x5F), checksum (0x60), length (0x61).
  The length counts command + checksum + length + data; the checksum is 0xFF minus the low byte of the sum
  of the command and data bytes.
"""
import time

ALT_READ = 36


class AltMacGauge:
    """Presents an I2C AltManufacturerAccess gauge with the same surface as an SMBus adapter."""

    def __init__(self, adapter):
        for need in ("i2c_write_altmac", "i2c_read"):
            if not hasattr(adapter, need):
                raise RuntimeError("This adapter cannot reach I2C gauges at 0x55. Use the DIY bridge (firmware v4) or CP2112.")
        self.a = adapter
        self.name = getattr(adapter, "name", "adapter") + " (I2C 0x55)"

    def write_mac_word(self, word):
        self.a.i2c_write_altmac(word & 0xFFFF)

    def read_mac_block(self, sub):
        if sub not in (0x51, 0x53, 0x54, 0x0051, 0x0053, 0x0054):
            raise RuntimeError("only status subcommands are read here")
        self.a.i2c_write_altmac(sub)
        time.sleep(0.05)
        return parse_alt_frame(self.a.i2c_read(0x3E, ALT_READ), sub)

    def read_word(self, k):
        raise RuntimeError("standard reads of I2C gauges are not wired here")

    def close(self):
        self.a.close()


def parse_alt_frame(raw, sub):
    """Validate a 0x3E..0x61 block and return the first four data bytes as a little-endian int."""
    if len(raw) != ALT_READ:
        raise RuntimeError("short AltManufacturerAccess read")
    if int.from_bytes(raw[0:2], "little") != sub:
        raise RuntimeError("gauge answered for another subcommand")
    length = raw[35]
    n = length - 4
    if not 4 <= n <= 32:
        raise RuntimeError("invalid MACDataLength %d" % length)
    if raw[34] != 0xFF - (sum(raw[0:2 + n]) & 0xFF):
        raise RuntimeError("MACData checksum mismatch")
    return int.from_bytes(raw[2:6], "little")


def gauge_for(adapter, chip_entry):
    """Return the object the service flow should talk to for this chip."""
    if chip_entry.get("transport") == "i2c_altmac":
        return AltMacGauge(adapter)
    return adapter
