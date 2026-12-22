"""Local decoder profiles. Imported records contain data only, never executable code."""
import json
import re
import time
import socket
import struct
from datetime import datetime, timezone
from decimal import Decimal

INTERFACES = {
    "USB-UART (TTL)": ("CP210x", "FTDI", "CH340", "Other USB-UART"),
    "RS-485": ("Isolated USB-RS485",),
    "RS-232": ("USB-RS232",),
    "SMBus": ("CP2112", "Uno bridge", "ESP32-C3 bridge", "EV2400", "Logic analyzer"),
    "I2C": ("Logic analyzer", "CP2112", "Uno bridge"),
    "CAN": ("SocketCAN", "CAN logger"),
}
IMPORT_ONLY = ("SMBus", "I2C")
EXAMPLE = dict(version=1, name="Example • synthetic four-byte payload", interface="USB-UART (TTL)",
               adapter="CP210x", rate="9600", size="4", address="", reference="Synthetic example only",
               rules="Voltage 0 u16le 0.001 V\nCurrent 2 i16le 0.01 A")
TYPES = {"u8":"B", "i8":"b"}
for bits, fmt in ((16,"h"),(32,"i")):
    for endian, order in (("le","<"),("be",">")):
        TYPES[f"u{bits}{endian}"] = order + fmt.upper()
        TYPES[f"i{bits}{endian}"] = order + fmt


def validate(p):
    if (not isinstance(p,dict) or set(p)!=set(EXAMPLE) or type(p["version"]) is not int or p["version"]!=1
            or any(not isinstance(v,str) or len(v)>4096 or "\0" in v for k,v in p.items() if k!="version")):
        raise ValueError("Expected a version 1 Studio profile")
    if not p["name"].strip() or p["adapter"] not in INTERFACES.get(p["interface"],()):
        raise ValueError("Check profile name, interface and adapter")
    for key,limit in (("size",8 if p["interface"]=="CAN" else 256),("rate",10000000)):
        if not re.fullmatch("[0-9]{1,8}",p[key]) or not 1<=int(p[key])<=limit:
            raise ValueError(f"Enter {key} from 1 to {limit}")
    if p["interface"] in (*IMPORT_ONLY,"CAN"):
        limit=0x7ff if p["interface"]=="CAN" else 0x7f
        if not re.fullmatch("[0-9a-fA-F]{1,3}",p["address"]) or int(p["address"],16)>limit:
            raise ValueError(f"Enter a hexadecimal address or ID up to {limit:X} without 0x")
    elif p["address"]:
        raise ValueError("Leave the address blank for serial payloads")
    fields={}
    for n,line in enumerate(p["rules"].splitlines(),1):
        parts=line.partition("#")[0].split()
        if not parts:
            continue
        if len(parts)!=5:
            raise ValueError(f"Line {n} requires name, offset, type, scale and unit")
        name,offset,kind,scale,unit=parts
        fmt=TYPES.get(kind)
        if (not fmt or not re.fullmatch("[0-9]{1,3}",offset) or int(offset)+struct.calcsize(fmt)>int(p["size"])
                or not re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,12})?",scale) or not Decimal(scale)
                or name in fields or len(fields)>=64 or len(name)>48 or len(unit)>20):
            raise ValueError(f"Line {n} has an invalid or duplicate field, offset, type or scale")
        fields[name]=(int(offset),fmt,Decimal(scale),unit)
    if not fields:
        raise ValueError("Define at least one decoder field")
    return fields


def decode(p, raw):
    fields=validate(p)
    if len(raw)>262144:
        raise ValueError("Capture exceeds 256 KiB")
    rows=[]
    for n,line in enumerate(raw.splitlines(),1):
        if not line.strip():
            continue
        try:
            payload=bytes.fromhex(line)
        except ValueError:
            raise ValueError(f"Line {n} requires hexadecimal payload bytes") from None
        if len(payload)!=int(p["size"]):
            raise ValueError(f"Line {n} has {len(payload)} bytes, expected {p['size']}")
        if len(rows)>=512:
            raise ValueError("Maximum 512 frames per capture")
        rows.append({k:struct.unpack_from(fmt,payload,off)[0]*scale
                     for k,(off,fmt,scale,unit) in fields.items()})
    if not rows:
        raise ValueError("Enter at least one complete frame")
    return rows


def report(p,before,after,origins):
    fields=validate(p)
    a=decode(p,before)
    b=decode(p,after) if after.strip() else []
    lines=["Protocol Studio • offline interpretation",datetime.now(timezone.utc).isoformat(),
           p["name"],f"{p['interface']} / {p['adapter']} / {p['rate']} / ID {p['address'] or '—'}",
           "Reference • "+p["reference"],"Comparison uses the last complete frame in each set.",
           "Field                     Before           After           Change    Unit"]
    for key,(_,_,_,unit) in fields.items():
        x=a[-1][key]
        y=b[-1][key] if b else None
        lines.append(f"{key:20} {x:>12f} {format(y,'f') if b else '—':>15} {format(y-x,'+f') if b else '—':>16}    {unit}")
    for title,origin,raw,rows in zip(("Before","After"),origins,(before,after),(a,b)):
        if rows:
            lines.extend(["",f"{title} • {origin} • {len(rows)} frames"])
            for line,row in zip(filter(str.strip,raw.splitlines()),rows):
                lines.append(line.strip()+"   |   "+"   ".join(f"{k}={v:f} {fields[k][3]}" for k,v in row.items()))
    lines.extend(["","Profile",json.dumps(p,ensure_ascii=False,indent=2),
                  "Check framing, checksum, units and hardware independently. This report cannot certify safety."])
    return "\n".join(lines)


def listen(p,port,stop):
    """Bounded RX only. Run in a worker. No application commands or automatic probes."""
    validate(p)
    deadline=time.monotonic()+5
    size=int(p["size"])
    if p["interface"] in IMPORT_ONLY or p["adapter"]=="CAN logger":
        raise ValueError("Import payloads from the external analyzer")
    if p["interface"]=="CAN":
        if not hasattr(socket,"AF_CAN"):
            raise ValueError("SocketCAN requires Linux")
        with socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
            bus.settimeout(.1)
            bus.bind((port,))
            frames=[]
            while not stop.is_set() and time.monotonic()<deadline and len(frames)<512:
                try:
                    data=bus.recv(16)
                except socket.timeout:
                    continue
                ident,length,raw=struct.unpack("=IB3x8s",data)
                if ident==int(p["address"],16) and length==size:
                    frames.append(raw[:size])
            return frames
    import serial
    bus=serial.Serial(None,int(p["rate"]),timeout=.1)
    bus.dtr=bus.rts=False
    bus.port=port
    with bus:
        data=bytearray()
        while not stop.is_set() and time.monotonic()<deadline and len(data)<512*size:
            data.extend(bus.read(min(256,512*size-len(data))))
    if len(data)%size:
        raise ValueError(f"Received {len(data)} bytes with an incomplete frame. Check length and framing.")
    return [bytes(data[i:i+size]) for i in range(0,len(data),size)]
