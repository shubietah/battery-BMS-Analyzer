"""battery-BMS-Analyzer — pack-connector pinout lookup + chip-name database (own data, user-contributable).

NO vendor data is shipped: data/pinouts.txt and data/chips.txt contain format notes only. Entries come from the
user (pinouts.user.txt / chips.user.txt next to the app, local, gitignored) or from reviewed pull requests that name
a source (service manual or a measurement). A wrong pinout can short a pack — always confirm with a multimeter on the
DISCONNECTED connector before wiring.

Pinout notation:  <symbol><pin>, comma separated.   - GND   + Vbat   C clock (SCL)   D data (SDA)
                  T thermistor   E battery-enable   ? unknown   X gap / missing pin.   Example: -1,T4,D6,C7,+9
"""
import os
import sys

SYMBOLS = {"-": "GND", "+": "Vbat", "C": "Clock (SMBus SCL)", "D": "Data (SMBus SDA)", "T": "Thermistor / safety", "E": "Battery enable (BE) / system present", "?": "Unknown (not identified)", "X": "Gap / missing"}


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def data_dir():
    """Shipped data: inside the bundle when packaged, ../data from source."""
    if getattr(sys, "frozen", False):
        return os.path.join(getattr(sys, "_MEIPASS", app_dir()), "data")
    return os.path.join(app_dir(), "data")


def parse_pinout(text, pins=None):
    """-> {'pins': N, 'map': {pin: symbol}, 'warnings': [..]}. Raises ValueError with a clear message."""
    toks = [t.strip() for t in (text or "").replace(";", ",").split(",") if t.strip()]
    if not toks:
        raise ValueError("enter a pinout like  -1,T4,D6,C7,+9")
    m = {}
    for t in toks:
        sym, num = t[0].upper(), t[1:].strip()
        if sym not in SYMBOLS:
            raise ValueError("unknown symbol %r in %r (use - + C D T E ? X)" % (t[0], t))
        if not num.isdigit() or int(num) < 1:
            raise ValueError("pin number missing or invalid in %r" % t)
        n = int(num)
        if n in m:
            raise ValueError("pin %d is listed twice" % n)
        m[n] = sym
    top = max(m)
    if pins is not None:
        pins = int(pins)
        if pins < top:
            raise ValueError("pin %d is beyond the %d-pin connector" % (top, pins))
    else:
        pins = top
    warn = []
    syms = set(m.values())
    for need, name in (("-", "GND"), ("C", "clock"), ("D", "data")):
        if need not in syms:
            warn.append("no %s pin listed" % name)
    for s_ in "CD-+":
        if list(m.values()).count(s_) > 1 and s_ in "CD":
            warn.append("more than one %s pin listed" % SYMBOLS[s_])
    return {"pins": pins, "map": m, "warnings": warn}


def describe(p):
    """Plain wiring text for a parsed pinout, in pin order."""
    lines = []
    for n in sorted(p["map"]):
        lines.append("pin %d: %s" % (n, SYMBOLS[p["map"][n]]))
    return lines


def hookup(p):
    """The three wires for the SMBus adapter: which connector pin goes to SDA / SCL / GND."""
    inv = {}
    for n, s_ in p["map"].items():
        inv.setdefault(s_, []).append(n)
    def pick(sym):
        return ", ".join(str(x) for x in sorted(inv.get(sym, []))) or "not listed"
    return "Adapter SDA -> pin %s   |   SCL -> pin %s   |   GND -> pin %s" % (pick("D"), pick("C"), pick("-"))


def ascii_diagram(p):
    """Small text drawing: pin numbers over symbols."""
    n = p["pins"]
    nums = " ".join("%2d" % i for i in range(1, n + 1))
    syms = " ".join(" %s" % (p["map"].get(i, ".")) for i in range(1, n + 1))
    return nums + "\n" + syms + "\n(" + ", ".join("%s=%s" % (k, v.split(" (")[0]) for k, v in SYMBOLS.items()) + ", .=unused)"


# ---- database files ------------------------------------------------------------------------------
def _norm(s):
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def _read_rows(path, ncols):
    rows = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            for raw in f:
                line = raw.strip()
                if not line or line[0] in "#;":
                    continue
                parts = [x.strip() for x in line.split(";")]
                if len(parts) >= ncols - 1:
                    rows.append(parts + [""] * (ncols - len(parts)))
    return rows


def user_path(name):
    return os.path.join(app_dir(), name)


def load_pinouts():
    """-> list of {'brand','part','pins','pinout','note','source'} (user rows first so they override shipped ones)."""
    out = []
    for src, path in (("mine", user_path("pinouts.user.txt")), ("shipped", os.path.join(data_dir(), "pinouts.txt"))):
        for r in _read_rows(path, 5):
            out.append({"brand": r[0], "part": r[1], "pins": r[2], "pinout": r[3], "note": r[4], "source": src})
    return out


def find_pinout(rows, brand, part):
    """Exact part match first (ignoring case/spaces/dashes), then 'contains'. Brand narrows if given."""
    p = _norm(part)
    if not p:
        return []
    cand = [r for r in rows if not brand or _norm(r["brand"]) == _norm(brand) or _norm(brand) in ("all", "any")]
    exact = [r for r in cand if _norm(r["part"]) == p]
    return exact or [r for r in cand if p in _norm(r["part"]) or _norm(r["part"]) in p and _norm(r["part"])]


def add_pinout(brand, part, pins, pinout, note="", path=None):
    """Validate and add/replace one row in the user's own database. Returns 'added' or 'replaced'."""
    parse_pinout(pinout, pins)
    if not brand.strip() or not part.strip():
        raise ValueError("brand and part number are required")
    for fld in (brand, part, note):
        if ";" in fld or "\n" in fld:
            raise ValueError("do not use ';' or line breaks in the fields")
    path = path or user_path("pinouts.user.txt")
    new = "%s ; %s ; %s ; %s ; %s" % (brand.strip(), part.strip(), str(pins).strip(), pinout.strip().replace(" ", ""), note.strip())
    lines, replaced = [], False
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    for i, raw in enumerate(lines):
        s_ = raw.strip()
        if not s_ or s_[0] in "#;":
            continue
        a = [x.strip() for x in s_.split(";")]
        if len(a) >= 2 and _norm(a[0]) == _norm(brand) and _norm(a[1]) == _norm(part):
            lines[i], replaced = new, True
            break
    if not replaced:
        if not lines:
            lines = ["# My pack-connector pinouts (local, never uploaded).  brand ; part ; pins ; pinout ; note"]
        lines.append(new)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return "replaced" if replaced else "added"


def load_chips():
    out = []
    for src, path in (("mine", user_path("chips.user.txt")), ("shipped", os.path.join(data_dir(), "chips.txt"))):
        for r in _read_rows(path, 3):
            out.append({"part": r[0], "chip": r[1], "note": r[2], "source": src})
    return out


def find_chip(rows, part):
    p = _norm(part)
    if not p:
        return None
    for r in rows:
        if _norm(r["part"]) == p:
            return r
    return None


def add_chip(part, chip, note="", path=None):
    if not part.strip() or not chip.strip():
        raise ValueError("part number and chip name are required")
    for fld in (part, chip, note):
        if ";" in fld or "\n" in fld:
            raise ValueError("do not use ';' or line breaks in the fields")
    path = path or user_path("chips.user.txt")
    new = "%s ; %s ; %s" % (part.strip(), chip.strip(), note.strip())
    lines, replaced = [], False
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    for i, raw in enumerate(lines):
        s_ = raw.strip()
        if s_ and s_[0] not in "#;" and _norm(s_.split(";")[0]) == _norm(part):
            lines[i], replaced = new, True
            break
    if not replaced:
        if not lines:
            lines = ["# My pack part number -> gauge chip names (local, never uploaded).  part ; chip ; note"]
        lines.append(new)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return "replaced" if replaced else "added"


CONNECTOR_HELP = (
    "LAPTOP BATTERY CONNECTOR - read this before wiring\n\n"
    "1. Verify with a multimeter on the DISCONNECTED connector. Pinouts below are community-sourced and unverified; "
    "a wrong pin can short the pack (heat, fire).\n"
    "2. Find GND first: the outer pins are usually pack-negative and are continuous with each other. Pack-positive is "
    "often two or three pins joined together at the other end.\n"
    "3. The SMBus pair (SDA/SCL) are usually two adjacent middle pins that read a high resistance to ground "
    "(roughly 0.5-1 Mohm) on a meter. T is a thermistor (a resistor to GND that changes with temperature). Battery-enable "
    "(BE) or system-present lines usually read open. Gaps in the connector (X) are keying, not pins.\n"
    "4. Wire only GND, SDA and SCL from the adapter. Do not connect adapter power to the pack unless a wake supply "
    "is intentionally used (see the Charge tab).\n"
    "5. Many laptops lock the gauge with a vendor-specific scheme. If the gauge does not answer, that is not proof of "
    "a wrong pinout.\n\n"
    "FINDING THE PINS WITH A MULTIMETER (procedure paraphrased from the NLBA user manual, laptopu.ro; verify on your pack):\n"
    "  a. Set the meter to DIODE mode. Red probe on the first pin, black on the next pin.\n"
    "  b. A reading of about 0.5-0.8 means red is on GND and black is on one of the SMBus lines (clock or data - not told which).\n"
    "  c. Any other reading: keep red where it is and step black along the connector to the opposite end. Still nothing: put red "
    "on the last pin and step black inward. GND is usually on the outer edge; many packs tie the first two pins together and the "
    "last two together (Apple packs often three at each end).\n"
    "  d. Connect the adapter and read the registers. If the gauge answers, the pins are right; if not, swap clock and data.\n"
    "  e. VBAT is usually opposite GND: check GND-to-VBAT voltage. No voltage: connect each remaining pin to GND one at a time "
    "(TEST pins) and re-check. Still nothing: the pack may be in fault or over-discharged - see the wake supply on the Charge tab.\n\n"
    "Sources (facts only, pin orders as listed there, nothing verified by this project):\n"
    "  PackProbe - https://powercartel.com/projects/packprobe/battery-connection/\n"
    "  pinouts.ru ThinkPad battery - https://pinouts.ru/Power/thinkpad_battery.shtml\n"
    "  NLBA user manual (procedure above) - https://www.laptopu.ro/Download/Manual/Manual_NLBA.pdf\n"
    "  laptopu.ro community thread - https://www.laptopu.ro/community/other-laptop-battery-brand/more-battery-pinouts-including-corrections-please-update/\n"
    "Found a correction, or measured a new pack? Use Add to my database. Rows stay on your computer in "
    "pinouts.user.txt; to share them, open a pull request naming your source or measurement.")
