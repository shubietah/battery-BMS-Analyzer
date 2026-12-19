"""Diagnostic files, offset measurements and authorized service status."""
from pathlib import Path
import hashlib
import math
import re
import struct
import time
from bms_profiles import BLOCK, LEGACY, check

CHEM = (
    ("0100","A&TB","LGR186500U","LCO"), ("0207","A01","ALPBA002","NMC"),
    ("1318","360FLY","PR-932231","LCO"), ("0404","A123","APR18560M1","LFP"),
    ("0434","A123","26650M1B","LFP"), ("0440","A123","ANR26650M1-B","LFP"),
    ("0453","A123","ANR26650M1-B","LFP • consult TI"), ("0465","A123","ANR26650M1-B","LFP"),
    ("0400","A123 Systems","26650A","LFP"), ("6105","A123 Systems","A123_Pack","NiMH"),
    ("6111","A123 Systems","A123","NiMH"), ("0439","AA Portable Power","LFP-18650-1500","LFP"),
    ("0451","AAPortable","26650","LFP"), ("0456","AAPortable","8790160","LFP"),
    ("6116","ABS","62D12000_InVista","NiMH"), ("6117","ABS","BPI-50C5500_InVista","NiMH"),
    ("0807","Acebel","ECFV1260","Lead acid"), ("2151","Advanced Electronics Energy","AE18650C-26","NMC"),
    ("0131","AEnergy","AE1004765","LCO"), ("0222","AEnergy","AE583696PM1HR","NMC"),
)
DESIGN = {"BQ4050":0x444D, "BQ78350-R1":0x45CC}
LABELS = ("Capacity mAh","Energy cWh","Design voltage mV")


def chemistry(query):
    matches = ["   ".join(row) for row in CHEM if query.casefold().strip() in " ".join(row).casefold()]
    return "TI reference examples only. Confirm against the current bqStudio library.\n" + "\n".join(matches or ["No local match"])


def errors(measured, reference, zero):
    values = tuple(float(v) for v in (measured,reference,zero))
    if not all(math.isfinite(v) and abs(v) <= 10**8 for v in values):
        raise ValueError("Use finite readings in mV or mA")
    measured, reference, zero = values
    return measured-reference, measured-zero-reference


def calibration(text):
    fields = [x.strip() for x in text.split(",")]
    if len(fields)!=5:
        raise ValueError("Expected gauge mV, meter mV, gauge mA, meter mA, zero-load gauge mA")
    v,_ = errors(fields[0],fields[1],0)
    i,residual = errors(*fields[2:])
    return ("Bench measurements only. No coefficients sent.\nVoltage error %+.3f mV\nCurrent error %+.3f mA\n"
            "Zero-load board offset estimate %+.3f mA\nResidual current error after offset %+.3f mA"
            % (v,i,float(fields[4]),residual))


def commands(text):
    """Our text subset only. Never evaluate a file as Python or forward raw frames."""
    seq = []
    for n, line in enumerate(text.splitlines(),1):
        line = line.split("#",1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"READ_WORD\s+0x([0-9A-Fa-f]{2})",line)
        if not m or int(m[1],16) not in range(0x08,0x1D) or len(seq)>=64:
            raise ValueError("Unsupported SMB operation on line %d. No commands sent." % n)
        seq.append(int(m[1],16))
    if not seq:
        raise ValueError("No supported read commands")
    return seq


def run_commands(text, adapter):
    codes = commands(text)
    return "\n".join("0x%02X   0x%04X" % (cmd,adapter.read_word(cmd)) for cmd in codes)


def design(model, raw):
    if model not in DESIGN or len(raw)!=6:
        raise ValueError("Choose BQ4050 or BQ78350-R1 and supply six design bytes")
    values = struct.unpack("<HHH",raw)
    if any(v>32767 for v in values) or (model=="BQ78350-R1" and values[2]>5000):
        raise ValueError("Out of range. Verify chip, layout and offset.")
    return values


def patch(model, data, offset, values):
    if offset<0 or offset+6>len(data):
        raise ValueError("Invalid file offset")
    design(model,data[offset:offset+6])
    if len(values)!=3 or any(type(v) is not int or not 0<=v<=32767 for v in values):
        raise ValueError("Enter three valid integer fields")
    raw = struct.pack("<HHH",*values)
    design(model,raw)
    return data[:offset]+raw+data[offset+6:]


def load_dump(path):
    path = Path(path)
    if path.suffix.lower() not in (".dfi",".bin") or not 0<path.stat().st_size<=2**20:
        raise ValueError("Expected a raw DFI or BIN up to 1 MiB")
    return path.read_bytes()


def export_copy(path,data):
    with open(path,"xb") as output:
        output.write(data)
    if Path(path).read_bytes()!=data:
        raise IOError("Could not verify the new copy")
    return hashlib.sha256(data).hexdigest()


def state(adapter,model):
    if model in LEGACY:
        value = check(adapter.read_word(0x54),16)
        return {3:"SEALED",2:"UNSEALED",0:"FULL ACCESS"}.get((value>>13)&3,"unknown")
    if model in BLOCK:
        value = check(adapter.read_mac_block(0x54),32)
        return {3:"SEALED",2:"UNSEALED",1:"FULL ACCESS"}.get((value>>8)&3,"unknown")
    raise ValueError("Use the OEM tool for this controller")


def reseal(adapter,model,confirmed):
    if confirmed is not True or model not in (*BLOCK,*LEGACY):
        raise ValueError("Unsupported profile or missing confirmation")
    if adapter.read_block(0x21).decode("ascii").strip("\0 ").upper()!=model:
        raise ValueError("Exact DeviceName required")
    before = state(adapter,model)
    if before not in ("UNSEALED","FULL ACCESS"):
        raise ValueError("No recognized open session")
    adapter.write_mac_word(0x20 if model in LEGACY else 0x30)
    time.sleep(0.2)
    if state(adapter,model)!="SEALED":
        raise IOError("Seal was not confirmed")
    return "SEALED • verified by read-back"


def gpio_inventory():
    import hid
    items=[]
    for dev in hid.enumerate():
        product = dev.get("product_string") or ""
        if "usbtogpio" in re.sub("[^a-z0-9]","",product.casefold()) or dev.get("vendor_id")==0x0451:
            items.append("%04X:%04X  %s" % (dev["vendor_id"],dev["product_id"],product or "TI HID candidate"))
    return ("TI HID inventory only. Verify the model in the vendor tool. No bus commands sent.\n"
            + "\n".join(sorted(set(items)) or ["No matching HID descriptors"]))
