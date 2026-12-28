"""Firmware Studio helper — battery adapter drivers (EXPERIMENTAL, not bench-verified from this build).

Each adapter exposes the same small surface the helper uses:
    probe() -> {"adapter": str, "detail": str}     # identify only, no pack commands
    read_word(k) -> int                            # SBS read word (command k), read only
    read_mac_block(sub) -> int                     # ManufacturerAccess subcommand read (SafetyStatus/PFStatus)
    write_mac_word(word) -> None                   # SMBus write word to ManufacturerAccess (command 0x00) ONLY
    close()

The helper never calls anything else, and write_mac_word writes only to command 0x00. These drivers import
their transport lazily so the helper runs on any machine without them; a missing dependency surfaces to the
page as a clear message. Nothing here has been verified against a real adapter in this environment.
"""
SBS_ADDR_7BIT = 0x0B          # SBS target
SBS_WRITE = SBS_ADDR_7BIT << 1        # 0x16
SBS_READ = (SBS_ADDR_7BIT << 1) | 1   # 0x17
MAC = 0x00                     # ManufacturerAccess command
CP2112_USB_IDS = ((0x10C4, 0xEA90), (0x89C4, 0x001D), (0x45EB, 0x1451))


def parse_cp2112_id(value):
    """An explicitly selected VID:PID, never a wildcard."""
    import re
    if not re.fullmatch(r"[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}", value.strip()):
        raise ValueError("Enter a CP2112 USB ID as four hex digits:four hex digits")
    vid, pid = (int(x, 16) for x in value.strip().split(":"))
    if vid == 0 or pid == 0:
        raise ValueError("USB wildcard IDs are not allowed")
    return vid, pid


def _vendor_hid(item):
    # Some legacy Windows HID enumeration omits the usage page. Never
    # automatically open ordinary keyboard/mouse or consumer-control usages.
    page = item.get("usage_page") or 0
    return page == 0 or 0xFF00 <= page <= 0xFFFF


def enumerate_cp2112(hid_module=None, usb_id=None):
    """List candidate devices without sending any HID commands.
    Unknown IDs require a CP2112 product descriptor or explicit VID:PID.
    """
    if hid_module is None:
        import hid as hid_module
    if usb_id is not None:
        vid, pid = usb_id
        if not (0 < vid <= 65535 and 0 < pid <= 65535):
            raise ValueError("USB wildcard IDs are not allowed")
        return [item for item in hid_module.enumerate(vid, pid)
                if item.get("vendor_id") == vid and item.get("product_id") == pid
                and _vendor_hid(item)]
    known = [item for vid, pid in CP2112_USB_IDS
             for item in hid_module.enumerate(vid, pid)]
    if known:
        return known
    return [item for item in hid_module.enumerate(0, 0)
            if _vendor_hid(item) and "CP2112" in str(item.get("product_string") or "").upper()]


class _Base:
    def read_block(self, k):
        raise RuntimeError("This adapter does not support SMBus block reads")

    def read_identity_block(self, sub):
        import time
        if sub not in (1, 2) or isinstance(self, (CP2112Adapter, UsbIssAdapter)):
            raise RuntimeError("Variable-length identification requires a block-capable adapter")
        self.write_mac_word(sub)
        time.sleep(0.05)
        data = self.read_block(0x23)
        if not (len(data) == 2 if sub == 1 else 4 <= len(data) <= 32):
            raise RuntimeError("Invalid identity block length")
        return data

    def _status_payload(self):
        return self.read_block(0x23)

    def read_mac_block(self, sub):
        if sub not in (0x51, 0x53, 0x54):
            raise RuntimeError("Variable-length device identity needs the vendor tool")
        if isinstance(self, UsbIssAdapter):
            raise RuntimeError("USB-ISS has no verified block transport")
        import time
        self.write_mac_word(sub)
        time.sleep(0.05)
        data = self._status_payload()
        if len(data) != 4 or data == b"\xff" * 4:
            raise RuntimeError("Invalid manufacturer response. Expected four status bytes.")
        return int.from_bytes(data, "little")


class CP2112Adapter(_Base):
    """Silicon Labs CP2112 USB-HID-to-SMBus bridge (AN495). Needs the `hid` (hidapi) package."""
    name = "Silicon Labs CP2112 (WebHID in the page is the tested path)"

    def __init__(self, usb_id=None):
        import hid  # raises ImportError if hidapi is absent
        self.hid = hid
        found = enumerate_cp2112(hid, usb_id)
        if len(found) != 1:
            raise RuntimeError("Connect exactly one CP2112 or enter its exact VID:PID in Device / port. Disconnect identical adapters.")
        item = found[0]
        self.usb_id = (item["vendor_id"], item["product_id"])
        self.dev = hid.device()
        try:
            self.dev.open_path(item["path"])
            custom = self.usb_id not in CP2112_USB_IDS
            # Unknown IDs must return the expected report headers themselves.
            part = list(self.dev.get_feature_report(0x05,64)) if custom else self._feature(0x05)
            if len(part) < 3 or part[0] != 0x05 or part[1] != 12:
                raise RuntimeError("Unexpected HID part number (not a CP2112)")
            self.rev = part[2]
            cfg = list(self.dev.get_feature_report(0x06,64)) if custom else self._feature(0x06)
            if len(cfg) < (14 if custom else 7) or cfg[0] != 0x06:
                raise RuntimeError("Incomplete CP2112 configuration")
            self.hz = (cfg[1] << 24) | (cfg[2] << 16) | (cfg[3] << 8) | cfg[4]
            self.own_address = cfg[5] >> 1
            self.auto = cfg[6]
            if not self.hz or self.hz > 100000 or self.auto > 1 or (cfg[5] & 0xFE) == SBS_WRITE:
                raise RuntimeError("Check CP2112 clock (<=100 kHz), auto-send or address conflict")
            # AN495 report 0x06 is volatile, not USB customization/OTP.
            # Cancel a previously abandoned transfer, then use bounded manual reads.
            self._cancel_transfer()
            settings = cfg[:6] + [0, 1, 244, 1, 244, 1, 0, 3]
            self.dev.send_feature_report(settings)
            actual = self._feature(0x06)
            if actual[:14] != settings:
                raise RuntimeError("CP2112 did not accept bounded SMBus settings")
            self.auto = 0
        except Exception:
            self.close()
            raise

    def _feature(self, rid):
        b = self.dev.get_feature_report(rid, 64)
        return list(b) if b and b[0] == rid else [rid] + list(b or [])

    def _cancel_transfer(self):
        """Cancel only an adapter transaction and discard old queued HID reports."""
        self.dev.write([0x17, 1] + [0] * 62)
        for _ in range(8):
            if not self.dev.read(64, 15):
                break

    def _recover_transfer(self):
        try:
            self._cancel_transfer()
        except Exception:
            pass  # Preserve the original error; never repeat a write.

    def _wait_status(self, size=None):
        import time
        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline:
            self.dev.write([0x15, 1] + [0] * 62)
            r = self.dev.read(64, 100)
            if not r:
                continue
            if len(r) < 7 or r[0] != 0x16:
                raise RuntimeError("Unexpected CP2112 transfer-status report")
            if r[2] & 0xC0:
                raise RuntimeError("SDA or SCL held low")
            if r[1] == 1:
                time.sleep(0.01)
                continue
            if r[1] != 2:
                raise RuntimeError("CP2112 transfer failed: status %d/%d" % (r[1], r[2]))
            if size is not None and (r[5] << 8 | r[6]) != size:
                raise RuntimeError("CP2112 received unexpected byte count")
            return
        raise RuntimeError("CP2112 bus busy or no response (transfer cancelled)")

    def _status(self):
        try:
            self._wait_status()
        except Exception:
            self._recover_transfer()
            raise

    def probe(self):
        return {"adapter": self.name, "detail": "%04X:%04X, part 12, rev %d, clock %d Hz" % (*self.usb_id, self.rev, self.hz)}

    def read_word(self, k):
        return int.from_bytes(self._read_fixed(k, 2), "little")

    def read_block(self, k):
        """Experimental two-pass read for standard SBS identity strings only.

        CP2112 requires a fixed read length. Probe the count, then repeat the
        command for exactly count+1 bytes. Reject inconsistent counts; some
        gauges do not tolerate the short count probe.
        """
        if k not in (0x20, 0x21, 0x22):
            raise RuntimeError("CP2112 variable block read limited to SBS identity strings")
        head = self._read_fixed(k, 1)
        if len(head) != 1 or not 1 <= head[0] <= 32:
            raise RuntimeError("Invalid SBS block count")
        n = head[0]
        data = self._read_fixed(k, n + 1)
        if len(data) != n + 1 or data[0] != n:
            raise RuntimeError("SBS block length changed between reads")
        return data[1:]

    def _status_payload(self):
        data = self._read_fixed(0x23, 5)
        if data[0] != 4:
            raise RuntimeError("Expected SMBus count 4")
        return data[1:]

    def _read_fixed(self, k, size):
        return self._address_read(SBS_WRITE, bytes([k]), size)

    def eeprom_chunk(self, address, pointer, length):
        if (type(address) is not int or not 0x50 <= address <= 0x57 or
                not isinstance(pointer, bytes) or len(pointer) not in (1, 2) or length != 32):
            raise ValueError("Invalid EEPROM read")
        if self.own_address == address:
            raise ValueError("CP2112 address conflict")
        return self._address_read(address << 1, pointer, length)

    def eeprom_byte(self, address, pointer, value):
        if (type(address) is not int or not 0x50 <= address <= 0x57 or address == self.own_address
                or not isinstance(pointer, bytes) or len(pointer) not in (1, 2)
                or type(value) is not int or not 0 <= value <= 255):
            raise ValueError("Invalid isolated EEPROM write")
        msg = [0x14, address << 1, len(pointer)+1, *pointer, value]
        if self.dev.write(msg + [0]*(64-len(msg))) != 64:
            raise IOError("Incomplete EEPROM transaction")
        self._status()

    def design_block(self, model):
        """Only the fixed design block is readable. No variable DF addresses or payloads."""
        import time
        start = {"BQ4050": 0x444D, "BQ78350-R1": 0x45CC}[model].to_bytes(2, "little")
        msg = [0x14, SBS_WRITE, 4, 0x44, 2, *start]
        if self.dev.write(msg + [0]*(64-len(msg))) != 64:
            raise IOError("Incomplete data flash selector")
        self._status()
        time.sleep(0.05)
        block = self._read_fixed(0x44, 35)
        if len(block) != 35 or block[0] != 34 or block[1:3] != start:
            raise IOError("Data flash count or address echo mismatch")
        return block[3:9]

    def read_df_block(self, address):
        """32 bytes of data flash at address (0x4000-0x5FFF, TRM DataFlashAccess) through ManufacturerBlockAccess
        0x44: the same selector write and 35-byte answer as design_block, for any block. Read only."""
        import time
        if type(address) is not int or not 0x4000 <= address <= 0x5FFF:
            raise ValueError("Data flash address outside 0x4000-0x5FFF")
        start = address.to_bytes(2, "little")
        msg = [0x14, SBS_WRITE, 4, 0x44, 2, *start]
        if self.dev.write(msg + [0]*(64-len(msg))) != 64:
            raise IOError("Incomplete data flash selector")
        self._status()
        time.sleep(0.05)
        block = self._read_fixed(0x44, 35)
        if len(block) != 35 or block[0] != 34 or block[1:3] != start:
            raise IOError("Data flash count or address echo mismatch (sealed gauge?)")
        return bytes(block[3:35])

    def _address_read(self, target, pointer, size):
        # AN495 manual flow: request, status, force response, read response.
        # A failed transaction must not poison the next register or Find battery.
        request = [0x11, target, 0, size, len(pointer), *pointer]
        try:
            self.dev.write(request + [0] * (64 - len(request)))
            self._wait_status(size)
            self.dev.write([0x12, 0, size] + [0] * 61)
            resp = self.dev.read(64, 200)
            if (not resp or len(resp) < size + 3 or resp[0] != 0x13
                    or resp[1] not in (0, 2) or resp[2] != size):
                raise RuntimeError("Invalid CP2112 data response")
            return bytes(resp[3:3 + size])
        except Exception:
            self._recover_transfer()
            raise

    def write_mac_word(self, word):
        self.dev.write([0x14, SBS_WRITE, 3, MAC, word & 0xFF, (word >> 8) & 0xFF] + [0] * 58)
        self._status()

    def write_input_block(self, data):
        """20-byte SMBus block write to ManufacturerInput 0x2F (cmd, count, data) — TI bq30z554 HMAC answer."""
        if len(data) != 20:
            raise ValueError("ManufacturerInput answer must be 20 bytes")
        self.dev.write([0x14, SBS_WRITE, 22, 0x2F, 20] + list(data) + [0] * 37)
        self._status()

    def read_input_block(self):
        data = self._read_fixed(0x2F, 21)
        if data[0] != 20:
            raise RuntimeError("ManufacturerInput count %d, expected 20" % data[0])
        return data[1:]

    def i2c_write_altmac(self, word):
        self.dev.write([0x14, 0xAA, 3, 0x3E, word & 0xFF, (word >> 8) & 0xFF] + [0] * 58)
        self._status()

    def i2c_read(self, reg, n):
        if not 1 <= n <= 36:
            raise ValueError("1-36 bytes")
        return self._address_read(0xAA, bytes([reg & 0x7F]), n)

    def close(self):
        try:
            self.dev.close()
        except Exception:
            pass


class UsbIssAdapter(_Base):
    """Devantech USB-ISS in I2C mode. Needs the `pyserial` package. Port like COM5 or /dev/ttyACM0."""
    name = "Devantech USB-ISS"

    def __init__(self, port):
        import serial  # pyserial
        if not port:
            raise RuntimeError("Set FWSTUDIO_USBISS_PORT to the adapter's serial port")
        self.ser = serial.Serial(port, 9600, timeout=1)

    def probe(self):
        self.ser.write(bytes([0x5A, 0x01]))      # ISS_VERSION
        r = self.ser.read(3)
        if len(r) != 3 or r[0] != 0x07:
            raise RuntimeError("USB-ISS did not identify")
        return {"adapter": self.name, "detail": "module %d, firmware %d, mode 0x%02X" % (r[0], r[1], r[2])}

    def read_word(self, k):
        self.ser.write(bytes([0x55, SBS_READ, k, 2]))  # I2C_AD1 read: addr, reg, 2 bytes
        r = self.ser.read(2)
        if len(r) != 2:
            raise RuntimeError("USB-ISS read 0x%02X failed" % k)
        return r[0] + 256 * r[1]

    def write_mac_word(self, word):
        self.ser.write(bytes([0x55, SBS_WRITE, MAC, 2, word & 0xFF, (word >> 8) & 0xFF]))
        r = self.ser.read(1)
        if len(r) != 1 or r[0] != 0x01:
            raise RuntimeError("USB-ISS write to MAC failed")

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


class DiyBridgeAdapter(_Base):
    """A DIY SMBus bridge: an Arduino Uno / ESP32 that bridges USB serial to the pack's SMBus (I2C at 7-bit
    address 0x0B). Needs `pyserial`. Port like COM5 or /dev/ttyACM0.

    INDEPENDENT IMPLEMENTATION. This host speaks a simple ASCII line protocol of our own design (below); it is
    NOT derived from and does not copy OpenBatteryInformation (OBI) or any GPL-3.0 code. The matching board
    firmware is the small reference sketch in tools/fwstudio/diy-bridge/ (our own, MIT). You may instead flash a
    board with OBI's tools; if you do, that firmware is GPL-3.0 and separate from this project — keep it off the
    site. The GPL boundary is: their code stays on the microcontroller, ours stays here, and the two only ever
    exchange these text lines over the wire.

    Protocol (115200 baud, newline-terminated, host -> board / board -> host):
        "V"            -> "V <id>"             identify
        "R <cmd:02X>"  -> "R <word:04X>"       SMBus read word from command <cmd> (read only)
        "B <cmd:02X>"  -> "B <hex bytes>"      SMBus block read (read only; firmware v3+, up to 32 bytes)
        "W <word:04X>" -> "K"                  SMBus write word to ManufacturerAccess (command 0x00) ONLY
        on any error the board replies "E <message>".
    write_mac_word only ever writes command 0x00; the board must reject a write to any other command.
    """
    name = "DIY SMBus bridge (Arduino/ESP32)"

    def __init__(self, port, transport=None):
        if transport is not None:
            self.ser = transport
        else:
            import serial  # pyserial
            if not port:
                raise RuntimeError("Set FWSTUDIO_DIY_PORT to the board's serial port")
            self.ser = serial.Serial(port, 115200, timeout=1)
            # opening the port resets Uno-class boards (DTR): wait for the bootloader to hand over, then drop
            # any boot noise so the first command is not garbled
            import time
            time.sleep(2.0)
            self.ser.reset_input_buffer()

    def _cmd(self, line):
        self.ser.write((line + "\n").encode("ascii"))
        return self.ser.readline().decode("ascii", "replace").strip()

    def probe(self):
        r = self._cmd("V")
        if not r.startswith("V"):
            raise RuntimeError("DIY bridge did not identify (got %r)" % r)
        return {"adapter": self.name, "detail": r[1:].strip() or "ready"}

    def read_word(self, k):
        r = self._cmd("R %02X" % (k & 0xFF))
        if not r.startswith("R "):
            raise RuntimeError("DIY bridge read 0x%02X failed: %s" % (k, r))
        return int(r[2:].strip(), 16) & 0xFFFF

    def read_block(self, k):
        r = self._cmd("B %02X" % (k & 0xFF))
        if not r.startswith("B"):
            raise RuntimeError("DIY bridge block read 0x%02X failed: %s (update the bridge firmware to v3?)" % (k, r))
        h = r[1:].strip()
        return bytes.fromhex(h) if h else b""

    def write_mac_word(self, word):
        r = self._cmd("W %04X" % (word & 0xFFFF))   # board writes to command 0x00 only
        if r.strip() != "K":
            raise RuntimeError("DIY bridge write to MAC failed: %s" % r)

    # ---- bridge firmware v4 ----
    def write_input_block(self, data):
        """20-byte block write to ManufacturerInput 0x2F (TI bq30z554 HMAC answer). Board refuses any other size."""
        if len(data) != 20:
            raise ValueError("ManufacturerInput answer must be 20 bytes")
        r = self._cmd("A " + bytes(data).hex().upper())
        if r.strip() != "K":
            raise RuntimeError("DIY bridge 0x2F write failed: %s (bridge firmware v4 needed)" % r)

    def read_input_block(self):
        data = self.read_block(0x2F)
        if len(data) != 20:
            raise RuntimeError("ManufacturerInput returned %d bytes, expected 20" % len(data))
        return data

    def i2c_write_altmac(self, word):
        """Word to AltManufacturerAccess 0x3E of the I2C gauge at 0x55 (bq28z610 / bq78z100)."""
        r = self._cmd("G %04X" % (word & 0xFFFF))
        if r.strip() != "K":
            raise RuntimeError("DIY bridge 0x3E write failed: %s (bridge firmware v4 needed)" % r)

    def i2c_read(self, reg, n):
        r = self._cmd("H %02X %X" % (reg & 0x7F, n))
        if not r.startswith("H"):
            raise RuntimeError("DIY bridge I2C read failed: %s (bridge firmware v4 needed)" % r)
        data = bytes.fromhex(r[1:].strip())
        if len(data) != n:
            raise RuntimeError("short I2C read")
        return data

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


def enumerate_ti_candidates(hid_module=None):
    """Inventory only: TI VID is not proof of an EV2400 or usable runtime."""
    if hid_module is None:
        import hid as hid_module
    return [r for r in hid_module.enumerate(0x0451, 0)
            if r.get("vendor_id") == 0x0451]


class EV2400Adapter(_Base):
    """TI EV2300/EV2400 via the installed 32-bit BQ80xRW control (Windows). Needs pywin32 + the TI package.
    Driving the proprietary control from Python is not verified here; the page recommends TI bqStudio or the
    CP2112 path until this is bench-tested."""
    name = "TI EV2400 / EV2300 (BQ80xRW)"

    def __init__(self):
        from ti_worker import TIWorker
        self.ti = TIWorker()
        self.board = self.ti.board

    def probe(self):
        if self.ti.closed:
            raise RuntimeError("TI session closed; reconnect adapter")
        return {"adapter": self.name, "detail": "board '%s' opened (no pack commands sent)" % self.board}

    def read_word(self, k):
        rc, v = self.ti.ReadSMBusWord(k, 0, SBS_WRITE)
        if rc != 0:
            raise RuntimeError("TI ReadSMBusWord 0x%02X error %d" % (k, rc))
        return v & 0xFFFF

    def read_block(self, k):
        rc, data, length = self.ti.ReadSMBusBlock(k, None, 0, SBS_WRITE)
        if (rc != 0 or not isinstance(data, (bytes, bytearray, list, tuple))
                or not 1 <= length <= 32 or len(data) < length):
            raise RuntimeError("TI block read failed or invalid length")
        return bytes(data[:length])

    def write_mac_word(self, word):
        rc = self.ti.WriteSMBusWord(MAC, word, SBS_WRITE)
        if rc != 0:
            raise RuntimeError("TI WriteSMBusWord error %d" % rc)

    def close(self):
        try:
            self.ti.CloseDevice()
        except Exception:
            pass
