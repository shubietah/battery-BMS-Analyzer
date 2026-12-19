"""Standalone read-only I2C EEPROM acquisition. No programming or address scans."""
from hashlib import sha256

SIZES = {"24C%02d" % k: k*128 for k in (1,2,4,8,16,32,64,128,256,512)}
# External-programmer import, sizes in bytes, preserve original byte order.
EXTERNAL = {"25LC040":512, "M95640":8192, "93C66":512, "93C76":1024,
            "AK6440A":512, "AK6480A":1024, "AK93C45A":128, "BR9040":512,
            "S29190A":128, "S29194A":128, "S29220A":256, "S29394A":512}
ALL = {**SIZES, **EXTERNAL}


def layout(model, base):
    if model not in SIZES:
        raise ValueError("Use an external programmer and import BIN for this part")
    size = SIZES[model]
    banks = size // 256 if 512 <= size <= 2048 else 1
    if type(base) is not int or not 0x50 <= base <= 0x57 or base % banks:
        raise ValueError("Use a valid aligned 7-bit base address for this part")
    return size, banks


def chunks(model, base):
    size, banks = layout(model, base)
    for offset in range(0, size, 32):
        address = base + ((offset >> 8) & (banks - 1))
        pointer = offset.to_bytes(2, "big") if size >= 4096 else bytes([offset & 255])
        yield address, pointer, 32


def capture(model, base, adapter, stop, progress):
    size, _ = layout(model, base)
    first = bytearray()
    for attempt in range(2):
        offset = 0
        for address, pointer, length in chunks(model, base):
            if stop.is_set():
                raise InterruptedError("Read cancelled")
            data = adapter.eeprom_chunk(address, pointer, length)
            if not isinstance(data, bytes) or len(data) != length:
                raise IOError("Short read at 0x%04X" % offset)
            if attempt == 0:
                first.extend(data)
            elif data != first[offset:offset+length]:
                diff = next(i for i,b in enumerate(data) if first[offset+i] != b)
                raise IOError("Passes differ at 0x%04X. Check the part, fixture and supply." % (offset+diff))
            offset += length
            if offset % 512 == 0 or offset == size:
                progress(attempt * size + offset, 2 * size)
    return bytes(first)


def summary(model, data, origin):
    if len(data) != ALL[model]:
        raise ValueError("Expected %d bytes for %s, received %d" % (ALL[model], model, len(data)))
    lines = [origin, "%s    %d bytes" % (model, len(data)), "SHA-256  " + sha256(data).hexdigest()]
    if len(set(data)) == 1:
        lines.append("WARNING • uniform data. Check for a blank device or failed read.")
    elif len(data) >= 512 and data[:len(data)//2] == data[len(data)//2:]:
        lines.append("WARNING • identical halves. Check addressing and capacity.")
    lines.append("Two matching reads cannot confirm the chip type, wiring or firmware validity.")
    return "\n".join(lines)


def preview(data):
    return "\n".join("%04X   %s" % (i, data[i:i+16].hex(" ").upper()) for i in range(0, len(data), 16))


def program(model, base, data, backup, adapter, stop, progress, confirmed):
    """Program an isolated EEPROM in single-byte cycles. No retries after write errors."""
    from pathlib import Path
    import time
    if confirmed is not True or model not in SIZES or len(data) != SIZES[model]:
        raise ValueError("Confirm the part and exact image size")
    if len(set(data)) < 2:
        raise ValueError("Uniform images are unsuitable for restoration")
    original = capture(model, base, adapter, stop, lambda n,t: progress(n, t*3))
    with Path(backup).open("xb") as out:
        out.write(original)
    if Path(backup).read_bytes() != original:
        raise IOError("Backup verification failed")
    changed = 0
    size = len(data)
    for block, (address, pointer, length) in enumerate(chunks(model, base)):
        offset = block * length
        expected = data[offset:offset+length]
        if stop.is_set():
            raise InterruptedError("Stopped. The EEPROM may be partially written.")
        if expected != original[offset:offset+length]:
            for i, value in enumerate(expected):
                if stop.is_set():
                    raise InterruptedError("Stopped. The EEPROM may be partially written.")
                if value != original[offset+i]:
                    pos = (int.from_bytes(pointer, "big")+i).to_bytes(len(pointer),"big")
                    adapter.eeprom_byte(address, pos, value)
                    time.sleep(0.012)
                    changed += 1
            if adapter.eeprom_chunk(address, pointer, length) != expected:
                raise IOError("Verification failed at 0x%04X" % offset)
        if offset % 256 == 0 or offset + length == size:
            progress(size + offset + length, size * 3)
    final = capture(model, base, adapter, stop, lambda n,t: progress(2*t+n, 3*t))
    if final != data:
        raise IOError("Final image mismatch")
    return changed
