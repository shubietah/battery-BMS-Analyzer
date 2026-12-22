#!/usr/bin/env python3
"""Draw the service-board PROPOSAL diagrams (docs/service-board/img/*.svg).

Plain SVG, no dependencies. Run: python3 docs/service-board/make_diagrams.py

These are DESIGN-PROPOSAL drawings (key sections, simplified). They are not a released, tested schematic: values marked
"TBD" are set during the bench design review. Part numbers are real catalogue parts chosen for the proposal.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
os.makedirs(OUT, exist_ok=True)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- block diagram (plain SVG)
def block_diagram():
    W, H = 1240, 860
    e = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
         'font-family="Segoe UI,Arial,sans-serif" font-size="13">' % (W, H, W, H),
         '<defs><marker id="a" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
         '<path d="M0 0 L10 4 L0 8 z" fill="#374151"/></marker></defs>',
         '<rect width="100%" height="100%" fill="#fff"/>',
         '<text x="20" y="30" font-size="20" font-weight="bold" fill="#111827">Shubietah battery service board — block diagram (PROPOSAL, not built or tested)</text>',
         '<text x="20" y="52" fill="#6b7280">Red = power path · blue = SMBus / I²C · orange = hardware safety chain (works without the MCU) · grey = control/measure</text>']

    def box(x, y, w, h, title, lines=(), fill="#f3f4f6", stroke="#374151"):
        e.append('<rect x="%d" y="%d" width="%d" height="%d" rx="8" fill="%s" stroke="%s" stroke-width="1.6"/>' % (x, y, w, h, fill, stroke))
        e.append('<text x="%d" y="%d" font-weight="bold" text-anchor="middle" fill="#111827">%s</text>' % (x + w / 2, y + 19, esc(title)))
        for i, l in enumerate(lines):
            e.append('<text x="%d" y="%d" text-anchor="middle" font-size="11.5" fill="#4b5563">%s</text>' % (x + w / 2, y + 37 + 14 * i, esc(l)))

    def line(pts, col="#374151", wdt=2.2, arrow=True, dash=False, label=None, lx=0, ly=-6):
        d = "M" + " L".join("%d %d" % p for p in pts)
        e.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s%s/>' % (
            d, col, wdt, ' marker-end="url(#a)"' if arrow else "", ' stroke-dasharray="6 4"' if dash else ""))
        if label:
            x, y = pts[0]
            e.append('<text x="%d" y="%d" font-size="11" fill="%s">%s</text>' % (x + lx, y + ly, col, esc(label)))

    R, B, O, G = "#dc2626", "#2563eb", "#d97706", "#6b7280"
    # power input
    box(20, 90, 170, 92, "DC input 12–24 V", ["laptop adapter 20 V / ≥3.25 A", "5.5×2.5 barrel or XT30", "TVS SMBJ28A"], "#fef2f2", R)
    box(225, 90, 185, 92, "Input eFuse TPS26630", ["reverse-polarity B-FET", "OVP cut-off ≈26 V", "ILIM 3.5 A, latch-off"], "#fef2f2", R)
    line([(190, 136), (223, 136)], R, 3)
    # aux rails
    box(225, 210, 185, 78, "Aux rails", ["TPS54202 → 12 V (fan, op-amps)", "TPS54202 → 5 V → 3.3 V LDO", "TLV75533"], "#f9fafb")
    line([(317, 182), (317, 208)], R, 2)
    # charge source
    box(450, 90, 220, 108, "Charge source LM51772", ["4-switch buck-boost, I²C 0x6A", "VOUT 2.5–25.5 V (10/20 mV steps)", "ILIM 0.25–3.0 A via 20 mΩ (I²C DAC)", "hard VOUT/ILIM by resistors too"], "#fef2f2", R)
    line([(410, 136), (448, 136)], R, 3)
    box(450, 218, 220, 78, "Wake path LT3092", ["200 mA-max current source", "50 / 100 / 200 mA steps", "for gauge wake (app ≤ 0.5 A)"], "#fff7ed", R)
    line([(560, 198), (560, 216)], R, 2)
    box(710, 90, 175, 92, "Back-feed LM74700-Q1", ["ideal diode + N-FET", "EN = CHG_EN (safety-gated)", "pack can't feed converter"], "#fef2f2", R)
    line([(670, 136), (708, 136)], R, 3)
    line([(670, 256), (905, 256), (905, 140)], R, 2, label="wake current joins CHG node", lx=20, ly=-6)
    # pack port
    box(925, 90, 295, 150, "Pack port switch TPS48110-Q1", ["back-to-back N-FETs (blocks both ways when OFF)", "short-circuit trip 4 µs · 2-level OCP", "OV / UV / remote over-temp, latch-off", "EN driven ONLY by the hardware safety chain", "+ 4 A fast fuse · TVS · INA228 (pack side)"], "#fef2f2", R)
    line([(885, 136), (923, 136)], R, 3)
    box(1000, 300, 220, 92, "PACK terminals", ["PACK+ / PACK− 4 mm posts", "SDA · SCL · T (thermistor)", "keyed 5-pin service lead"], "#ecfdf5", "#047857")
    line([(1110, 240), (1110, 298)], R, 3, label="PACK+ (fused)", lx=8, ly=30)
    # e-load
    box(925, 430, 295, 120, "Electronic load (discharge)", ["2 channels × 1.5 A, IXTH75N10L2 linear FETs", "OPA2192 CC loop, 0.2 Ω 5 W sense each", "MCP4728 DAC sets current · ≤ 60 W total", "heatsink + 60 mm PWM fan + 2 NTC + 80 °C cut-out"], "#fef2f2", R)
    line([(940, 240), (940, 428)], R, 3, label="switched pack node", lx=-118, ly=90)
    # measurement
    box(640, 330, 230, 92, "Measurement", ["INA228 20-bit V/I/P/charge (pack side)", "ALERT → hardware fault latch", "ADC: NTCs, SDA/SCL volts, VIN, polarity"], "#f3f4f6")
    line([(998, 330), (872, 360)], G, 1.6)
    # SMBus guard
    box(640, 470, 230, 106, "SMBus / I²C guard", ["2× 60 V 2N7002 isolating level shift", "pull-ups via diodes (no back-feed)", "window comparator: line > 6 V = FAULT", "+ series PTC / TVS per line"], "#eff6ff", B)
    line([(872, 520), (1000, 370)], B, 2.2, label="SDA/SCL", lx=10, ly=0)
    # MCU
    box(330, 420, 250, 150, "RP2040 control MCU", ["core 1: 1 kHz safety loop, pets watchdog", "core 0: USB, SCPI, bridge protocol", "I²C0: LM51772, INA228, DAC (local bus)", "I²C1: pack SMBus (via guard)", "flash: limits + calibration (CRC)"], "#f5f3ff", "#6d28d9")
    line([(580, 520), (638, 520)], B, 2.2)
    line([(580, 470), (638, 380)], G, 1.6)
    line([(520, 420), (545, 300)], G, 1.6, dash=True, label="I²C0 · wake select", lx=-20, ly=-40)
    # USB
    box(20, 430, 220, 120, "USB to the PC (isolated)", ["ADuM3160 full-speed USB isolator", "composite device = 3 virtual COM ports:", "COM-A bridge (V/R/B/W/A/G/H)", "COM-B SCPI power supply", "COM-C SCPI electronic load"], "#f5f3ff", "#6d28d9")
    line([(240, 490), (328, 490)], "#6d28d9", 2.2)
    # safety chain
    box(20, 640, 560, 150, "Hardware safety chain (independent of firmware)", [
        "SAFE = E-STOP closed AND watchdog OK (TPS3431) AND fault latch clear (74LVC1G74)",
        "fault latch SET by: INA228 ALERT (over-current/over-voltage), TPS48110 FLT_I/FLT_T,",
        "heatsink NTC comparator, 80 °C bimetal cut-out, SDA/SCL > 6 V, pack reversed, VIN fault",
        "CHG_EN = SAFE AND charge AND NOT load ;  LOAD_EN = SAFE AND load AND NOT charge",
        "SAFE low → port switch OFF, LM74700 OFF, LM51772 EN low, DAC inputs clamped to 0 V",
        "latch clears only by a deliberate MCU pulse AND the cause gone · power-up state = all OFF"], "#fffbeb", O)
    line([(580, 700), (925, 700), (925, 552)], O, 2.4, label="LOAD_EN", lx=10, ly=-6)
    line([(580, 670), (790, 670), (790, 184)], O, 2.4, label="CHG_EN", lx=10, ly=-6)
    line([(580, 730), (1060, 730), (1060, 242)], O, 2.4, label="PORT_EN", lx=300, ly=-6)
    box(640, 740, 300, 80, "Front panel", ["mushroom E-STOP (latching, cuts SAFE)", "LEDs: power · charge · load · FAULT", "fuse holder · fan grille"], "#f9fafb")
    e.append('</svg>')
    with open(os.path.join(OUT, "block_diagram.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join(e))


# ---------------------------------------------------------------- schematic sections (plain SVG, hand-placed)
class Sch:
    """Tiny schematic symbol set. Coordinates in px. Every symbol returns its pin coordinates."""
    INK, NOTE = "#111827", "#92400e"

    def __init__(self, title, w=1200, h=640, sub="", dx=0):
        self.w, self.h = w, h
        self.e = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
                  'font-family="Segoe UI,Arial,sans-serif" font-size="12">' % (w, h, w, h),
                  '<rect width="100%" height="100%" fill="#fff"/>',
                  '<text x="20" y="30" font-size="17" font-weight="bold" fill="#111827">%s</text>' % esc(title)]
        if sub:
            self.e.append('<text x="20" y="50" fill="#6b7280">%s</text>' % esc(sub))
        self.e.append('<g transform="translate(%d,0)">' % dx)

    def _p(self, d, col=None, w=1.6, fill="none"):
        self.e.append('<path d="%s" fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (d, fill, col or self.INK, w))

    def text(self, x, y, t, anchor="start", size=12, col=None, bold=False):
        for i, ln in enumerate(t.split("\n")):
            self.e.append('<text x="%d" y="%d" text-anchor="%s" font-size="%s" fill="%s"%s>%s</text>' % (
                x, y + i * (size + 3), anchor, size, col or self.INK, ' font-weight="bold"' if bold else "", esc(ln)))

    def wire(self, *pts, col=None, w=1.6):
        self._p("M" + " L".join("%d %d" % p for p in pts), col, w)

    def dot(self, x, y):
        self.e.append('<circle cx="%d" cy="%d" r="3.5" fill="%s"/>' % (x, y, self.INK))

    def port(self, x, y, label, side="l", col="#2563eb"):
        self.e.append('<circle cx="%d" cy="%d" r="4.5" fill="#fff" stroke="%s" stroke-width="1.8"/>' % (x, y, col))
        if side == "l":
            self.text(x - 9, y + 4, label, "end", col=col)
        elif side == "r":
            self.text(x + 9, y + 4, label, "start", col=col)
        elif side == "t":
            self.text(x, y - 10, label, "middle", col=col)
        else:
            self.text(x, y + 20, label, "middle", col=col)

    def gnd(self, x, y):
        self.wire((x, y), (x, y + 10))
        for i, hw in enumerate((10, 6, 2)):
            self.wire((x - hw, y + 10 + 4 * i), (x + hw, y + 10 + 4 * i))

    def res(self, x, y, vertical=False, label="", lx=None, ly=None, L=60):
        """from (x,y) to (x+L,y) or (x,y+L)"""
        n, a = 6, 6
        pts = [(0, 0), (10, 0)]
        for k in range(n):
            pts.append((10 + (L - 20) * (k + 0.5) / n, a if k % 2 else -a))
        pts += [(L - 10, 0), (L, 0)]
        if vertical:
            pts = [(-py, px) for px, py in pts]
        self.wire(*[(x + px, y + py) for px, py in pts])
        if label:
            if vertical:
                self.text(x + (lx if lx is not None else 12), y + L / 2 + (ly or 0), label)
            else:
                self.text(x + L / 2 + (lx or 0), y + (ly if ly is not None else -12 - 15 * label.count("\n")), label, "middle")
        return ((x + L, y) if not vertical else (x, y + L))

    def cap(self, x, y, vertical=True, label="", L=40):
        if vertical:
            m = y + L / 2
            self.wire((x, y), (x, m - 4)); self.wire((x, m + 4), (x, y + L))
            self.wire((x - 12, m - 4), (x + 12, m - 4)); self.wire((x - 12, m + 4), (x + 12, m + 4))
            if label:
                self.text(x + 16, m + 4, label)
            return (x, y + L)
        m = x + L / 2
        self.wire((x, y), (m - 4, y)); self.wire((m + 4, y), (x + L, y))
        self.wire((m - 4, y - 12), (m - 4, y + 12)); self.wire((m + 4, y - 12), (m + 4, y + 12))
        if label:
            self.text(m, y - 16, label, "middle")
        return (x + L, y)

    def diode(self, x, y, d="r", kind="d", label="", L=60):
        """d = direction of conventional current (r, l, u, d). kind d/s/z (z = TVS/zener)"""
        vec = {"r": (1, 0), "l": (-1, 0), "d": (0, 1), "u": (0, -1)}[d]
        ex, ey = x + vec[0] * L, y + vec[1] * L
        mx, my = (x + ex) / 2, (y + ey) / 2
        px, py = -vec[1], vec[0]
        a = (mx - vec[0] * 8, my - vec[1] * 8)
        k = (mx + vec[0] * 8, my + vec[1] * 8)
        self.wire((x, y), a); self.wire(k, (ex, ey))
        self._p("M%d %d L%d %d L%d %d Z" % (a[0] + px * 9, a[1] + py * 9, a[0] - px * 9, a[1] - py * 9, k[0], k[1]), fill="#fff")
        bar = [(k[0] + px * 9, k[1] + py * 9), (k[0] - px * 9, k[1] - py * 9)]
        if kind == "z":
            bar = [(bar[0][0] + vec[0] * 4, bar[0][1] + vec[1] * 4)] + bar + [(bar[1][0] - vec[0] * 4, bar[1][1] - vec[1] * 4)]
        self.wire(*bar)
        if label:
            if d in "rl":
                self.text(mx, my - 16, label, "middle")
            else:
                self.text(mx + 16, my + 4, label)
        return (ex, ey)

    def fuse(self, x, y, label="", L=60):
        self.wire((x, y), (x + 15, y)); self.wire((x + 45, y), (x + L, y))
        self.e.append('<rect x="%d" y="%d" width="30" height="12" fill="#fff" stroke="%s" stroke-width="1.6"/>' % (x + 15, y - 6, self.INK))
        self.wire((x + 15, y), (x + 45, y))
        if label:
            self.text(x + L / 2, y - 14 - 15 * label.count("\n"), label, "middle")
        return (x + L, y)

    def nfet(self, x, y, label="", flip=False, lside="r"):
        """N-MOSFET. (x,y) = gate pin end. drain top (x+40, y-40), source bottom (x+40, y+40).
        flip=True mirrors left-right (gate on the right)."""
        s = -1 if flip else 1
        gx = x + s * 20
        self.wire((x, y), (gx, y))
        self.wire((gx, y - 16), (gx, y + 16))
        cx = x + s * 26
        for yy in (-14, 0, 14):
            self.wire((cx, y + yy - 6), (cx, y + yy + 6))
        dx = x + s * 40
        self.wire((cx, y - 14), (dx, y - 14), (dx, y - 40))
        self.wire((cx, y + 14), (dx, y + 14), (dx, y + 40))
        self.wire((cx, y), (dx, y), (dx, y + 14))
        self._p("M%d %d L%d %d L%d %d Z" % (cx + s * 2, y, cx + s * 9, y - 4, cx + s * 9, y + 4), fill=self.INK)
        if label:
            if lside == "r":
                self.text(dx + s * 10, y - 4, label, "start" if s > 0 else "end")
            else:
                self.text(x - s * 4, y - 22, label, "end" if s > 0 else "start")
        return {"g": (x, y), "d": (dx, y - 40), "s": (dx, y + 40)}

    def nfet_h(self, x, y, label="", rev=False):
        """N-MOSFET drawn in a horizontal power line, gate below. (x,y) = left pin, right pin = (x+80,y).
        rev=False: drain on the left. The small arrow marks the body diode direction (anode → cathode)."""
        L = 80
        self.wire((x, y), (x + 20, y), (x + 20, y + 12)); self.wire((x + 60, y + 12), (x + 60, y), (x + L, y))
        for xx in (20, 40, 60):
            self.wire((x + xx - 7, y + 12), (x + xx + 7, y + 12))
        self.wire((x + 22, y + 20), (x + 58, y + 20))
        self.wire((x + 40, y + 20), (x + 40, y + 36))
        self.text(x + 40, y - 4, "◂" if not rev else "▸", "middle", 11, col="#6b7280")
        if label:
            n = label.count("\n")
            self.text(x + 40, y - 16 - 15 * n, label, "middle", 11)
        return {"l": (x, y), "r": (x + L, y), "g": (x + 40, y + 36)}

    def opamp(self, x, y, label=""):
        """(x,y) = centre-left. in+ (x, y-16), in− (x, y+16), out (x+90, y)"""
        self._p("M%d %d L%d %d L%d %d Z" % (x + 10, y - 40, x + 10, y + 40, x + 80, y), fill="#fff")
        self.wire((x, y - 16), (x + 10, y - 16)); self.wire((x, y + 16), (x + 10, y + 16)); self.wire((x + 80, y), (x + 90, y))
        self.text(x + 16, y - 12, "+", size=14); self.text(x + 16, y + 21, "−", size=14)
        if label:
            self.text(x + 40, y + 60, label, "middle")
        return {"p": (x, y - 16), "n": (x, y + 16), "o": (x + 90, y)}

    def ic(self, x, y, w, h, title, pins, fill="#f9fafb"):
        """pins: list of (side, pos 0..1, name). Returns {name: (x,y) of the pin end (stub 18 px)}"""
        self.e.append('<rect x="%d" y="%d" width="%d" height="%d" rx="4" fill="%s" stroke="%s" stroke-width="1.8"/>' % (x, y, w, h, fill, self.INK))
        self.text(x + w / 2, y + h / 2 - 6 * title.count("\n"), title, "middle", 12, bold=True)
        out = {}
        for side, pos, name in pins:
            if side == "l":
                py = y + h * pos; self.wire((x, py), (x - 18, py)); self.text(x + 5, py + 4, name, size=10.5); out[name] = (x - 18, py)
            elif side == "r":
                py = y + h * pos; self.wire((x + w, py), (x + w + 18, py)); self.text(x + w - 5, py + 4, name, "end", 10.5); out[name] = (x + w + 18, py)
            elif side == "t":
                px = x + w * pos; self.wire((px, y), (px, y - 18)); self.text(px, y + 14, name, "middle", 10.5); out[name] = (px, y - 18)
            else:
                px = x + w * pos; self.wire((px, y + h), (px, y + h + 18)); self.text(px, y + h - 6, name, "middle", 10.5); out[name] = (px, y + h + 18)
        return out

    def note(self, x, y, t, size=11.5):
        self.text(x, y, t, size=size, col=self.NOTE)

    def save(self, name):
        self.e.append("</g></svg>")
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write("\n".join(self.e))


def sch_input():
    s = Sch("Section 1 — DC input protection + aux rails", 1200, 560,
            "Simplified: soft-start, compensation and feedback parts omitted; TBD values are set in the design review.")
    s.port(70, 160, "DC IN +\n12–24 V", "l", "#dc2626")
    s.wire((70, 160), (150, 160)); s.dot(150, 160)
    s.diode(150, 160, "u", "z", "")
    s.diode(150, 160, "d", "z", "D1 SMBJ28CA\n(TVS, bidirectional)")
    s.gnd(150, 220)
    s.wire((150, 160), (230, 160))
    q = s.nfet_h(230, 160, "Q1 B-FET\nBSC093N04LS 40 V", rev=True)
    u = s.ic(390, 120, 200, 140, "U1 TPS26630\n60 V 6 A eFuse", [
        ("l", 0.29, "IN"), ("l", 0.55, "B_GATE"), ("l", 0.8, "UVLO"),
        ("r", 0.29, "OUT"), ("r", 0.55, "PGOOD"), ("r", 0.8, "IMON"),
        ("b", 0.15, "ILIM"), ("b", 0.5, "OVP"), ("b", 0.85, "MODE")])
    s.wire(q["r"], u["IN"])
    s.wire(q["g"], (270, 237), (350, 237), (350, u["B_GATE"][1]), u["B_GATE"])
    s.wire(u["UVLO"], (360, u["UVLO"][1]))
    s.text(352, u["UVLO"][1] + 4, "≈10 V", "end", 10.5)
    s.res(u["ILIM"][0], u["ILIM"][1], True, "", L=40); s.gnd(u["ILIM"][0], u["ILIM"][1] + 40)
    s.text(u["ILIM"][0] - 12, u["ILIM"][1] + 26, "R_ILIM 3.5 A", "end", 10.5)
    s.text(u["OVP"][0], u["OVP"][1] + 18, "OVP ≈26 V", "middle", 10.5)
    s.text(u["MODE"][0] + 6, u["MODE"][1] + 18, "latch-off", "middle", 10.5)
    s.wire(u["PGOOD"], (650, u["PGOOD"][1])); s.text(654, u["PGOOD"][1] + 4, "→ fault latch", size=10.5)
    s.wire(u["IMON"], (650, u["IMON"][1])); s.text(654, u["IMON"][1] + 4, "→ ADC (input current)", size=10.5)
    s.wire(u["OUT"], (880, u["OUT"][1])); s.dot(700, u["OUT"][1])
    s.port(880, u["OUT"][1], "VIN_PROT → LM51772 (Section 2)", "r", "#dc2626")
    s.dot(820, u["OUT"][1]); s.cap(820, u["OUT"][1], True, "C_IN 4× 10 µF 50 V\n+ 100 µF 35 V"); s.gnd(820, u["OUT"][1] + 40)
    # aux rails
    s.wire((700, u["OUT"][1]), (700, 360))
    a = s.ic(720, 330, 150, 70, "U2 TPS54202\nbuck → 12 V", [("l", 0.43, "VIN"), ("r", 0.43, "12V")])
    s.wire((700, 360), a["VIN"])
    s.port(a["12V"][0] + 10, a["12V"][1], "+12 V (fan, OPA2192, gate drive)", "r", "#dc2626")
    s.wire(a["12V"], (a["12V"][0] + 10, a["12V"][1]))
    s.wire((700, 360), (700, 450))
    b = s.ic(720, 420, 150, 70, "U3 TPS54202\nbuck → 5 V", [("l", 0.43, "VIN"), ("r", 0.43, "5V")])
    s.wire((700, 450), b["VIN"])
    s.wire(b["5V"], (930, b["5V"][1]))
    c = s.ic(930, 420, 120, 70, "U4 TLV75533\nLDO 3.3 V", [("l", 0.43, "IN"), ("r", 0.43, "OUT")])
    s.port(c["OUT"][0] + 10, c["OUT"][1], "+3.3 V (MCU, logic)", "r", "#dc2626"); s.wire(c["OUT"], (c["OUT"][0] + 10, c["OUT"][1]))
    s.note(30, 330, "What this section protects against:\n"
                    "• reversed adapter: Q1 (B-FET) stays off, nothing downstream sees −V\n"
                    "• over-voltage adapter (> ≈26 V): TPS26630 OVP cut-off; TVS clamps spikes\n"
                    "• over-current / short in the board: TPS26630 fast trip, latch-off (MODE)\n"
                    "• too much input power: 3.5 A limit (≈70 W at 20 V) + firmware power cap\n"
                    "• PGOOD low → hardware fault latch → everything OFF")
    s.save("sch_1_input.svg")


def sch_charge():
    s = Sch("Section 2 — charge source, back-feed block and wake path", 1200, 640,
            "LM51772 compensation, gate drivers, bootstrap, RT/SS parts and the four power FETs + inductor are omitted (see TI datasheet SNVSC22 typical application).")
    s.port(150, 154, "VIN_PROT", "l", "#dc2626"); s.wire((150, 154), (212, 154))
    u = s.ic(230, 110, 230, 220, "U5 LM51772\n4-switch buck-boost\ncontroller, I²C 0x6A\n(+ 4 FETs, L, C_OUT)", [
        ("l", 0.2, "VIN"), ("l", 0.42, "EN/UVLO"), ("l", 0.58, "SDA"), ("l", 0.7, "SCL"), ("l", 0.86, "nFLT"),
        ("r", 0.2, "VOUT"), ("r", 0.35, "ISNSP"), ("r", 0.6, "ISNSN"), ("r", 0.85, "ILIMCOMP")])
    for k, t in (("EN/UVLO", "CHG_EN (safety chain)"), ("SDA", "I²C0 SDA"), ("SCL", "I²C0 SCL"), ("nFLT", "→ fault latch")):
        s.wire(u[k], (u[k][0] - 12, u[k][1])); s.text(u[k][0] - 16, u[k][1] + 4, t, "end", 10.5)
    Y = 300                                       # main charge line
    vo = u["VOUT"]
    s.wire(vo, (540, vo[1]))
    s.res(540, vo[1], True, "", L=Y - vo[1])
    s.text(552, 215, "RSNS 20 mΩ 1 % 1 W\n(range 0.25–3.5 A)", size=10.5)
    s.wire(u["ISNSP"], (510, u["ISNSP"][1]), (510, vo[1])); s.dot(510, vo[1])
    s.wire(u["ISNSN"], (500, u["ISNSN"][1]), (500, Y), (540, Y)); s.dot(540, Y)
    s.wire(u["ILIMCOMP"], (485, u["ILIMCOMP"][1]), (485, 390))
    s.cap(485, 390, True, "", 30); s.gnd(485, 420)
    s.text(470, 470, "R‖C on ILIMCOMP: hard current\nceiling ≈3.2 A even if the\nI²C DAC were set higher", "end", 10.5)
    s.wire((540, Y), (640, Y)); s.dot(600, Y)
    q = s.nfet_h(640, Y, "Q2 BSC093N04LS", rev=False)
    s.wire(q["r"], (1100, Y)); s.port(1100, Y, "CHG node →\nport switch (Section 3)", "t", "#dc2626")
    l7 = s.ic(620, 400, 120, 80, "U6 LM74700-Q1\nideal diode", [("t", 0.1, "A"), ("t", 0.5, "G"), ("t", 0.9, "C"), ("b", 0.3, "EN"), ("b", 0.75, "GND")])
    s.wire(l7["A"], (l7["A"][0], 360), (630, 360), (630, Y)); s.dot(630, Y)
    s.wire(l7["G"], q["g"])
    s.wire(l7["C"], (l7["C"][0], 360), (740, 360), (740, Y)); s.dot(740, Y)
    s.wire(l7["EN"], (l7["EN"][0], l7["EN"][1] + 10)); s.text(l7["EN"][0], l7["EN"][1] + 26, "CHG_EN", "middle", 10.5)
    s.gnd(l7["GND"][0], l7["GND"][1])
    # wake path above the main line
    s.wire((600, Y), (600, 135))
    w = s.ic(630, 95, 170, 80, "U7 LT3092\n0.5–200 mA source", [("l", 0.5, "IN"), ("r", 0.5, "OUT"), ("b", 0.5, "SET")])
    s.wire((600, 135), w["IN"])
    o = s.res(w["OUT"][0], w["OUT"][1], False, "R_OUT", L=60)
    o = s.diode(o[0], o[1], "r", "s", "D2 SS36", L=60)
    s.wire(o, (1000, o[1]), (1000, Y)); s.dot(1000, Y)
    s.wire(w["SET"], (w["SET"][0], 205), (900, 205))
    for i, ma in enumerate(("50 mA", "100 mA", "200 mA")):
        xx = 760 + i * 70
        s.dot(xx, 205)
        s.res(xx, 205, True, "", L=40)
        s.text(xx + 4, 262, ma, "middle", 10)
        s.text(xx + 4, 276, "→FET→GND", "middle", 9)
    s.text(1020, 200, "R_SET legs switched by\n2N7002s (WAKE_SEL0..2),\nall off = 0 mA, forced\noff when CHG_EN is low", size=10.5)
    s.note(30, 545, "Why two paths: the LM51772 current limit reads 5–70 mV on its sense resistor (0.5–7 A at 10 mΩ). With 20 mΩ the usable range is 0.25–3.5 A\n"
                    "in 25 mA steps. The app's wake helper asks for 50–500 mA, so anything below 250 mA goes through the LT3092 (current-limited by design,\n"
                    "thermal shutdown, reverse protected) while the converter sits ≈1.5 V above the pack to keep LT3092 heat under 0.4 W.\n"
                    "LM74700 + Q2: when CHG_EN is low, or the pack is higher than VOUT, no current can flow back into the converter output.")
    s.save("sch_2_charge.svg")


def sch_port():
    s = Sch("Section 3 — pack port: two-way switch, short-circuit trip, measurement, fuse", 1200, 640,
            "TPS48110-Q1 drives Q3/Q4 back-to-back (common source). OFF = both body diodes face each other = no current either way.", dx=50)
    y = 150
    s.port(50, y, "CHG node", "l", "#dc2626")
    s.wire((50, y), (80, y))
    r = s.res(80, y, False, "RS1 5 mΩ\n(TPS48110 CS)", L=70)
    s.dot(80, y); s.dot(150, y)
    q3 = s.nfet_h(190, y, "Q3", rev=True)
    s.wire((150, y), (190, y))
    s.dot(290, y)
    q4 = s.nfet_h(290, y, "Q4", rev=False)
    s.wire(q3["r"], q4["l"])
    s.text(290, y - 44, "Q3/Q4 = IPB026N06N\n(60 V, 2.6 mΩ) TBD", "middle", 10.5)
    s.wire(q4["r"], (450, y)); s.dot(450, y)
    s.text(450, y - 24, "SW node", "middle", 11, bold=True)
    s.wire((450, y), (450, 95)); s.port(450, 95, "→ e-load drains (Section 4)", "r", "#dc2626")
    r2 = s.res(480, y, False, "RSH 10 mΩ\n(INA228 shunt)", L=70)
    s.wire((450, y), (480, y))
    f = s.fuse(r2[0] + 20, y, "F1 4 A fast\n0451004.MRL")
    s.wire(r2, (r2[0] + 20, y))
    s.wire(f, (720, y)); s.dot(720, y)
    s.wire((720, y), (830, y)); s.port(830, y, "PACK+", "r", "#047857")
    s.diode(720, y + 60, "u", "z", "")
    s.wire((720, y), (720, y + 0))
    s.text(735, y + 34, "D3 SMBJ28A", size=10.5)
    s.gnd(720, y + 60)
    s.port(830, y + 150, "PACK− (= board GND, star point)", "r", "#047857"); s.wire((800, y + 150), (830, y + 150)); s.gnd(800, y + 150)
    u = s.ic(60, 330, 470, 110, "U8 TPS48110-Q1  smart high-side driver", [
        ("t", 0.05, "CS+"), ("t", 0.2, "CS−"), ("t", 0.5, "G (PU/PD)"), ("t", 0.75, "SRC"),
        ("b", 0.06, "EN/UVLO"), ("b", 0.22, "OV"), ("b", 0.38, "ISCP"), ("b", 0.52, "IWRN"), ("b", 0.66, "TMR"),
        ("b", 0.8, "FLT_I"), ("b", 0.94, "FLT_T")])
    s.wire(u["CS+"], (u["CS+"][0], 200), (80, 200), (80, y))
    s.wire(u["CS−"], (u["CS−"][0], 210), (150, 210), (150, y))
    s.wire(u["G (PU/PD)"], (u["G (PU/PD)"][0], 260), (230, 260), (230, q3["g"][1]))
    s.wire((230, 260), (330, 260), (330, q4["g"][1]))
    s.wire(u["SRC"], (u["SRC"][0], 230), (290, 230), (290, y))
    labels = {"EN/UVLO": "PORT_EN", "OV": "≈26.5 V", "ISCP": "≈6 A", "IWRN": "≈3.6 A", "TMR": "C_TMR",
              "FLT_I": "→ latch", "FLT_T": "→ latch"}
    for k, t in labels.items():
        s.wire(u[k], (u[k][0], u[k][1] + 10)); s.text(u[k][0], u[k][1] + 26, t, "middle", 10.5)
    ina = s.ic(600, 290, 190, 110, "U9 INA228\n85 V 20-bit V/I/P", [
        ("t", 0.15, "IN+"), ("t", 0.4, "IN−"), ("t", 0.7, "VBUS"), ("r", 0.35, "ALERT"), ("r", 0.7, "SDA/SCL")])
    s.wire(ina["IN+"], (ina["IN+"][0], y + 40), (480, y + 40), (480, y)); s.dot(480, y)
    s.wire(ina["IN−"], (ina["IN−"][0], y + 50), (550, y + 50), (550, y)); s.dot(550, y)
    s.wire(ina["VBUS"], (ina["VBUS"][0], y + 80), (770, y + 80), (770, y)); s.dot(770, y)
    s.text(ina["ALERT"][0] + 6, ina["ALERT"][1] + 4, "→ fault latch (over-current, over-voltage)", size=10.5)
    s.text(ina["SDA/SCL"][0] + 6, ina["SDA/SCL"][1] + 4, "I²C0 (local bus)", size=10.5)
    s.note(-20, 520, "• INA228 measures on the PACK side of the switch: the pack voltage is known before anything connects (pre-checks, plausibility).\n"
                    "• Short on PACK+/PACK−: TPS48110 ISCP trips in ≈4 µs and latches; F1 is the last-resort backstop; INA228 ALERT latches the board.\n"
                    "• Pack reversed: both FETs off (body diodes opposed), the polarity comparator (ADC divider with 1.65 V offset) latches FAULT.\n"
                    "• Final ISCP/IWRN/TMR resistor values come from the TPS4811x-Q1 datasheet equations in the design review (values here are targets).")
    s.save("sch_3_port.svg")


def sch_load():
    s = Sch("Section 4 — electronic load, one of two identical channels (1.5 A / 30 W each)", 1200, 600,
            "Two channels share the 60 W so each IXTH75N10L2 runs at ≤ 30 W; both sit on one fan-cooled heatsink.", dx=60)
    s.port(60, 180, "MCP4728\nDAC ch A", "l", "#6d28d9")
    s.wire((60, 180), (80, 180))
    r = s.res(80, 180, False, "R1 10 kΩ", L=70)
    s.dot(150, 180)
    s.res(150, 180, True, "R2 1.8 kΩ", L=60); s.gnd(150, 240)
    s.wire((150, 180), (210, 180)); s.dot(210, 180)
    q = s.nfet(250, 250, "", flip=True)
    s.text(160, 300, "Q6 2N7002 clamp:\nON when LOAD_EN is LOW", "end", 10.5)
    s.wire((210, 180), (210, q["d"][1]))
    s.wire(q["d"], (210, q["d"][1]))
    s.gnd(q["s"][0], q["s"][1])
    s.wire(q["g"], (270, 250)); s.text(276, 272, "NOT LOAD_EN", size=10.5)
    s.wire((210, 180), (340, 180))
    o = s.opamp(340, 196, "U10 ½ OPA2192 (12 V)")
    s.wire((340, 180), o["p"])
    s.wire(o["o"], (450, 196))
    s.res(450, 196, False, "R3 100 Ω", L=60)
    s.wire((510, 196), (560, 196))
    m = s.nfet(560, 196, "Q7 IXTH75N10L2\n100 V linear L2, on heatsink\nwith 80 °C bimetal + NTC")
    s.wire(m["d"], (600, 100)); s.port(600, 100, "SW node (Section 3)", "r", "#dc2626")
    s.dot(600, m["s"][1])
    s.res(600, m["s"][1], True, "RS3 0.2 Ω 5 W\n4-terminal, 50 ppm", L=60)
    s.gnd(600, m["s"][1] + 60)
    s.wire((600, m["s"][1]), (680, m["s"][1])); s.text(686, m["s"][1] + 4, "→ ADC (channel current, cross-check)", size=10.5)
    s.wire((600, m["s"][1]), (600, m["s"][1])); s.wire((600, m["s"][1] + 0), (600, m["s"][1]))
    s.wire((600, m["s"][1]), (540, m["s"][1]))
    s.res(470, m["s"][1], False, "R4 1 kΩ", L=70)
    s.wire((470, m["s"][1]), (320, m["s"][1]), (320, o["n"][1]), o["n"])
    s.cap(330, 120, False, "C1 1 nF (TBD)", L=110)
    s.wire((330, 120), (320, 120), (320, o["n"][1]))
    s.wire((440, 120), (445, 120), (445, 196))
    s.dot(445, 196); s.dot(320, o["n"][1])
    s.note(-30, 400, "I_channel = V_DAC × R2/(R1+R2) / 0.2 Ω ≈ V_DAC × 0.76 A/V → 2.048 V full scale ≈ 1.56 A; firmware cap 1.5 A per channel, 3.0 A total.\n"
                    "Power cap: firmware keeps V_pack × I ≤ 60 W total (≤ 30 W per FET, inside the IXTH75N10L2 FBSOA curve at TC ≤ 75 °C); the\n"
                    "heatsink NTC comparator latches FAULT at 85 °C and the 80 °C bimetal cut-out removes the op-amp supply (FET gates pulled low).\n"
                    "Fail-safe: no DAC, no MCU, LOAD_EN low or 12 V missing → op-amp input clamped to 0 V → 0 A. The load never starts on power-up.\n"
                    "R3/C1 values are starting points; the step-response test (T-17) sets them with the real leads and pack.")
    s.save("sch_4_load.svg")


def sch_smbus():
    s = Sch("Section 5 — SMBus / I²C line guard (SDA shown; SCL and the thermistor input use the same circuit)", 1200, 640,
            "Goal: a slipped clip that puts PACK+ (up to 25.5 V) on SDA, SCL or T must not damage the board, the PC, or the gauge.")
    B = 340
    s.port(120, B, "RP2040 I²C1\nSDA (3.3 V)", "l", "#2563eb")
    s.wire((120, B), (360, B)); s.dot(200, B)
    s.res(200, B - 60, True, "4.7 kΩ", L=60); s.text(200, B - 68, "3.3 V", "middle", 10.5)
    q = s.nfet(320, B - 40, "Q8 2N7002\n60 V", lside="r")
    s.wire(q["g"], (290, B - 40), (290, B - 100)); s.text(290, B - 108, "3.3 V", "middle", 10.5)
    s.wire(q["d"], (360, B - 120), (500, B - 120)); s.dot(500, B - 120)
    s.wire((500, B - 120), (500, B)); s.dot(500, B)
    s.res(500, B - 180, True, "10 kΩ", L=60)
    s.diode(500, B - 240, "d", "s", "D4 BAT54 (no back-feed)", L=60)
    s.text(500, B - 248, "5 V (via pull-up enable FET)", "middle", 10.5)
    s.wire((500, B), (540, B))
    s.res(540, B, False, "PTC 0ZCJ0005FF2G + 47 Ω", L=90)
    s.wire((630, B), (860, B)); s.dot(700, B); s.dot(780, B)
    s.port(860, B, "pack SDA (service lead)", "r", "#047857")
    s.diode(700, B + 60, "u", "z", ""); s.text(690, B + 36, "D5 SMAJ26A", "end", 10.5); s.gnd(700, B + 60)
    s.res(780, B, True, "100 kΩ", L=50); s.dot(780, B + 50)
    s.res(780, B + 50, True, "12 kΩ", L=40); s.gnd(780, B + 90)
    s.wire((780, B + 50), (860, B + 50)); s.text(866, B + 54, "→ ADC + TLV7031 comparator\n   (> 6 V on the line = FAULT)", size=10.5)
    s.note(30, 510, "With SDA on PACK+: Q8's source can't rise above (3.3 V − Vth), so the RP2040 pin stays ≤ 3.3 V; Q8's 60 V drain takes the voltage;\n"
                    "the PTC trips if the current stays high; D4 stops the 10 kΩ pull-up from pushing current into the 5 V rail; the comparator latches\n"
                    "FAULT (port switch off) and the app's status bar shows 'SDA/SCL/T on battery voltage'.\n"
                    "Pull-ups are switched on only after both lines read < 5.5 V with the pull-ups off (same idea as the app's Pinout finder pad check).\n"
                    "Timing: SMBus 100 kHz; 47 Ω + PTC (≈1 Ω cold) keeps VOL inside the SMBus 0.4 V limit with 10 kΩ pull-ups (check on the bench, T-07).")
    s.save("sch_5_smbus_guard.svg")


def sch_safety():
    s = Sch("Section 6 — hardware safety chain (works with the MCU dead, hung or wrongly programmed)", 1200, 640,
            "All enables default LOW at power-up (pull-downs). Only this logic drives PORT_EN, CHG_EN and LOAD_EN.")
    ins = ["INA228 ALERT", "TPS48110 FLT_I", "TPS48110 FLT_T", "LM51772 nFLT", "heatsink NTC > 85 °C", "SDA/SCL/T > 6 V",
           "pack reversed", "TPS2663 PGOOD low"]
    for i, t in enumerate(ins):
        yy = 100 + i * 34
        s.text(240, yy + 4, t, "end", 11)
        s.wire((248, yy), (300, yy))
        s.diode(300, yy, "r", "s", "", L=40)
        s.wire((340, yy), (360, yy))
    s.wire((360, 100), (360, 100 + 7 * 34))
    s.text(370, 92, "diode-OR, high = fault", size=10.5)
    s.text(30, 395, "(each source is normalised to\nactive-high by an inverter or\ncomparator; not drawn)", size=10, col="#6b7280")
    s.wire((360, 230), (412, 230))
    ff = s.ic(430, 190, 170, 100, "U11 74LVC1G74\nfault latch", [("l", 0.4, "SET"), ("b", 0.5, "CLR"), ("r", 0.4, "FAULT")])
    s.wire(ff["CLR"], (ff["CLR"][0], ff["CLR"][1] + 6))
    s.text(ff["CLR"][0], ff["CLR"][1] + 22, "MCU FAULT_CLR pulse (ignored while any cause is present)", "middle", 10.5)
    wd = s.ic(430, 380, 170, 80, "U12 TPS3431\nwatchdog 1.6 s", [("l", 0.5, "WDI"), ("r", 0.5, "WDO")])
    s.wire(wd["WDI"], (395, wd["WDI"][1])); s.text(390, wd["WDI"][1] - 4, "core-1 safety loop pulse", "end", 10.5)
    s.text(390, wd["WDI"][1] + 11, "(only when all checks pass)", "end", 10.5)
    g = s.ic(680, 190, 170, 270, "SAFE =\nE-STOP closed\nAND WDO high\nAND NOT FAULT\n\n74LVC1G11\n3-input AND", [
        ("l", 0.15, "NOT FAULT"), ("l", 0.65, "WDO"), ("l", 0.92, "E-STOP"), ("r", 0.5, "SAFE")])
    s.wire(ff["FAULT"], (640, ff["FAULT"][1]), (640, g["NOT FAULT"][1]), g["NOT FAULT"])
    s.text(624, ff["FAULT"][1] - 6, "(inverted)", size=10)
    s.wire(wd["WDO"], (640, wd["WDO"][1]), (640, g["WDO"][1]), g["WDO"])
    s.text(420, 505, "E-STOP (latching mushroom, NC contact)", "end", 11)
    s.wire((426, 501), (650, 501), (650, g["E-STOP"][1]), g["E-STOP"])
    s.wire(g["SAFE"], (890, g["SAFE"][1])); s.dot(890, g["SAFE"][1])
    for i, (t, ex) in enumerate((("PORT_EN = SAFE AND (CHG_REQ OR LOAD_REQ)", "→ TPS48110 EN"),
                                  ("CHG_EN = SAFE AND CHG_REQ AND NOT LOAD_REQ", "→ LM51772 EN, LM74700 EN, LT3092 SET legs"),
                                  ("LOAD_EN = SAFE AND LOAD_REQ AND NOT CHG_REQ", "→ releases the load clamp FETs (Section 4)"))):
        yy = 250 + i * 60
        s.wire((890, g["SAFE"][1]), (890, yy), (905, yy))
        s.text(910, yy - 2, t, size=11, bold=True)
        s.text(910, yy + 14, ex, size=10.5)
    s.note(30, 560, "• CHG_REQ / LOAD_REQ are plain MCU GPIOs; the AND/NOT gates make 'charge and load at once' impossible in hardware.\n"
                    "• A hung firmware stops the watchdog pulse → SAFE low within 1.6 s. Core 1 pulses WDI only when its own 1 kHz checks pass and core 0\n"
                    "   reported in within 100 ms. A brown-out resets the MCU with every GPIO low = everything OFF.\n"
                    "• The latch can't clear itself: the operator presses Clear in the app, the cause must be gone, and the app re-runs its pre-checks.")
    s.save("sch_6_safety.svg")


def sections():
    sch_input()
    sch_charge()
    sch_port()
    sch_load()
    sch_smbus()
    sch_safety()


if __name__ == "__main__":
    block_diagram()
    sections()
    print("written to", OUT)
