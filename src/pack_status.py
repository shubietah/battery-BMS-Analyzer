"""Fixed diagnostic queries for selected smart BMS protocol variants."""
import struct
import time
from dataclasses import dataclass

import ev_links as link

JK = "JK PB • Modbus 1200"
JBD_FLAGS = ("Cell high", "Cell low", "Pack high", "Pack low", "Charge hot", "Charge cold",
             "Discharge hot", "Discharge cold", "Charge overcurrent", "Discharge overcurrent",
             "Short circuit", "Monitor IC", "Software MOS lock")
JK_FLAGS = ("Sense resistance", "MOS hot", "Group count", "Current sensor", "Cell high",
            "Pack high", "Charge overcurrent", "Charge short", "Charge hot", "Charge cold",
            "Internal communications", "Cell low", "Pack low", "Discharge overcurrent",
            "Discharge short", "Discharge hot", "Charge MOS", "Discharge MOS")
DALY_FLAGS = tuple(f"{name} L{level}" for name in (
    "Cell high", "Cell low", "Pack high", "Pack low", "Charge hot", "Charge cold",
    "Discharge hot", "Discharge cold", "Charge overcurrent", "Discharge overcurrent",
    "SOC high", "SOC low", "Voltage spread", "Temperature spread") for level in (1, 2))


@dataclass(frozen=True)
class Sample:
    cells: tuple
    voltage: float
    amps: float
    soc: float
    temps: tuple
    mask: int
    labels: tuple
    detail: str

    def __post_init__(self):
        if not (0 < self.voltage < 1000 and 0 <= self.soc <= 100 and abs(self.amps) < 4000
                and all(-100 <= t <= 200 for t in self.temps)
                and all(0 < v <= 6000 for v in self.cells)):
            raise ValueError("Out-of-range telemetry. Check profile and units.")

    def describe(self):
        faults = [self.labels[i] if i < len(self.labels) else f"unmapped bit {i}"
                  for i in range(self.mask.bit_length()) if self.mask & (1 << i)]
        temps = ", ".join(f"{v:.1f} °C" for v in self.temps) or "unavailable"
        return (f"{self.voltage:.3f} V     {self.amps:+.2f} A (+ discharge)     SOC {self.soc:g}%\n"
                f"Temperature   {temps}\n{self.detail}\nReported flags 0x{self.mask:X}   " +
                (", ".join(faults) or "none reported in this register") +
                f"\n{len(self.cells)} groups   •   spread {max(self.cells)-min(self.cells)} mV\n" +
                "   ".join(f"G{i} {v} mV" for i,v in enumerate(self.cells,1)))


def validate(protocol, count, unit):
    if protocol == JK:
        if not (1 <= unit <= 15 and 2 <= count <= 32):
            raise ValueError("JK PB requires RTU unit 1–15 and 2–32 groups")
    elif protocol in (link.JBD, link.DALY):
        link.request(protocol, count)
    else:
        raise ValueError("Select JBD, Daly or JK PB in Vehicle Identification")


def acquire(protocol, count, unit, send, read, stop):
    """One complete read. Abort on any inconsistent frame."""
    validate(protocol, count, unit)

    def check():
        if stop.is_set():
            raise ValueError("Stopped")

    def exact(n):
        data = bytearray()
        end = time.monotonic()+5
        while len(data) < n:
            check()
            block = read(n-len(data))
            if not block or time.monotonic() > end:
                raise ValueError("Incomplete or late data")
            data.extend(block)
        return bytes(data)

    def exchange(packet, n):
        check()
        send(packet)
        return exact(n)

    if protocol == link.JBD:
        header = exchange(bytes.fromhex("dd a5 03 00 ff fd 77"),4)
        if header[:3] != b"\xdd\x03\0" or header[3] < 23:
            raise ValueError("Unexpected JBD status")
        raw = exact(header[3]+3)
        body = raw[:-3]
        if raw[-1] != 119 or int.from_bytes(raw[-3:-1],"big") != (-sum(header[2:]+body)&65535):
            raise ValueError("Invalid JBD checksum or trailer")
        if body[21] != count or len(body) < 23 + 2*body[22]:
            raise ValueError("JBD group or probe count mismatch")
        voltage, current, remaining, full, cycles = struct.unpack_from(">HhHHH",body)
        if voltage == 65535 or current == -32768:
            raise ValueError("Invalid JBD telemetry")
        temps = tuple((v-2731)/10 for v in struct.unpack_from(f">{body[22]}H",body,23))
        cells = link.decode(protocol, exchange(link.request(protocol,count), 7+2*count), count)
        flags = int.from_bytes(body[16:18],"big")
        detail = (f"Cycles {cycles}   •   Remaining {remaining/100:g} Ah   •   Rated {full/100:g} Ah\n"
                  f"MOS flags 0x{body[20]:02X}   •   Balance words {body[12:16].hex()}   •   Version 0x{body[18]:02X}")
        return Sample(cells,voltage/100,-current/100,body[19],temps,flags,JBD_FLAGS,detail)

    if protocol == link.DALY:
        def query(cmd):
            q = bytes([165,64,cmd,8])+bytes(8)
            f = exchange(q+bytes([sum(q)%256]),13)
            if f[:4] != bytes([165,1,cmd,8]) or sum(f[:-1])%256 != f[-1]:
                raise ValueError("Daly response ID or checksum mismatch")
            return f[4:12]
        status = query(0x94)
        if status[0] != count:
            raise ValueError("Daly group count mismatch")
        voltage, _, current, soc = struct.unpack(">4H",query(0x90))
        if voltage == 65535 or current == 65535:
            raise ValueError("Unavailable Daly field")
        sensor = query(0x92) if status[1] else None
        temps = (sensor[0]-40,sensor[2]-40) if sensor else ()
        fault = query(0x98)
        cells = link.decode(protocol, exchange(link.request(protocol,count),13*((count+2)//3)),count)
        return Sample(cells,voltage/10,(current-30000)/10,soc/10,temps,
                      int.from_bytes(fault,"little"),DALY_FLAGS,"Temperature extrema (max, min)   •   98 raw "+fault.hex())

    def registers(offset, length):
        q = struct.pack(">BBHH",unit,3,offset,length)
        f = exchange(q+link.crc(q),5+length*2)
        if f[:3] != bytes([unit,3,length*2]) or f[-2:] != link.crc(f[:-2]):
            raise ValueError("JK PB address, byte count or CRC mismatch")
        return f[3:-2]
    cells = struct.unpack(">32H",registers(0x1200,32))
    if any(cells[count:]):
        raise ValueError("Unexpected active JK channels or unsupported padding")
    voltage, _, current, t1, t2, flags, balance, mode, soc = struct.unpack(">IIihhIhBB", registers(0x1290,12))
    return Sample(cells[:count],voltage/1000,-current/1000,soc,(t1/10,t2/10),flags,JK_FLAGS,
                  f"Balance mode {mode}   •   Balance current {balance} mA")


def monitor(config, stop, deliver):
    transport = link.open_port(*config[:3])
    with transport:
        send, read = ((transport.sendall,transport.recv) if config[0] == link.NETWORK
                      else (transport.write,transport.read))
        while not stop.is_set():
            sample = acquire(*config[3:],send,read,stop)
            if not stop.is_set():
                deliver(sample)
            stop.wait(2)
