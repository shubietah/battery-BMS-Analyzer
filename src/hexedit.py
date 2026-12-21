"""Hex editing model shared by the Dyson PIC EEPROM editor and the Tools → EEPROM editor. No GUI here."""
import re


class HexBuffer:
    """An edited copy of a byte image. The original is kept so every change can be listed and undone."""

    def __init__(self, data):
        self.original = bytes(data)
        self.data = bytearray(data)

    def __len__(self):
        return len(self.data)

    def set_hex(self, offset, text):
        """Write hex bytes (e.g. '20', 'FF FF', 'DEADBEEF') at offset. Returns how many bytes changed."""
        if not 0 <= offset < len(self.data):
            raise ValueError("Offset 0x%X is outside 0x00–0x%X" % (offset, len(self.data) - 1))
        clean = re.sub(r"[\s,]", "", text.strip())
        if clean.lower().startswith("0x"):
            clean = clean[2:]
        if not clean or len(clean) % 2 or not re.fullmatch(r"[0-9A-Fa-f]+", clean):
            raise ValueError("Type whole hex bytes, for example 20 or FF FF")
        values = bytes.fromhex(clean)
        if offset + len(values) > len(self.data):
            raise ValueError("%d bytes from 0x%X run past the end (0x%X)" % (len(values), offset, len(self.data) - 1))
        self.data[offset:offset + len(values)] = values
        return len(values)

    def set_ascii(self, offset, text):
        raw = text.encode("ascii")
        return self.set_hex(offset, raw.hex())

    def fill(self, start, end, value):
        if not 0 <= start <= end < len(self.data) or not 0 <= value <= 255:
            raise ValueError("Range or value out of bounds")
        self.data[start:end + 1] = bytes([value]) * (end - start + 1)

    def revert(self, offset=None):
        if offset is None:
            self.data[:] = self.original
        else:
            self.data[offset] = self.original[offset]

    def changes(self):
        return [i for i in range(len(self.data)) if self.data[i] != self.original[i]]

    def changed(self, offset):
        return self.data[offset] != self.original[offset]

    def row(self, start, width=16):
        chunk = self.data[start:start + width]
        return ("%04X" % start, ["%02X" % b for b in chunk],
                "".join(chr(b) if 32 <= b < 127 else "." for b in chunk))

    def summary(self, limit=40):
        diff = self.changes()
        if not diff:
            return "No bytes changed."
        lines = ["%d byte(s) changed:" % len(diff)]
        lines += ["0x%04X  %02X → %02X" % (i, self.original[i], self.data[i]) for i in diff[:limit]]
        if len(diff) > limit:
            lines.append("… and %d more" % (len(diff) - limit))
        return "\n".join(lines)


def parse_offset(text):
    text = text.strip()
    if not text:
        raise ValueError("Enter an offset, for example 0x19")
    return int(text, 16) if text.lower().startswith("0x") or re.search("[a-fA-F]", text) else int(text, 16)
