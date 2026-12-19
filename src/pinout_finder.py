"""Live pinout finder for an unknown pack connector (READ-ONLY).

How it works
  1. Multimeter first. The technician measures every connector pad against the pack's negative terminal and types
     the voltages. classify_pad() sorts them: ground, pack+, bus-level (2-5.5 V: SMBus clock / data, enable or ID),
     thermistor / sense, or too high. Only bus-level pads are ever offered for the SDA / SCL leads.
  2. Candidate pairs. bus_pairs() lists every (SDA, SCL) order over the bus-level pads, with pairs that match a known
     pinout from the pinout database first.
  3. Live scan. Finder.step() makes one read-only attempt at SBS address 0x0B (word reads only, through ReadOnly,
     which refuses every write). It keeps going until two plausible, matching answers in a row lock the pinout.
     After `dwell` failed attempts on one pair it moves the suggestion to the next pair, so the technician just
     moves the two leads and watches. Each failure says what it most likely means.

Nothing here writes to the pack, changes an address, or drives a pad. An SMBus master pulls a line low when it
talks, so the bus leads must only ever touch pads that measured 2-5.5 V (never ground, pack+ or a higher pad).
Test on a real pack only after reading the safety notes in docs/PINOUT-FINDER.md.
"""
import itertools

SBS_PROBE = (0x09, 0x08, 0x0D, 0x18, 0x1A)   # Voltage, Temperature, RelativeSOC, DesignCapacity, SpecificationInfo
NAMES = {0x09: "Voltage", 0x08: "Temperature", 0x0D: "RelativeSOC", 0x18: "DesignCapacity", 0x1A: "SpecificationInfo"}

HINTS = {
    "no_ack": "No answer. Swap SDA and SCL, check the adapter ground is on the pack's ground pad, or wake the pack "
              "(many packs sleep until a charger voltage is seen on PACK+).",
    "bus_high": "Every read is 0xFFFF: the data line is floating. The SDA lead is probably on the wrong pad, or the "
                "pull-up resistors / level shifter are missing.",
    "bus_low": "Every read is 0x0000: a line is held low. STOP and move the leads: one may be on a ground or a held-low "
               "pad.",
    "noise": "Answers change between reads: loose contact or long leads. Hold the probes steady or shorten the wires.",
    "implausible": "The pack answers but the values make no sense (not a smart-battery gauge, or the wrong device).",
    "searching": "Plausible answer, confirming with a second read...",
    "locked": "Pinout confirmed: the pack answers consistently.",
}


class ReadOnly:
    """Wraps an adapter so the finder can only read. Any other call raises PermissionError."""
    _ALLOWED = ("read_word", "read_block", "probe", "name")

    def __init__(self, adapter):
        self._a = adapter

    def __getattr__(self, item):
        if item in self._ALLOWED:
            return getattr(self._a, item)
        raise PermissionError("the pinout finder is read-only (%s refused)" % item)


def classify_pad(volts, pack_volts=None):
    """Kind of a pad from its voltage to pack negative. Returns (kind, text)."""
    v = float(volts)
    if v < 0:
        return "check", "negative: the meter leads are reversed or this is not pack negative"
    if v < 0.3:
        return "gnd", "ground / pack- (adapter GND goes here)"
    if pack_volts and pack_volts > 5.5 and abs(v - pack_volts) <= max(0.5, 0.05 * pack_volts):
        return "pack+", "pack+ (never connect SDA/SCL here)"
    if 2.0 <= v <= 5.5:
        return "bus", "bus level 2-5.5 V: SMBus clock/data, enable or ID candidate"
    if 0.3 <= v < 2.0:
        return "sense", "0.3-2 V: thermistor or sense line (not SMBus)"
    return "high", "above 5.5 V: never connect a bus lead here"


def parse_pads(text):
    """'1=0, 2=12.4, 3=3.3' -> {1: 0.0, 2: 12.4, 3: 3.3}. Raises ValueError."""
    pads = {}
    for tok in (text or "").replace(";", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "=" not in tok:
            raise ValueError("write each pad as number=volts, e.g. 3=3.3")
        k, v = tok.split("=", 1)
        try:
            pin, volts = int(k.strip()), float(v.strip().lower().rstrip("v"))
        except ValueError:
            raise ValueError("cannot read %r: use number=volts" % tok)
        if pin < 1 or pin in pads:
            raise ValueError("pad %r is invalid or listed twice" % k.strip())
        pads[pin] = volts
    if not pads:
        raise ValueError("enter the measured pad voltages, e.g. 1=0, 3=3.3, 4=3.3, 9=12.4")
    return pads


def bus_pairs(pads, pack_volts=None, known=()):
    """Ordered (sda, scl) candidates over bus-level pads. Pairs matching a known pinout (dict with 'map') first."""
    kinds = {p: classify_pad(v, pack_volts)[0] for p, v in pads.items()}
    bus = sorted(p for p, k in kinds.items() if k == "bus")
    pairs = list(itertools.permutations(bus, 2))
    preferred = []
    for row in known:
        m = row.get("map", {})
        sda = [p for p, s in m.items() if s == "D"]
        scl = [p for p, s in m.items() if s == "C"]
        if sda and scl and (sda[0], scl[0]) in pairs and (sda[0], scl[0]) not in preferred:
            preferred.append((sda[0], scl[0]))
    rest = [p for p in pairs if p not in preferred]
    gnd = sorted(p for p, k in kinds.items() if k == "gnd")
    return [{"sda": a, "scl": b, "gnd": gnd[0] if gnd else None, "known": (a, b) in preferred}
            for a, b in preferred + rest]


def plausible(vals):
    """vals: {cmd: raw}. True when the words look like a real smart battery."""
    v, t, soc, cap = vals.get(0x09), vals.get(0x08), vals.get(0x0D), vals.get(0x18)
    if v is None or not 2500 <= v <= 60000:
        return False
    ok_t = t is not None and 2330 <= t <= 3530            # 0.1 K: -40 .. 80 degC
    ok_soc = soc is not None and 0 <= soc <= 100
    ok_cap = cap is None or 100 <= cap <= 40000
    return (ok_t or ok_soc) and ok_cap


def classify(vals, errors):
    """One attempt -> state name (see HINTS)."""
    if not vals:
        return "no_ack"
    raws = list(vals.values())
    if all(r == 0xFFFF for r in raws):
        return "bus_high"
    if all(r == 0 for r in raws):
        return "bus_low"
    return "searching" if plausible(vals) else "implausible"


class Finder:
    """Call step() repeatedly (about once a second). It never writes."""

    def __init__(self, adapter, candidates=None, dwell=5):
        self.a = ReadOnly(adapter)
        self.candidates = list(candidates or [])
        self.idx = 0
        self.dwell = max(1, dwell)
        self.fails = 0
        self.prev = None
        self.attempts = 0
        self.locked = None

    @property
    def candidate(self):
        return self.candidates[self.idx] if self.candidates else None

    def read_once(self):
        vals, errors = {}, []
        for cmd in SBS_PROBE:
            try:
                vals[cmd] = self.a.read_word(cmd) & 0xFFFF
            except Exception as e:  # noqa: BLE001  (a NACK is the normal answer of a wrong pinout)
                errors.append("%s: %s" % (NAMES[cmd], e))
                if cmd == 0x09:
                    return {}, errors
        return vals, errors

    def step(self):
        self.attempts += 1
        tried = self.candidate
        vals, errors = self.read_once()
        state = classify(vals, errors)
        moved = False
        if state == "searching":
            stable = (self.prev is not None and abs(vals[0x09] - self.prev[0x09]) <= max(150, self.prev[0x09] * 0.05)
                      and vals.get(0x18) == self.prev.get(0x18) and vals.get(0x1A) == self.prev.get(0x1A))
            if stable:
                state = "locked"
                self.locked = {"candidate": self.candidate, "values": vals, "chip": self.identify()}
            self.prev = vals
            self.fails = 0
        else:
            if self.prev is not None and state == "implausible":
                state = "noise"
            self.prev = None
            self.fails += 1
            if self.candidates and self.fails >= self.dwell and state != "bus_low":
                self.idx = (self.idx + 1) % len(self.candidates)
                self.fails = 0
                moved = True
        return {"state": state, "hint": HINTS[state], "values": vals, "errors": errors,
                "tried": tried, "candidate": self.candidate, "moved": moved, "attempt": self.attempts,
                "locked": self.locked if state == "locked" else None}

    def identify(self):
        """Chip / pack names from the standard SBS strings, if the adapter can read blocks."""
        out = {}
        for cmd, key in ((0x20, "manufacturer"), (0x21, "device"), (0x22, "chemistry")):
            try:
                out[key] = bytes(self.a.read_block(cmd)).decode("ascii", "replace").strip("\x00 ")
            except Exception:  # noqa: BLE001
                out[key] = ""
        try:
            import bms_profiles
            out["profile"] = bms_profiles.suggest(out.get("device", "")) or ""
        except Exception:  # noqa: BLE001
            out["profile"] = ""
        return out


def pinout_text(candidate, pads, pack_volts=None):
    """The confirmed pinout in the database notation, e.g. -1,D3,C4,+9."""
    m = {}
    pack = pack_volts or (max(pads.values()) if pads else None)
    for p, v in pads.items():
        kind = classify_pad(v, pack)[0]
        m[p] = {"gnd": "-", "pack+": "+", "sense": "T"}.get(kind, "?")
    m[candidate["sda"]] = "D"
    m[candidate["scl"]] = "C"
    return ",".join("%s%d" % (m[p], p) for p in sorted(m))
