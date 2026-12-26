"""Read-only SBS presence checks. Never scan addresses or infer connector safety."""
from bms_sbs import REGS, read_all

PROBE = {reg[0]: reg for reg in REGS if reg[0] in (9, 13, 8)}
REST = tuple(r for r in REGS if r[0] not in PROBE)


def probe(adapter, active=lambda: True, on_error=lambda reason: None):
    """Require plausible voltage and an independent charge or temperature word."""
    rows = []
    for cmd in (9, 13, 8):
        if not active():
            return []
        row = read_all(adapter,[PROBE[cmd]])[0]
        rows.append(row)
        if cmd == 9 and (not row["ok"] or not 1000 <= row["raw"] < 65535):
            on_error(row.get("err") or "No plausible voltage")
            return []
    soc, temp = rows[1:]
    if rows[0]["raw"] == soc["raw"] == temp["raw"]:
        return []
    if (soc["ok"] and 0 <= soc["raw"] <= 100) or (temp["ok"] and 2000 <= temp["raw"] <= 4000):
        return rows
    on_error(soc.get("err") or temp.get("err") or "Voltage received, waiting for independent SBS response")
    return []


class Presence:
    """Debounce acquisition, require a second stable voltage, rearm after loss."""
    def __init__(self):
        self.voltage = None
        self.present = False
        self.attempts = 0

    def update(self, rows):
        self.attempts += 1
        previous = self.voltage
        self.voltage = rows[0]["raw"] if rows else None
        was_present = self.present
        self.present = bool(rows and previous is not None and
                            abs(self.voltage-previous) <= max(150,previous*.05))
        return self.present and not was_present
