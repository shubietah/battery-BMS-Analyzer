"""Fixed read requests for documented pack protocols. No general command console."""
import socket
import struct
import time

JBD = "JBD / Xiaoxiang • 04"
DALY = "Daly • 95 (host 40)"
RTU = "Modbus RTU • FC04"
CSV = "Workshop CSV • receive only"
UART = "USB-UART (TTL)"
LINKS = ("RS-485", "RS-232", UART, "USB serial", "Bluetooth Classic SPP", "Wi-Fi / Ethernet TCP")
NETWORK = LINKS[-1]


def crc(data):
    value = 0xffff
    for b in data:
        value ^= b
        for _ in range(8):
            value = (value >> 1) ^ (0xa001 if value & 1 else 0)
    return struct.pack("<H", value)


def request(protocol, count, unit=1, start=0):
    if not 2 <= count <= 125:
        raise ValueError("Expected group count 2–125")
    if protocol == JBD:
        return bytes.fromhex("DD A5 04 00 FF FC 77")
    if protocol == DALY:
        if count > 48:
            raise ValueError("Daly profile limited to 48 groups")
        data = bytes.fromhex("A5 40 95 08") + bytes(8)
        return data + bytes([sum(data) & 255])
    if protocol == RTU and 1 <= unit <= 247 and 0 <= start <= 65536-count:
        data = struct.pack(">BBHH", unit, 4, start, count)
        return data + crc(data)
    raise ValueError("Check protocol, unit (1–247) and zero-based register offset")


def decode(protocol, raw, count, unit=1):
    request(protocol, count, unit)
    if protocol == JBD:
        if (len(raw) != 7 + count*2 or raw[:4] != bytes([221, 4, 0, count*2])
                or raw[-1] != 119 or raw[-3:-1] != struct.pack(">H", -sum(raw[2:-3]) & 65535)):
            raise ValueError("JBD status, group count or checksum mismatch")
        payload = raw[4:-3]
    elif protocol == DALY:
        payload = b""
        if len(raw) != 13*((count+2)//3):
            raise ValueError("Incomplete Daly response")
        for i in range(0, len(raw), 13):
            f = raw[i:i+13]
            if f[:5] != bytes([165, 1, 149, 8, i//13+1]) or sum(f[:-1]) % 256 != f[-1]:
                raise ValueError("Daly frame order, address or checksum mismatch")
            payload += f[5:11]
        if any(payload[count*2:]):
            raise ValueError("Extra Daly groups or unsupported padding")
    else:
        if (len(raw) != 5+count*2 or raw[:3] != bytes([unit, 4, count*2])
                or raw[-2:] != crc(raw[:-2])):
            raise ValueError("Modbus unit, length or CRC mismatch")
        payload = raw[3:-2]
    values = struct.unpack_from(">" + str(count) + "H", payload)
    if not all(0 < v <= 6000 for v in values):
        raise ValueError("Check voltage scale and profile")
    return values


def open_port(link, target, rate):
    if link == NETWORK:
        transport = socket.create_connection((target, rate), timeout=4)
    elif link in LINKS:
        import serial
        transport = serial.Serial(None, rate, timeout=3, write_timeout=3)
        transport.dtr = transport.rts = False
        transport.port = target
        transport.open()
    else:
        raise ValueError("Unsupported interface")
    return transport


def read_volts(link, target, rate, protocol, count, unit, start, stop):
    packet = request(protocol, count, unit, start)
    size = {DALY: 13*((count+2)//3), JBD: 7+2*count, RTU: 5+2*count}[protocol]
    transport = open_port(link, target, rate)
    send, read = ((transport.sendall, transport.recv) if link == NETWORK else (transport.write, transport.read))
    with transport:
        if stop.is_set():
            raise ValueError("Cancelled")
        send(packet)
        data = b""
        end = time.monotonic() + 5
        while len(data) < size:
            if stop.is_set() or time.monotonic() > end:
                raise ValueError("Cancelled or timed out")
            block = read(size-len(data))
            if not block:
                raise ValueError("Incomplete reply. Check model, port and expected count.")
            data += block
    return decode(protocol, data, count, unit)
