#!/usr/bin/env python3
"""Generate the wiring diagrams (docs/img/*.svg). Plain SVG, no dependencies. Run: python3 docs/make_diagrams.py"""
import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
W, H = 940, 400
COL = {"SDA": "#2563eb", "SCL": "#16a34a", "GND": "#111827", "PWR": "#dc2626", "NC": "#9ca3af"}


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;")


class Svg:
    def __init__(self, title):
        self.e = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="Segoe UI,Arial,sans-serif" font-size="13">' % (W, H, W, H),
                  '<rect width="100%" height="100%" fill="#ffffff"/>',
                  '<text x="20" y="28" font-size="18" font-weight="bold" fill="#111827">%s</text>' % esc(title)]

    def box(self, x, y, w, h, title, lines=(), fill="#f3f4f6"):
        self.e.append('<rect x="%d" y="%d" width="%d" height="%d" rx="8" fill="%s" stroke="#374151" stroke-width="1.5"/>' % (x, y, w, h, fill))
        self.e.append('<text x="%d" y="%d" font-weight="bold" fill="#111827" text-anchor="middle">%s</text>' % (x + w / 2, y + 20, esc(title)))
        for i, l in enumerate(lines):
            self.e.append('<text x="%d" y="%d" fill="#4b5563" text-anchor="middle" font-size="12">%s</text>' % (x + w / 2, y + 40 + 15 * i, esc(l)))

    def pin(self, x, y, label, side="r"):
        """a labelled pin dot; side 'r' puts the label to the left of the dot (box on the left)"""
        self.e.append('<circle cx="%d" cy="%d" r="4" fill="#111827"/>' % (x, y))
        tx, anc = (x - 9, "end") if side == "r" else (x + 9, "start")
        self.e.append('<text x="%d" y="%d" text-anchor="%s" fill="#111827">%s</text>' % (tx, y + 4, anc, esc(label)))

    def wire(self, pts, kind, label=None, dashed=False):
        d = "M" + " L".join("%d %d" % p for p in pts)
        self.e.append('<path d="%s" fill="none" stroke="%s" stroke-width="3" %s/>' % (d, COL[kind], 'stroke-dasharray="7 5"' if dashed else ""))
        if label:
            x, y = pts[len(pts) // 2]
            self.e.append('<text x="%d" y="%d" fill="%s" font-size="12" text-anchor="middle">%s</text>' % (x, y - 7, COL[kind], esc(label)))

    def note(self, x, y, text, color="#92400e"):
        self.e.append('<text x="%d" y="%d" fill="%s" font-size="12.5">%s</text>' % (x, y, color, esc(text)))

    def res(self, x, y, label):
        self.e.append('<rect x="%d" y="%d" width="16" height="40" fill="#fde68a" stroke="#92400e"/>' % (x - 8, y))
        self.e.append('<text x="%d" y="%d" font-size="11" fill="#92400e" text-anchor="start">%s</text>' % (x + 12, y + 24, esc(label)))

    def save(self, name):
        self.e.append("</svg>")
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write("\n".join(self.e))


def pack(s, x, y, extra=()):
    s.box(x, y, 190, 190, "Battery pack", ["SMBus / SBS gauge", "(7-bit address 0x0B)"] + list(extra), fill="#ecfdf5")
    ys = {"SDA": y + 90, "SCL": y + 120, "GND": y + 150}
    for k, v in ys.items():
        s.pin(x, v, {"SDA": "SDA (SMD / D)", "SCL": "SCL (SMC / C)", "GND": "GND (−)"}[k], "l")
        s.e[-1] = s.e[-1].replace('text-anchor="start"', 'text-anchor="start"')
    return ys


def common_notes(s, y=370):
    s.note(20, y, "Connect ONLY SDA, SCL and GND to the pack. Never connect the adapter's 5 V / 3.3 V / VOUT pin to the pack's + terminal.")


# 1. CP2112 ------------------------------------------------------------------------------------------
s = Svg("CP2112 USB-to-SMBus bridge  (Windows + Linux, no flashing)")
s.box(20, 60, 150, 90, "PC", ["USB"])
s.box(250, 60, 210, 230, "CP2112 breakout board", ["3.3 V logic, open-drain SDA/SCL", "pull-ups: check the board has", "~4.7 kΩ to 3.3 V (see text)"], fill="#eff6ff")
s.wire([(170, 105), (250, 105)], "NC")
py = pack(s, 720, 100)
for i, k in enumerate(("SDA", "SCL", "GND")):
    yy = 160 + 40 * i + 0
    s.pin(460, yy, k, "r")
    s.wire([(460, yy), (720, py[k])], k)
s.note(20, 330, "If the breakout has NO pull-ups, add 4.7 kΩ from SDA and from SCL to the board's 3.3 V pin (that 3.3 V only feeds the pull-ups).", "#374151")
common_notes(s)
s.save("wiring_cp2112.svg")

# 2. Arduino Uno + level shifter ---------------------------------------------------------------------
s = Svg("Arduino Uno / Nano bridge  (5 V board → level shifter → 3.3 V pack)")
s.box(20, 60, 130, 70, "PC", ["USB"])
s.box(200, 60, 190, 250, "Arduino Uno", ["firmware: bridge_uno.hex", "(flash it from the app)", "A4 = SDA   A5 = SCL", "5 V logic!"], fill="#eff6ff")
s.box(450, 100, 190, 170, "Level shifter", ["bidirectional, BSS138 type", "HV = 5 V   LV = 3.3 V", "(HV pin ← Uno 5V,", " LV pin ← Uno 3V3)"], fill="#fef3c7")
s.wire([(150, 95), (200, 95)], "NC")
s.pin(390, 190, "A4 SDA", "r"); s.pin(390, 220, "A5 SCL", "r"); s.pin(390, 250, "GND", "r")
py = pack(s, 730, 100)
for i, k in enumerate(("SDA", "SCL", "GND")):
    yy = 190 + 30 * i
    s.wire([(390, yy), (450, yy)], k)
    s.wire([(640, yy), (730, py[k])], k)
s.note(20, 335, "Uno firmware keeps the ATmega's internal pull-ups OFF. Pull-ups come from the shifter module (usually 10 kΩ each side);", "#374151")
s.note(20, 352, "if edges look slow add 4.7 kΩ from each LV line to 3.3 V. The Uno's 3V3 pin powers only the shifter's LV reference.", "#374151")
common_notes(s, 385)
s.save("wiring_uno.svg")

# 3. ESP32-C3 ---------------------------------------------------------------------------------------
s = Svg("ESP32-C3 bridge  (3.3 V native — no level shifter)")
s.box(20, 60, 150, 90, "PC", ["USB (native USB-CDC)"])
s.box(250, 60, 210, 230, "ESP32-C3 dev board", ["firmware: bridge_esp32c3.bin", "(flash it from the app)", "SDA = GPIO8   SCL = GPIO9", "3.3 V logic"], fill="#eff6ff")
s.wire([(170, 105), (250, 105)], "NC")
py = pack(s, 720, 100)
for i, k in enumerate(("SDA", "SCL", "GND")):
    yy = 170 + 40 * i
    s.pin(460, yy, {"SDA": "GPIO8 SDA", "SCL": "GPIO9 SCL", "GND": "GND"}[k], "r")
    s.wire([(460, yy), (720, py[k])], k)
s.note(20, 330, "Add 4.7 kΩ pull-ups from SDA and from SCL to the board's 3V3 pin (it only feeds the pull-ups). Pin choices are in firmware/esp32c3.", "#374151")
common_notes(s)
s.save("wiring_esp32c3.svg")

# 4. EV2300 / EV2400 --------------------------------------------------------------------------------
s = Svg("TI EV2400 / EV2300  (Windows only — needs TI's driver)")
s.box(20, 60, 150, 90, "PC (Windows)", ["USB + TI BQ80xRW"])
s.box(250, 60, 230, 230, "EV2400", ["Port 1: SMBus", "1.1 VSS (GND)", "1.2 SCL  (20 kΩ ↑3.3 V on board)", "1.3 SDA  (20 kΩ ↑3.3 V on board)", "1.4 VOUT1 — leave unconnected"], fill="#eff6ff")
s.wire([(170, 105), (250, 105)], "NC")
py = pack(s, 720, 100)
for yy, k, lab in ((180, "SDA", "1.3 SDA"), (210, "SCL", "1.2 SCL"), (240, "GND", "1.1 VSS")):
    s.pin(480, yy, lab, "r")
    s.wire([(480, yy), (720, py[k])], k)
s.note(20, 330, "EV2400 pinout from TI's EV2400 user guide (SLUU446). No firmware flashing needed. Leave VOUT pins and the 5 V port unconnected.", "#374151")
common_notes(s)
s.save("wiring_ev2400.svg")
print("wrote", sorted(os.listdir(OUT)))
