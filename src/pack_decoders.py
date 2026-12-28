"""Decoders and fixed read requests for vacuum, scooter, tool, e-bike and smart BMS packs.

Written from the public sources listed per profile in data/pack_profiles.json. Requests are
constant read commands. Writes, resets, MOSFET switching, calibration, firmware and authentication
commands known from the same sources are intentionally absent.
"""
import struct

import ev_links
from pack_frames import Codec, Decoded, Telemetry, flags, sum16, text, FROM_PACK, TO_PACK
from pack_status import DALY_FLAGS, JBD_FLAGS


def u16(data, pos=0):
    return int.from_bytes(data[pos:pos + 2], "big")


def u16le(data, pos=0):
    return int.from_bytes(data[pos:pos + 2], "little")


def s16(value):
    return value - 0x10000 if value & 0x8000 else value


def numbered(prefix, values):
    return tuple((f"{prefix} {i}", v) for i, v in enumerate(values, 1))


class G11(Codec):
    """Xiaomi G11 vacuum, one wire between vacuum and pack, listened to while both are connected."""
    starts = (0xFB, 0xFC)
    SIZES = {(0xFB, 0x41): 14, (0xFC, 0x45): 10, (0xFC, 0x42): 11}

    def length(self, data):
        return None if len(data) < 2 else self.SIZES.get((data[0], data[1]), 0)

    def check(self, raw):
        if raw[-1] != (0xFC if raw[0] == 0xFB else 0xFB):
            return "End byte mismatch"
        return "" if u16le(raw, len(raw) - 3) == sum16(raw[1:-3]) else "Checksum mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        if raw[0] == 0xFB:
            return Decoded("Vacuum request", Telemetry(extra=(
                ("Commanded motor speed (raw)", str(int.from_bytes(raw[3:6], "little"))),
                ("Trigger byte", f"0x{raw[6]:02X}"))))
        if raw[1] == 0x45:
            state = {0x43: "Charger connected", 0x44: "Charger not connected"}.get(raw[3])
            return Decoded("Charge state", Telemetry(
                soc=raw[4], state=state or f"Undocumented status 0x{raw[3]:02X}"))
        return Decoded("Load", Telemetry(power=u16le(raw, 3), extra=(
            ("Load current (raw, probably mA)", str(u16le(raw, 5))),
            ("Motor speed (raw)", str(raw[7])))))


class Scooter(Codec):
    """Register map shared by the Xiaomi M365 and Ninebot ES battery boards."""
    # (first register, bytes): serial/firmware/capacity, cycles, date, live block, balance, health, cells
    BLOCKS = ((0x10, 0x14), (0x1B, 0x04), (0x20, 0x02), (0x30, 0x0C), (0x36, 0x02), (0x3B, 0x02), (0x40, 0x14))
    STATUS = {0: "Configuration valid", 6: "Charging", 9: "Overvoltage", 10: "Overheated"}
    FAULT_BITS = (9, 10)

    def registers(self, first, data):
        words = {first + i: data[2 * i:2 * i + 2] for i in range(len(data) // 2)}

        def value(reg):
            return u16le(words[reg]) if reg in words else None

        v = {}
        extra = []
        if all(r in words for r in range(0x10, 0x17)):
            v["serial"] = text(b"".join(words[r] for r in range(0x10, 0x17)))
        if 0x17 in words:
            version = value(0x17)
            v["firmware"] = f"{version >> 8:x}.{version >> 4 & 15:x}.{version & 15:x}"
        for reg, name in ((0x18, "design_ah"), (0x19, "full_ah"), (0x31, "remaining_ah")):
            if reg in words:
                v[name] = value(reg) / 1000
        if 0x1B in words:
            v["cycles"] = value(0x1B)
        if 0x1C in words:
            extra.append(("Charge count", str(value(0x1C))))
        if 0x20 in words:
            date = value(0x20)
            extra.append(("Manufacture date", f"{2000 + (date >> 9)}-{date >> 5 & 15:02}-{date & 31:02}"))
        if 0x30 in words:
            status = value(0x30)
            names = flags(status, self.STATUS)
            v["faults"] = flags(status & sum(1 << b for b in self.FAULT_BITS), self.STATUS)
            v["state"] = ", ".join(names) or "No status bits set"
        if 0x32 in words:
            v["soc"] = value(0x32)
        if 0x33 in words:
            v["current"] = s16(value(0x33)) / 100
        if 0x34 in words:
            v["voltage"] = value(0x34) / 100
        if 0x35 in words:
            v["temperatures"] = numbered("Sensor", (b - 20 for b in words[0x35]))
        if 0x36 in words:
            extra.append(("Balancing groups", ", ".join(
                str(i + 1) for i in range(16) if value(0x36) >> i & 1) or "none"))
        if 0x3B in words:
            v["soh"] = value(0x3B)
        if all(r in words for r in range(0x40, 0x4A)):
            v["cells"] = tuple(value(r) for r in range(0x40, 0x4A))
        known = bool(v or extra)
        return Decoded(f"Registers 0x{first:02X}", Telemetry(extra=tuple(extra), **v), known)


class M365(Scooter):
    starts = (0x55,)
    HEAD = b"\x55\xAA"
    LENGTH_OFFSET = 6       # start, length, address, checksum: command and argument are in the length

    def length(self, data):
        if len(data) < 3:
            return None if self.HEAD.startswith(data) or data[:2] == self.HEAD else 0
        return data[2] + self.LENGTH_OFFSET if data[:2] == self.HEAD else 0

    def check(self, raw):
        return "" if u16le(raw, len(raw) - 2) == 0xFFFF ^ sum16(raw[2:-2]) else "Checksum mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        if raw[2] < 2:
            raise ValueError("Length shorter than command and register")
        if raw[3] == 0x25 and raw[4] == 0x01:
            return self.registers(raw[5], raw[6:-2])
        if raw[3] == 0x22 and raw[4] == 0x01:
            return Decoded("Read request")
        return Decoded(f"Address 0x{raw[3]:02X} command 0x{raw[4]:02X}", known=False)

    def requests(self, address=0):
        return tuple(self._read(reg, size) for reg, size in self.BLOCKS)

    def _read(self, reg, size):
        body = bytes([3, 0x22, 0x01, reg, size])
        return self.HEAD + body + struct.pack("<H", 0xFFFF ^ sum16(body))


class NinebotES(M365):
    starts = (0x5A,)
    HEAD = b"\x5A\xA5"
    LENGTH_OFFSET = 9
    STATUS = {0: "Configuration valid", 1: "Activated", 2: "Charge protection", 3: "Charging enabled",
              4: "Register write lock", 5: "Discharging", 6: "Charging", 7: "Charger inserted",
              8: "Discharge error", 9: "Overvoltage", 10: "Overheated", 13: "Charge error",
              14: "Deep undervoltage"}
    FAULT_BITS = (2, 8, 9, 10, 13, 14)

    def decode(self, frame, context):
        raw = frame.raw
        source, target, command, reg = raw[3:7]
        if source in (0x22, 0x23) and command == 0x04:
            return self.registers(reg, raw[7:-2])
        if target in (0x22, 0x23) and command == 0x01:
            return Decoded("Read request")
        return Decoded(f"0x{source:02X} to 0x{target:02X} command 0x{command:02X}", known=False)

    def _read(self, reg, size):
        body = bytes([1, 0x20, 0x22, 0x01, reg, size])
        return self.HEAD + body + struct.pack("<H", 0xFFFF ^ sum16(body))


class JkTtl(Codec):
    """JK BMS "NW" frames from the GPS / UART-TTL connector."""
    starts = (0x4E,)
    ALARMS = ("Low capacity", "MOSFET hot", "Charge overvoltage", "Discharge undervoltage", "Battery hot",
              "Charge overcurrent", "Discharge overcurrent", "Cell difference", "Battery box hot",
              "Battery cold", "Cell high", "Cell low", "309_A protection", "309_A protection")
    # Sizes of the documented tagged registers. An unlisted tag ends the parse.
    SIZES = {**{tag: 2 for tag in range(0x80, 0xC1)}, **{
        0x85: 1, 0x86: 1, 0x89: 4, 0x9D: 1, 0xA9: 1, 0xAA: 4, 0xAB: 1, 0xAC: 1, 0xAE: 1, 0xAF: 1, 0xB1: 1,
        0xB2: 10, 0xB3: 1, 0xB4: 8, 0xB5: 4, 0xB6: 4, 0xB7: 15, 0xB8: 1, 0xB9: 4, 0xBA: 24, 0xC0: 1}}

    def length(self, data):
        if len(data) < 4:
            return None if b"NW".startswith(data[:2]) else 0
        size = u16(data, 2)
        return size + 2 if data[:2] == b"NW" and 19 <= size <= 1024 else 0

    def check(self, raw):
        if raw[-5:-2] != b"\x68\0\0":
            return "End bytes mismatch"
        return "" if u16(raw, len(raw) - 2) == sum16(raw[:-4]) else "Checksum mismatch"

    @classmethod
    def tags(cls, body):
        found = {}
        pos = 0
        while pos < len(body):
            tag = body[pos]
            if tag == 0x79:
                if pos + 1 >= len(body):
                    raise ValueError("Cell block is cut short")
                size, start = body[pos + 1], pos + 2
            elif tag in cls.SIZES:
                size, start = cls.SIZES[tag], pos + 1
            else:
                raise ValueError(f"Undocumented register 0x{tag:02X}; frame rejected")
            if tag in found or start + size > len(body):
                raise ValueError(f"Register 0x{tag:02X} is repeated or cut short")
            found[tag] = body[start:start + size]
            pos = start + size
        return found

    def decode(self, frame, context):
        raw = frame.raw
        if raw[8] == 0x06 and raw[10] == 0:
            return Decoded("Read request")
        if raw[8] != 0x06 or raw[10] != 1:
            return Decoded(f"Command 0x{raw[8]:02X}", known=False)
        found = self.tags(raw[11:-9])
        v = {}
        extra = []
        if 0x79 in found:
            block = found[0x79]
            if not block or len(block) % 3 or list(block[::3]) != list(range(1, len(block) // 3 + 1)):
                raise ValueError("Cell block is not a numbered list")
            v["cells"] = tuple(u16(block, i + 1) for i in range(0, len(block), 3))
        count = found[0x86][0] if 0x86 in found else 2
        temps = []
        for tag, label, sensors in ((0x80, "MOSFET", 0), (0x81, "Battery box", 1), (0x82, "Battery", 2)):
            if tag in found and count >= sensors:
                value = u16(found[tag])
                temps.append((label, value if value <= 100 else 100 - value))
        if temps:
            v["temperatures"] = tuple(temps)
        if 0x83 in found:
            v["voltage"] = u16(found[0x83]) / 100
        if 0x84 in found:
            value = u16(found[0x84])
            if found.get(0xC0) == b"\x01":
                v["current"] = (-(value & 0x7FFF) if value & 0x8000 else value) / 100
            else:
                extra.append(("Current (raw, encoding not declared)", str(value)))
        if 0x85 in found:
            v["soc"] = found[0x85][0]
        if 0x87 in found:
            v["cycles"] = u16(found[0x87])
        if 0x89 in found:
            extra.append(("Total cycle capacity", f"{int.from_bytes(found[0x89], 'big')} Ah"))
        if 0x8B in found:
            v["faults"] = flags(u16(found[0x8B]), self.ALARMS)
        if 0x8C in found:
            status = u16(found[0x8C])
            v["charge_fet"], v["discharge_fet"] = bool(status & 1), bool(status & 2)
            extra.append(("Balancer", "on" if status & 4 else "off"))
        if 0xAA in found:
            v["design_ah"] = float(int.from_bytes(found[0xAA], "big"))
        if 0xB7 in found:
            v["firmware"] = text(found[0xB7])
        return Decoded("All registers", Telemetry(extra=tuple(extra), **v))

    def requests(self, address=0):
        return (bytes.fromhex("4E 57 00 13 00 00 00 00 06 03 00 00 00 00 00 00 68 00 00 01 29"),)


CHARGE_FET = {2: "Overcharge", 3: "Overcurrent", 5: "Pack overvoltage", 6: "Battery hot", 7: "MOSFET hot",
              8: "Abnormal current", 9: "Balance wire open", 10: "Board hot", 13: "Discharge MOSFET fault"}
DISCHARGE_FET = {2: "Overdischarge", 3: "Overcurrent", 5: "Pack undervoltage", 6: "Battery hot", 7: "MOSFET hot",
                 8: "Abnormal current", 9: "Balance wire open", 10: "Board hot", 12: "Short circuit",
                 13: "Discharge MOSFET fault"}


def ant_faults(charge, discharge):
    return tuple(f"{side}: {names.get(code, 'state code ' + str(code))}"
                 for side, names, code in (("Charge", CHARGE_FET, charge), ("Discharge", DISCHARGE_FET, discharge))
                 if code not in (0, 1, 4, 11, 15))


class AntOld(Codec):
    """ANT BMS 140-byte status."""
    starts = (0xAA,)
    HEAD = b"\xAA\x55\xAA\xFF"

    def length(self, data):
        head = data[:4]
        if not self.HEAD.startswith(head):
            return 0
        return 140 if len(head) == 4 else None

    def check(self, raw):
        return "" if u16(raw, 138) == sum16(raw[4:138]) else "Checksum mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        count = raw[123]
        if not 1 <= count <= 32:
            raise ValueError("Cell count outside 1 to 32")
        temps = [s16(u16(raw, pos)) for pos in range(91, 103, 2)]
        long = [int.from_bytes(raw[p:p + 4], "big") for p in (75, 79, 83, 87, 132)]
        return Decoded("Status", Telemetry(
            voltage=u16(raw, 4) / 10, current=int.from_bytes(raw[70:74], "big", signed=True) / 10, soc=raw[74],
            cells=tuple(u16(raw, 6 + 2 * i) for i in range(count)),
            # -40 is what the board reports for a sensor that is not fitted.
            temperatures=tuple((n, t) for n, t in numbered("Sensor", temps) if t != -40),
            design_ah=long[0] / 1e6, remaining_ah=long[1] / 1e6,
            charge_fet=raw[103] == 1, discharge_fet=raw[104] == 1, faults=ant_faults(raw[103], raw[104]),
            extra=(("Total cycle capacity", f"{long[2] / 1000:g} Ah"), ("Uptime", f"{long[3]} s"),
                   ("Balancing groups", ", ".join(str(i + 1) for i in range(32) if long[4] >> i & 1) or "none"))))

    def requests(self, address=0):
        return (bytes.fromhex("5A 5A 00 00 01 01"),)


class AntNew(Codec):
    """ANT BMS 7E A1 frames (function 0x11 status, 0x12 device information)."""
    starts = (0x7E,)
    PROTECTIONS = (
        "Cell type", "Cell high", "Cell high level 2", "Pack high", "Cell low", "Cell low level 2", "Pack low",
        "Cell difference", "Charge hot", "Discharge hot", "MOSFET hot", "Charge cold", "Discharge cold",
        "Charge overcurrent", "Discharge overcurrent", "Discharge overcurrent level 2", "Short circuit")

    def length(self, data):
        if len(data) < 3:
            return None if len(data) < 2 or data[1] == 0xA1 else 0
        if data[1] != 0xA1:
            return 0
        if data[2] < 0x11:                  # requests: byte 5 is the wanted length, no data follows
            return 10
        if len(data) < 6 or len(data) < data[5] + 9:
            return None
        plain = data[5] + 10
        if data[plain - 2] != 0xFF:         # FF starts an optional second section
            return plain
        return plain + 6 + data[plain + 1] if len(data) > plain + 1 else None

    def check(self, raw):
        if raw[-2:] not in (b"\xAA\x55", b"\x55\xAA"):
            return "End bytes mismatch"
        end = 6 if raw[2] < 0x11 else 6 + raw[5]
        good = raw[end:end + 2] == ev_links.crc(raw[1:end])
        if good and len(raw) > end + 4:
            good = raw[-4:-2] == ev_links.crc(raw[end + 2:-4])
        return "" if good else "CRC mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        if raw[2] == 0x01:
            return Decoded("Read request")
        if raw[2] == 0x12 and u16le(raw, 3) == 0x026C and raw[5] >= 32:
            return Decoded("Device information", Telemetry(model=text(raw[6:22]), firmware=text(raw[22:38])))
        if raw[2] != 0x11:
            return Decoded(f"Function 0x{raw[2]:02X}", known=False)
        temps, cells = raw[8], raw[9]
        base = 34 + 2 * cells
        after = base + 2 * temps
        if not 1 <= cells <= 32 or temps > 4 or len(raw) < after + 78:
            raise ValueError("Cell or sensor count does not fit the frame")

        def long(pos):
            return int.from_bytes(raw[after + pos:after + pos + 4], "little")

        labels = [f"Sensor {i + 1}" for i in range(temps)] + ["MOSFET", "Balancer"]
        protection = int.from_bytes(raw[10:18], "little")
        state = {1: "Idle", 2: "Charging", 3: "Discharging", 4: "Standby", 5: "Error"}.get(raw[7], "Unknown")
        return Decoded("Status", Telemetry(
            voltage=u16le(raw, after + 4) / 100, current=s16(u16le(raw, after + 6)) / 10,
            soc=u16le(raw, after + 8), soh=u16le(raw, after + 10),
            cells=tuple(u16le(raw, 34 + 2 * i) for i in range(cells)),
            temperatures=tuple((n, t) for n, t in
                               ((n, s16(u16le(raw, base + 2 * i))) for i, n in enumerate(labels)) if t != -40),
            discharge_fet=raw[after + 12] == 1, charge_fet=raw[after + 13] == 1, state=state,
            faults=flags(protection, self.PROTECTIONS), design_ah=long(16) / 1e6, remaining_ah=long(20) / 1e6,
            extra=(("Total cycle capacity", f"{long(24) / 1000:g} Ah"), ("Uptime", f"{long(32)} s"),
                   ("Warning bits (raw)", f"0x{int.from_bytes(raw[18:26], 'little'):X}"))))

    def requests(self, address=0):
        return (bytes.fromhex("7E A1 01 00 00 BE 18 55 AA 55"),)


class Telecom(Codec):
    """YD/T 1363.3 ASCII frames used by Seplos V2 and PACE. Only CID2 0x42 and 0x44 are requested."""
    starts = (0x7E,)
    VERSION = ""

    def length(self, data):
        if len(data) < 13:
            return None
        try:
            field = int(data[9:13].decode("ascii"), 16)
        except ValueError:
            return 0
        size = field & 0xFFF
        nibbles = (size >> 8) + (size >> 4 & 15) + (size & 15)
        return size + 18 if (nibbles + (field >> 12)) & 15 == 0 else 0

    def check(self, raw):
        if raw[-1] != 0x0D:
            return "End byte mismatch"
        if len(raw) % 2 or set(raw[1:-1]) - set(b"0123456789ABCDEF"):
            return "Not hexadecimal text"
        sent = int(raw[-5:-1], 16)
        return "" if (sum(raw[1:-5]) + sent) & 0xFFFF == 0 else "Checksum mismatch"

    def decode(self, frame, context):
        head = bytes.fromhex(frame.raw[1:9].decode("ascii"))
        info = bytes.fromhex(frame.raw[13:-5].decode("ascii"))
        if f"{head[0]:02X}" != self.VERSION:
            raise ValueError(f"Protocol version {head[0]:02X} belongs to another profile")
        if head[2] != 0x46:
            return Decoded(f"Device type 0x{head[2]:02X}", known=False)
        if len(info) <= 1:
            if head[3] in (0x42, 0x44):
                return Decoded("Read request")
            return Decoded(f"Request or return code 0x{head[3]:02X}", known=False)
        if head[3]:
            return Decoded(f"Return code 0x{head[3]:02X}", known=False)
        count = info[2] if len(info) > 2 else 0
        # Telemetry carries two bytes per cell, the status reply one byte per cell.
        if 1 <= count <= 32 and len(info) > 3 + 2 * count + 1 and 1 <= info[3 + 2 * count] <= 16 \
                and all(1000 <= u16(info, 3 + 2 * i) <= 5000 for i in range(count)):
            return self.telemetry(info, count)
        if 1 <= count <= 32 and len(info) > 3 + count and 1 <= info[3 + count] <= 16:
            return self.status(info, count, info[3 + count])
        return Decoded("Reply with undocumented contents", known=False)

    def telemetry(self, info, count):
        cells = tuple(u16(info, 3 + 2 * i) for i in range(count))
        sensors = info[3 + 2 * count]
        pos = 4 + 2 * count
        if len(info) < pos + 2 * sensors + 11:
            raise ValueError("Telemetry reply is cut short")
        temps = tuple((u16(info, pos + 2 * i) - self.ZERO) / 10 for i in range(sensors))
        pos += 2 * sensors
        labels = self.LABELS if sensors == len(self.LABELS) else [f"Sensor {i + 1}" for i in range(sensors)]
        return Decoded("Telemetry", self.fields(info, pos, dict(
            cells=cells, temperatures=tuple(zip(labels, temps)), current=-s16(u16(info, pos)) / 100)))

    @staticmethod
    def limits(info, count, sensors):
        names = {1: "low", 2: "high"}
        found = [f"Cell {i + 1} {names.get(v, f'warning 0x{v:02X}')}" for i, v in enumerate(info[3:3 + count]) if v]
        return found + [f"Sensor {i + 1} {names.get(v, f'warning 0x{v:02X}')}"
                        for i, v in enumerate(info[4 + count:4 + count + sensors]) if v]

    def requests(self, address=0):
        if not 0 <= address <= 15:
            raise ValueError("Pack address must be 0 to 15")
        out = []
        for command in ("42", "44"):
            body = f"{self.VERSION}{address:02X}46{command}E002{address:02X}".encode("ascii")
            out.append(b"~" + body + f"{-sum(body) & 0xFFFF:04X}\r".encode("ascii"))
        return tuple(out)


class Seplos(Telecom):
    VERSION = "20"
    ZERO = 2731
    LABELS = ("Cell 1", "Cell 2", "Cell 3", "Cell 4", "Ambient", "MOSFET")
    WARNINGS = (
        ("Voltage sensing fault", "Temperature sensing fault", "Current sensing fault", "Power switch fault",
         "Cell difference", "Charge switch fault", "Discharge switch fault", "Current limit switch fault"),
        ("Cell high warning", "Cell high protection", "Cell low warning", "Cell low protection",
         "Pack high warning", "Pack high protection", "Pack low warning", "Pack low protection"),
        ("Charge hot warning", "Charge hot protection", "Charge cold warning", "Charge cold protection",
         "Discharge hot warning", "Discharge hot protection", "Discharge cold warning", "Discharge cold protection"),
        ("Ambient hot warning", "Ambient hot protection", "Ambient cold warning", "Ambient cold protection",
         "MOSFET hot warning", "MOSFET hot protection", "Heating"),
        ("Charge overcurrent warning", "Charge overcurrent protection", "Discharge overcurrent warning",
         "Discharge overcurrent protection", "Transient overcurrent protection", "Short circuit protection",
         "Transient overcurrent lock", "Short circuit lock"),
        ("Charger high voltage", "Intermittent recharge wait", "Low capacity warning", "Low capacity protection",
         "Cell too low to charge", "Output reversed", "Output connection fault"))

    def fields(self, info, pos, v):
        v.update(voltage=u16(info, pos + 2) / 100, remaining_ah=u16(info, pos + 4) / 100)
        words = [u16(info, pos + 7 + 2 * i) for i in range(info[pos + 6]) if pos + 9 + 2 * i <= len(info)]
        for name, value, scale in zip(("full_ah", "soc", "design_ah", "cycles", "soh"), words, (100, 10, 100, 1, 10)):
            v[name] = value if scale == 1 else value / scale
        extra = (("Port voltage", f"{words[5] / 100:.2f} V"),) if len(words) > 5 else ()
        return Telemetry(extra=extra, **v)

    def status(self, info, count, sensors):
        pos = 4 + count + sensors
        if len(info) < pos + 3 + 10:
            raise ValueError("Status reply is cut short")
        found = self.limits(info, count, sensors)
        bits = info[pos + 3:]
        for value, names in zip(bits, self.WARNINGS):
            found += flags(value, names)
        system = flags(bits[9], {0: "Discharging", 1: "Charging", 2: "Float charge", 4: "Standby", 5: "Power off"})
        return Decoded("Status", Telemetry(
            faults=tuple(found), discharge_fet=bool(bits[6] & 1), charge_fet=bool(bits[6] & 2),
            state=", ".join(system) or None))


class Pace(Telecom):
    VERSION = "25"
    ZERO = 2730
    LABELS = ("Cell 1", "Cell 2", "Cell 3", "Cell 4", "MOSFET", "Ambient")
    PROTECT = (
        ("Cell high protection", "Cell low protection", "Pack high protection", "Pack low protection",
         "Charge overcurrent protection", "Discharge overcurrent protection", "Short circuit protection",
         "Charger high voltage"),
        ("Charge hot protection", "Discharge hot protection", "Charge cold protection", "Discharge cold protection",
         "MOSFET hot protection", "Ambient hot protection", "Ambient cold protection"))
    FAULT = ("Charge MOSFET fault", "Discharge MOSFET fault", "Temperature sensor fault", "Communication fault",
             "Cell fault", "Sampling front-end fault", "CCB fault", "Heater fault")
    WARN = (
        ("Cell high warning", "Cell low warning", "Pack high warning", "Pack low warning",
         "Charge overcurrent warning", "Discharge overcurrent warning"),
        ("Charge hot warning", "Discharge hot warning", "Charge cold warning", "Discharge cold warning",
         "Ambient hot warning", "Ambient cold warning", "MOSFET hot warning", "Low charge warning"))

    def fields(self, info, pos, v):
        v.update(voltage=u16(info, pos + 2) / 1000, remaining_ah=u16(info, pos + 4) / 100)
        if len(info) >= pos + 13:
            v.update(full_ah=u16(info, pos + 7) / 100, cycles=u16(info, pos + 9), design_ah=u16(info, pos + 11) / 100)
        return Telemetry(**v)

    def status(self, info, count, sensors):
        pos = 4 + count + sensors
        if len(info) < pos + 12:
            raise ValueError("Status reply is cut short")
        found = self.limits(info, count, sensors)
        protect1, protect2, system, _, fault, _, _, warn1, warn2 = info[pos + 3:pos + 12]
        # Bit 7 of the second protection byte is "fully charged", not a fault.
        for value, names in ((protect1, self.PROTECT[0]), (protect2 & 0x7F, self.PROTECT[1]), (fault, self.FAULT),
                             (warn1, self.WARN[0]), (warn2, self.WARN[1])):
            found += flags(value, names)
        return Decoded("Status", Telemetry(
            faults=tuple(found), charge_fet=bool(system & 2), discharge_fet=bool(system & 4),
            state="Fully charged" if protect2 & 0x80 else None))


class Jbd(Codec):
    """JBD / Xiaoxiang replies 03 (basic), 04 (cells) and 05 (name)."""
    starts = (0xDD,)

    def length(self, data):
        if len(data) < 4:
            return None
        return data[3] + 7 if data[1] in (3, 4, 5) or data[1] == 0xA5 else 0

    def check(self, raw):
        if raw[-1] != 0x77:
            return "End byte mismatch"
        return "" if u16(raw, len(raw) - 3) == -sum(raw[2:-3]) & 0xFFFF else "Checksum mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        if raw[1] == 0xA5:
            return Decoded("Read request")
        if raw[2]:
            return Decoded(f"Refused, status 0x{raw[2]:02X}", known=False)
        body = raw[4:-3]
        if raw[1] == 5:
            return Decoded("Name", Telemetry(model=text(body)))
        if raw[1] == 4:
            if not body or len(body) % 2:
                raise ValueError("Odd cell reply length")
            return Decoded("Cells", Telemetry(cells=tuple(u16(body, i) for i in range(0, len(body), 2))))
        if len(body) < 23 or len(body) < 23 + 2 * body[22]:
            raise ValueError("Basic reply is cut short")
        return Decoded("Basic information", Telemetry(
            voltage=u16(body) / 100, current=-s16(u16(body, 2)) / 100, remaining_ah=u16(body, 4) / 100,
            design_ah=u16(body, 6) / 100, cycles=u16(body, 8), soc=body[19],
            faults=flags(u16(body, 16), JBD_FLAGS), charge_fet=bool(body[20] & 1), discharge_fet=bool(body[20] & 2),
            temperatures=numbered("Sensor", ((u16(body, 23 + 2 * i) - 2731) / 10 for i in range(body[22]))),
            firmware=f"{body[18] >> 4}.{body[18] & 15}", extra=(("Series groups", str(body[21])),)))

    def requests(self, address=0):
        return tuple(bytes.fromhex(q) for q in ("DD A5 03 00 FF FD 77", "DD A5 04 00 FF FC 77", "DD A5 05 00 FF FB 77"))


class Daly(Codec):
    """Daly A5 frames, eight data bytes each."""
    starts = (0xA5,)

    def length(self, data):
        if len(data) < 4:
            return None
        return 13 if data[3] == 8 else 0

    def check(self, raw):
        return "" if sum(raw[:-1]) & 255 == raw[-1] else "Checksum mismatch"

    def decode(self, frame, context):
        raw = frame.raw
        if raw[1] != 0x01:
            context.pop("daly", None)
            return Decoded("Read request")
        command, body = raw[2], raw[4:12]
        if command == 0x90:
            return Decoded("Pack", Telemetry(voltage=u16(body) / 10, current=(u16(body, 4) - 30000) / 10,
                                             soc=u16(body, 6) / 10))
        if command == 0x92:
            return Decoded("Temperature extremes", Telemetry(
                temperatures=(("Highest", body[0] - 40), ("Lowest", body[2] - 40))))
        if command == 0x93:
            return Decoded("MOSFETs", Telemetry(
                state={0: "Standby", 1: "Charging", 2: "Discharging"}.get(body[0]),
                charge_fet=body[1] == 1, discharge_fet=body[2] == 1,
                remaining_ah=int.from_bytes(body[4:8], "big") / 1000))
        if command == 0x94:
            context["daly_count"] = body[0]
            return Decoded("Layout", Telemetry(extra=(("Series groups", str(body[0])),)))
        if command == 0x95:
            cells = context.setdefault("daly", [])
            if body[0] != len(cells) // 3 + 1:
                context.pop("daly", None)
                raise ValueError("Cell frame out of order")
            cells += [u16(body, 1), u16(body, 3), u16(body, 5)]
            count = context.get("daly_count")
            if count and len(cells) >= count:
                context.pop("daly", None)
                return Decoded("Cells", Telemetry(cells=tuple(cells[:count])))
            return Decoded(f"Cells, part {body[0]}")
        if command == 0x98:
            return Decoded("Alarms", Telemetry(faults=flags(int.from_bytes(body, "little"), DALY_FLAGS)))
        return Decoded(f"Command 0x{command:02X}", known=False)

    def requests(self, address=0):
        heads = (bytes([0xA5, 0x40, command, 8]) + bytes(8) for command in (0x90, 0x94, 0x92, 0x93, 0x95, 0x98))
        return tuple(head + bytes([sum(head) & 255]) for head in heads)


class Metabo(Codec):
    """Metabo CAS 18 V, four-byte telegrams on the data pin."""
    READS = (0x02, 0x04, 0x08, 0x0E, 0x30, 0x80, 0x8A, 0x8C, 0x8E, 0x90, 0x92)
    starts = READS + (0x10, 0x12, 0x16, 0x18, 0x1E, 0x94, 0xC0, 0xC4)

    def length(self, data):
        return 4

    def check(self, raw):
        return "" if sum(raw) & 255 == 0 else "Checksum mismatch"

    def decode(self, frame, context):
        register, low, high, _ = frame.raw
        word = low | high << 8
        if frame.direction == TO_PACK or (frame.direction != FROM_PACK and not word):
            return Decoded("Read request")
        extra = ()
        if register == 0x02:
            scale = {(0x16, 0x40): 5, (0x0E, 0x20): 1}.get((low, high))
            context["metabo_scale"] = scale
            name = {5: "BMS generation 1", 1: "BMS generation 2"}.get(scale, f"unknown ({low:02X} {high:02X})")
            return Decoded("Platform", Telemetry(extra=(("Platform", name),)))
        if 0x8A <= register <= 0x92:
            scale = context.get("metabo_scale")
            if not scale:
                return Decoded("Cell voltage", Telemetry(extra=(
                    (f"Cell {(register - 0x8A) // 2 + 1} (raw, scale needs register 02)", str(word)),)))
            cells = context.setdefault("metabo_cells", {})
            cells[(register - 0x8A) // 2] = word * scale
            done = tuple(cells[i] for i in range(5)) if len(cells) == 5 else None
            return Decoded(f"Cell {(register - 0x8A) // 2 + 1}", Telemetry(
                cells=done, voltage=None if done is None else sum(done) / 1000))
        if register == 0x80:
            faults = (f"Pack fault flag, code 0x{high:02X}",) if low & 4 else ()
            return Decoded("Status", Telemetry(faults=faults, state="Ready" if low & 2 else "Not ready"))
        if register == 0x04:
            extra = (("Layout", f"{high >> 4}S{high & 15}P"),)
        elif register == 0x08:
            extra = (("History flag", "set" if low & 1 else "clear"),)
        elif register == 0x0E:
            return Decoded("Capacity", Telemetry(design_ah=high / 10))
        elif register == 0x30:
            extra = (("Pack identifier", f"{low:02X}{high:02X}"),)
        elif register == 0xC0:
            extra = (("Cycle or sync counter", str(word)),)
        return Decoded(f"Register 0x{register:02X}", Telemetry(extra=extra), bool(extra))

    def requests(self, address=0):
        return tuple(bytes([reg, 0, 0, -reg & 255]) for reg in self.READS)


class Xgt(Codec):
    """Makita XGT TR line. Bytes are shown after bit reversal (the line is MSB first)."""
    starts = (0xA5, 0xCC)
    REGISTERS = {0x0054: "cycles", 0x0064: "remaining", 0x0108: "soc", 0x031A: "Sensor 1", 0x031C: "Sensor 2",
                 0x0060: "lockout", **{0x0302 + 2 * i: i for i in range(10)}}
    # Sizes seen in public captures. An unlisted parameter ends the parse.
    PARAMETERS = {0x1201: 2, 0x1202: 8, 0x1203: 4, 0x1204: 2, 0x1205: 2, 0x1206: 2, 0x1207: 2, 0x1208: 2, 0x1209: 2,
                  0x120A: 4, 0x120B: 4, 0x120C: 2, 0x120D: 2, 0x120E: 2, 0x120F: 2, 0x1210: 2, 0x1302: 2, 0x1303: 2,
                  0x1304: 2, 0x1308: 2, 0x1309: 2, 0x130A: 2, 0x130B: 8, 0x1311: 2}

    def length(self, data):
        if data[0] == 0xCC:
            return 8
        if len(data) < 4:
            return None if len(data) < 2 or data[1] == 0xA5 else 0
        if data[1] != 0xA5 or data[2]:
            return 0
        return 16 + (data[3] & 0x70)

    def check(self, raw):
        if raw[0] == 0xCC:
            if raw[7] != 0x33:
                return "End byte mismatch"
            return "" if raw[1] == (0xCC + sum(raw[2:7])) & 255 else "Checksum mismatch"
        end = len(raw) - (raw[3] & 15)
        if end < 16 or u16(raw, 12) != end - 16:
            return "Length mismatch"
        if raw[end:].strip(b"\xFF"):
            return "Padding mismatch"
        return "" if u16(raw, end - 2) == sum16(raw[2:end - 2]) else "Checksum mismatch"

    def decode(self, frame, context):
        return self.short(frame, context) if frame.raw[0] == 0xCC else self.long(frame.raw)

    def long(self, raw):
        command, size = u16(raw, 10), u16(raw, 12)
        if command >> 12 != 3:
            return Decoded(f"Message 0x{command:04X}", known=False)
        body = raw[14:14 + size]
        pos = 4
        v = {}
        extra = []
        while pos + 2 <= len(body):
            key = u16(body, pos)
            width = self.PARAMETERS.get(key)
            if width is None or pos + 2 + width > len(body):
                break
            value = body[pos + 2:pos + 2 + width]
            pos += 2 + width
            if key in (0x1202, 0x130B):
                v["model"] = text(value[::-1])
            elif key == 0x1303 and value == b"\x00\x40":
                v["faults"] = ("Status 0x0040: tool refused to run in one public report",)
            else:
                extra.append((f"Parameter {key:04X} (raw)", value.hex().upper()))
        return Decoded(f"Parameter reply 0x{command:04X}", Telemetry(extra=tuple(extra), **v), bool(v))

    def short(self, frame, context):
        """A reply does not name its register, so it is decoded only right after our own request."""
        raw = frame.raw
        if frame.direction == TO_PACK:
            context["xgt"] = (raw[2], raw[3] if raw[2] == 0xDD else u16(raw, 3))
            return Decoded("Read request")
        command, reg = context.pop("xgt", (None, None)) if frame.direction == FROM_PACK else (None, None)
        value = u16le(raw, 4)
        if command == 0xDD and reg == 0x0A:
            return Decoded("Layout", Telemetry(extra=(("Layout", f"{raw[5]}S{raw[4]}P"),)))
        if command == 0xDD and reg == 0x08:
            return Decoded("Capacity per string", Telemetry(extra=(("Capacity per string", f"{raw[5] * 100} mAh"),)))
        name = self.REGISTERS.get(reg) if command == 0xC0 else None
        if name is None:
            return Decoded("Short frame, register unknown", known=False)
        if name == "cycles":
            return Decoded("Cycles", Telemetry(cycles=value))
        if name == "remaining":
            return Decoded("Remaining capacity", Telemetry(remaining_ah=value / 1000))
        if name == "soc":
            return Decoded("Charge", Telemetry(soc=round(value / 255 * 100, 1)))
        if name == "lockout":
            return Decoded("Lockout flag", Telemetry(faults=(f"Lockout flag 0x{raw[4]:02X}",) if raw[4] else ()))
        if isinstance(name, str):
            temps = context.setdefault("xgt_temps", {})
            temps[name] = round(value / 10 - 273.15, 2)
            return Decoded("Temperature", Telemetry(temperatures=tuple(sorted(temps.items()))))
        cells = context.setdefault("xgt_cells", {})
        cells[name] = value
        done = tuple(cells[i] for i in range(10)) if len(cells) == 10 else None
        return Decoded(f"Cell {name + 1}", Telemetry(cells=done, voltage=None if done is None else sum(done) / 1000))

    def requests(self, address=0):
        bodies = [bytes([0xC0, reg >> 8, reg & 255, 0, 0]) for reg in self.REGISTERS]
        bodies += [bytes([0xDD, arg, 0, 0, 0]) for arg in (0x08, 0x0A)]
        return tuple(bytes([0xCC, (0xCC + sum(b)) & 255]) + b + b"\x33" for b in bodies)


class BoschCan(Codec):
    """Bosch PowerPack broadcast frames. CAN controllers already check length and CRC."""

    def decode(self, frame, context):
        data = frame.raw
        if frame.can_id == 0x203 and len(data) == 8:
            return Decoded("Charge", Telemetry(soc=data[4]))
        if frame.can_id == 0x2AA and len(data) == 8:
            return Decoded("Voltage and temperature", Telemetry(
                voltage=u16(data, 2) / 1000, temperatures=(("Pack", round(u16(data) / 100 - 273.15, 2)),)))
        return Decoded(f"CAN 0x{frame.can_id:03X}", known=False)


class RoombaOI(Codec):
    """iRobot Roomba 500/600 and Create 2 Open Interface, sensor stream (iRobot OI spec, Roomba 600 based).

    The robot, not the battery, answers: the values are the robot's own battery readings. Stream frame:
    19, byte count, then packet ID + data for each packet, then a checksum that makes the sum of all bytes 0.
    Two-byte values are sent high byte first. Current is negative while the battery discharges.
    """
    starts = (19, 128, 148, 150)            # stream frame, or one of this app's own three requests
    REQUEST_SIZES = {128: 1, 148: 8, 150: 2}
    PACKETS = {21: 1, 22: 2, 23: 2, 24: 1, 25: 2, 26: 2}
    CHARGING = {0: "Not charging", 1: "Reconditioning charging", 2: "Full charging", 3: "Trickle charging",
                4: "Waiting", 5: "Charging fault condition"}

    def length(self, data):
        if data[0] in self.REQUEST_SIZES:
            return self.REQUEST_SIZES[data[0]]
        if len(data) < 2:
            return None
        return data[1] + 3

    def check(self, raw):
        if raw[0] in self.REQUEST_SIZES:
            return "" if raw in self.requests() else "Not one of this app's read requests"
        return "" if sum(raw) & 255 == 0 else "Checksum mismatch"

    def decode(self, frame, context):
        if frame.raw[0] != 19:
            if frame.direction == FROM_PACK:
                raise ValueError("Request bytes seen in the robot's answer")
            return Decoded("Read request")          # Start (Passive mode), Stream 21-26, Pause stream
        body, pos, values = frame.raw[2:-1], 0, {}
        while pos < len(body):
            packet = body[pos]
            size = self.PACKETS.get(packet)
            if size is None or pos + 1 + size > len(body):
                raise ValueError(f"Packet {packet} is not one this app asked for")
            data = body[pos + 1:pos + 1 + size]
            values[packet] = int.from_bytes(data, "big", signed=packet in (23, 24))
            pos += 1 + size
        v, faults = {}, None
        if 21 in values:
            v["state"] = self.CHARGING.get(values[21], f"Undocumented charging state {values[21]}")
            faults = ("Charging fault condition",) if values[21] == 5 else ()
        if 22 in values:
            v["voltage"] = values[22] / 1000
        if 23 in values:
            v["current"] = -values[23] / 1000          # OI: negative = discharge. This app: positive = discharge
        if 24 in values:
            v["temperatures"] = (("Battery (robot reading)", float(values[24])),)
        if 25 in values:
            v["remaining_ah"] = values[25] / 1000
        if 26 in values:
            v["full_ah"] = values[26] / 1000
        if 25 in values and 26 in values and values[26]:
            v["soc"] = round(min(100.0, values[25] * 100 / values[26]), 1)
        return Decoded("Sensor stream", Telemetry(faults=faults, **v), bool(v))

    def requests(self, address=0):
        # Start (Passive mode, no motors), Stream packets 21-26, Pause the stream again.
        return (bytes([128]), bytes([148, 6, 21, 22, 23, 24, 25, 26]), bytes([150, 0]))


CODECS = {"xiaomi-g11": G11, "xiaomi-m365": M365, "ninebot-es": NinebotES, "jk-ttl": JkTtl, "ant-old": AntOld,
          "ant-new": AntNew, "seplos-v2": Seplos, "pace-v25": Pace, "jbd": Jbd, "daly": Daly, "metabo-cas": Metabo,
          "makita-xgt": Xgt, "bosch-powerpack": BoschCan, "irobot-oi": RoombaOI}


def requests(name, address=0):
    """Constant read requests of a codec; empty when the profile is listen-only."""
    codec = CODECS[name]()
    return codec.requests(address) if hasattr(codec, "requests") else ()
