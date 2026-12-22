#!/usr/bin/env python3
"""Generate the wiring diagrams (docs/img/*.svg). Plain SVG, no dependencies. Run: python3 docs/make_diagrams.py"""
import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
W, H = 940, 620
COL = {"SDA": "#2563eb", "SCL": "#16a34a", "GND": "#111827", "PWR": "#dc2626", "NC": "#9ca3af", "VPP": "#d97706",
       "SIG": "#7c3aed"}


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;")


class Svg:
    def __init__(self, title, w=W, h=H):
        self.e = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="Segoe UI,Arial,sans-serif" font-size="13">' % (w, h, w, h),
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
    s.box(x, y, 190, 250, "Battery pack", ["SMBus / SBS gauge", "(7-bit address 0x0B)"] + list(extra), fill="#ecfdf5")
    ys = {"SDA": y + 90, "SCL": y + 120, "GND": y + 150}
    s.pin(x, y + 215, "PACK+ (power)", "l")
    s.pin(x, y + 240, "PACK− (= GND)", "l")
    for k, v in ys.items():
        s.pin(x, v, {"SDA": "SDA (SMD / D)", "SCL": "SCL (SMC / C)", "GND": "GND (−)"}[k], "l")
        s.e[-1] = s.e[-1].replace('text-anchor="start"', 'text-anchor="start"')
    return ys


def wake(s, py):
    """Optional wake supply: current-limited bench PSU (or the pack's OEM charger) on PACK+ / PACK-."""
    s.box(400, 440, 280, 80, "OPTIONAL wake supply", ["current-limited bench PSU or OEM charger", "~cells x 3.7 V, limit ~100 mA"], fill="#fef2f2")
    s.pin(680, 485, "+", "r"); s.pin(680, 505, "−", "r")
    s.wire([(680, 485), (700, 485), (700, 315), (720, 315)], "PWR", None, dashed=True)      # + to PACK+
    s.wire([(680, 505), (710, 505), (710, 340), (720, 340)], "GND", None, dashed=True)      # − to PACK− (same net as GND)
    y = 545
    for t in ("Power / wake (optional): flat or replaced cells, or a sleeping gauge, may stop the pack answering on SMBus.",
              "Feed PACK+ / PACK− from a current-limited supply (or the OEM charger); share ONE ground with the adapter.",
              "In the app: Charge / Discharge → Wake (same limits). Never exceed the pack rating; never push current into ~0 V,",
              "swollen or damaged cells; stop on heat or swelling. Adapter 5 V / 3.3 V / VOUT never go to the pack."):
        s.note(20, y, t, "#7f1d1d"); y += 17


def common_notes(s, y=410):
    s.note(20, y, "Connect ONLY SDA, SCL, GND to the pack (plus the optional wake supply). Never the adapter's 5 V / 3.3 V / VOUT.")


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
s.note(20, 372, "No pull-ups on the breakout? Add 4.7 kΩ from SDA and SCL to its 3.3 V pin (feeds only the pull-ups).", "#374151")
common_notes(s)
wake(s, py)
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
s.note(20, 372, "Uno firmware keeps the ATmega's internal pull-ups OFF; pull-ups come from the shifter (usually 10 kΩ).", "#374151")
s.note(20, 389, "Slow edges: add 4.7 kΩ from each LV line to 3.3 V. The Uno's 3V3 pin feeds only the shifter's LV side.", "#374151")
common_notes(s)
wake(s, py)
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
s.note(20, 372, "Add 4.7 kΩ pull-ups from SDA and SCL to the board's 3V3 pin. Pins are set in firmware/esp32c3.", "#374151")
common_notes(s)
wake(s, py)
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
s.note(20, 372, "EV2400 pins per TI's EV2400 user guide (SLUU446). No flashing. Leave VOUT pins and the 5 V port open.", "#374151")
common_notes(s)
wake(s, py)
s.save("wiring_ev2400.svg")
# 5. Dyson V6/V7/V8 PIC16LF1847 — ICSP hookup ------------------------------------------------------
# Pin facts: PIC16LF1847 UQFN-28 pinout (Microchip DS41453), ICSP pads N8/N9 as drawn in tinfever's
# reverse-engineered schematics of PCB 61462 (V6) and 279857 (V7); V6 188002 and V8 180207 carry the
# same MCLR/PGC/PGD nets (Mark Roberts, open-dyson-battery, MIT). Redrawn here, nothing copied.
s = Svg("Dyson V6 / V7 / V8 battery: PIC16LF1847 ICSP hookup  (read the EEPROM, keep the stock firmware)", 940, 700)
s.box(20, 60, 250, 300, "PICkit 3 / 4 / 5", [], fill="#eff6ff")
s.note(32, 98, "pin 1 = ▲ (PICkit 4/5: 8 pins, 1-5 same)", "#374151")
s.box(640, 60, 280, 300, "Dyson BMS board", [], fill="#ecfdf5")
s.note(660, 98, "ICSP pads N8 (4 pads) + N9 (GND)", "#374151")
rows = (  # (y, PICkit pin, board pad, kind, wire label, dashed)
    (130, "1  VPP / MCLR", "N8-4  VPP  (PIC pin 1)", "VPP", "VPP: 8.0–9.0 V from the tool (spec max 9.0 V)", False),
    (170, "2  VDD target", "N8-1  VCC 3.3 V  (pins 17/19)", "NC", "do NOT connect: board runs on its own cells", True),
    (210, "3  GND", "N9  GND  (pins 3/5/EP)", "GND", "GND (connect first)", False),
    (250, "4  ICSPDAT / PGD", "N8-2  ICSPDAT  (PIC pin 16, RB7)", "SDA", "ICSPDAT", False),
    (290, "5  ICSPCLK / PGC", "N8-3  ICSPCLK  (PIC pin 15, RB6)", "SCL", "ICSPCLK", False),
)
for y, a, b, kind, lab, dashed in rows:
    s.pin(270, y, a, "r")
    s.pin(640, y, b, "l")
    s.wire([(270, y), (640, y)], kind, None, dashed)
    s.e.append('<text x="455" y="%d" fill="%s" font-size="12" text-anchor="middle">%s</text>' % (y - 7, COL[kind], esc(lab)))
s.pin(270, 330, "6  N/C (leave open)", "r")
s.e.append('<text x="455" y="178" font-size="20" font-weight="bold" fill="#dc2626" text-anchor="middle">✕</text>')
s.note(660, 340, "V6 PCB 61462 / 188002, V7 PCB 279857,", "#065f46")
s.note(660, 355, "V8 PCB 180207  (PIC16LF1847 + ISL94208)", "#065f46")
y = 395
for t, c in (
        ("1. Pack first: every cell group ≥ 3.0 V. Charge low groups on their own (50–100 mA) before anything else.", "#7f1d1d"),
        ("2. Tool must NOT power the target (PICkit 3 app: VDD 'On' unticked; MPLAB IPE: power from target). PICkit VDD can kill the ISL94208.", "#7f1d1d"),
        ("3. Wake the board from its own cells: press the trigger button or plug the charger; V7 also needs a magnet on the reed switch.", "#374151"),
        ("   The LED lights when the PIC is awake. A sleeping board can still be read with high-voltage VPP, but awake is more reliable.", "#374151"),
        ("4. High-voltage programming only: the stock firmware turns LVP off (CONFIG2 0x18FF). PICkit 3/4/5 do this; MPLAB Snap cannot.", "#374151"),
        ("5. EEPROM only: untick Program Memory. Writing or erasing program memory deletes Dyson's firmware for good (it is read-protected,", "#7f1d1d"),
        ("   CONFIG1 0x0F7C = CP on, CPD off, so the 256-byte data EEPROM reads and writes but the code cannot be backed up).", "#7f1d1d"),
        ("6. Read the EEPROM, export the HEX and keep it as the backup before any change. Check the device ID reads 0x14A0–0x14A3.", "#374151"),
        ("Pull resistors on the ICSP pads differ: V6 61462 has 100 kΩ pull-ups, V7 279857 has 100 kΩ pull-downs. Both are fine with a PICkit.", "#374151"),
        ("Pads: N8/N9 as named in the reverse-engineered schematics; other PCB revisions may differ. Before connecting, check each pad", "#374151"),
        ("with a meter (beep mode, pack tabs insulated) to the PIC pins shown in brackets. The cells can deliver 100+ A: insulate the tabs,", "#7f1d1d"),
        ("keep the output terminals empty and never let a probe bridge two cell tabs.", "#7f1d1d")):
    s.note(20, y, t, c); y += 21
s.note(20, y + 6, "Sources: Microchip DS41453 (pinout) and DS41439 (programming spec); tinfever FW-Dyson-BMS schematics; Mark Roberts open-dyson-battery.", "#6b7280")
s.save("wiring_dyson_pic_icsp.svg")

# 6. Dyson PIC16LF1847 — what every pin does on the board ---------------------------------------
s = Svg("Dyson V7 (PCB 279857) PIC16LF1847 pin map  (UQFN-28 signal map, not the package layout)", 940, 680)
cx, cy, cw, ch = 335, 70, 240, 470
s.box(cx, cy, cw, ch, "U1  PIC16LF1847", ["UQFN-28", "device ID 0x14Ax"], fill="#fef3c7")
left = (  # (pin, name, signal, kind)
    (1, "RA5 / MCLR / VPP", "pad N8-4; 4.7 kΩ (R28) to VCC", "VPP"),
    (15, "RB6 / ICSPCLK", "pad N8-3; 100 kΩ to GND", "SCL"),
    (16, "RB7 / ICSPDAT", "pad N8-2; 100 kΩ to GND", "SDA"),
    (17, "VDD", "VCC 3.3 V (from ISL94208), pad N8-1", "PWR"),
    (19, "VDD", "VCC 3.3 V", "PWR"),
    (3, "VSS", "GND (N9)", "GND"),
    (5, "VSS", "GND", "GND"),
    (0, "EP (pad)", "GND", "GND"),
    (13, "RB5", "trigger / charger present (wake)", "NC"),
)
right = (
    (8, "RB1 / SDA1", "I²C SDA → ISL94208 (0x50), 4.7 kΩ ↑", "SDA"),
    (12, "RB4 / SCL1", "I²C SCL → ISL94208, 4.7 kΩ ↑", "SCL"),
    (27, "RA3 / Vref+", "2.5 V from MCP1525 (U3)", "PWR"),
    (21, "RA7", "LED red  (R51 220 Ω)", "NC"),
    (10, "RB3", "LED green  (R52 330 Ω)", "NC"),
    (20, "RA6", "LED blue  (R50 400 Ω)", "NC"),
    (23, "RA0 / AN0", "analog sense input (see schematic)", "NC"),
    (24, "RA1 / AN1", "analog sense input (see schematic)", "NC"),
    (28, "RA4 / AN4", "analog sense input (see schematic)", "NC"),
)
for i, (p, n, sig, kind) in enumerate(left):
    y = cy + 80 + 44 * i
    s.wire([(cx - 50, y), (cx, y)], kind)
    s.e.append('<text x="%d" y="%d" font-size="12" fill="#111827" text-anchor="start">%s</text>' % (cx + 6, y + 4, esc(("%s  " % p if p else "") + n)))
    s.e.append('<text x="%d" y="%d" font-size="12" fill="#374151" text-anchor="end">%s</text>' % (cx - 56, y + 4, esc(sig)))
for i, (p, n, sig, kind) in enumerate(right):
    y = cy + 80 + 44 * i
    s.wire([(cx + cw, y), (cx + cw + 50, y)], kind)
    s.e.append('<text x="%d" y="%d" font-size="12" fill="#111827" text-anchor="end">%s</text>' % (cx + cw - 6, y + 4, esc("%s  %d" % (n, p))))
    s.e.append('<text x="%d" y="%d" font-size="12" fill="#374151" text-anchor="start">%s</text>' % (cx + cw + 56, y + 4, esc(sig)))
y = 575
for t, c in (
        ("No connection: pins 2, 4, 6, 11, 14, 18, 22, 25 (NC on the package); RB0 (7), RB2 (9), RA2 (26) unused on PCB 279857. V6 PCB 61462 uses RB0 and RB2.", "#374151"),
        ("There is no data line to the outside on V6/V7/V8: the PIC talks only to the ISL94208 over I²C. To watch it, clip a logic analyser to SDA/SCL", "#374151"),
        ("(listen only, GND shared, nothing driven). Servicing goes through the ICSP pads on the left. Source: tinfever FW-Dyson-BMS V7 schematic,", "#374151"),
        ("redrawn; analog pin roles differ between PCB revisions, so trace them on your board before relying on them.", "#374151")):
    s.note(20, y, t, c); y += 21
s.save("wiring_dyson_pic_pins.svg")

# 7. ESP32-C3 power board: charge relay + discharge load (separate image from the SMBus bridge) ------------
s = Svg("ESP32-C3 power board  (charge / discharge switch, image power_esp32c3.bin)", 940, 760)
s.box(20, 60, 140, 60, "PC", ["USB (power + data)"])
s.box(20, 150, 200, 330, "ESP32-C3 (power image)", ["4 MB flash, native USB", "a SECOND board: the SMBus", "adapter stays separate"], fill="#eff6ff")
s.wire([(90, 120), (90, 150)], "NC")
pins = ((190, "GPIO4 CHG_EN"), (220, "GPIO5 LOAD_EN"), (250, "GPIO10 LOAD_SET"), (300, "GPIO6 SDA"), (325, "GPIO7 SCL"),
        (350, "GPIO3 ALERT"), (400, "GPIO0 NTC pack"), (430, "GPIO1 NTC load"), (460, "GND"))
for y, lab in pins:
    s.pin(220, y, lab, "r")
s.box(300, 160, 150, 100, "U1 TC4427A", ["dual non-inverting", "driver, VDD = 5 V"], fill="#fef3c7")
s.box(300, 280, 150, 110, "U2 INA226", ["0x40, 3V3, shunt 10 mΩ", "bus = pack voltage"], fill="#fef3c7")
s.wire([(220, 190), (260, 190), (300, 190)], "SIG", "2.2k")
s.wire([(220, 220), (300, 220)], "SIG")
s.wire([(220, 300), (300, 300)], "SDA")
s.wire([(220, 325), (300, 325)], "SCL")
s.wire([(220, 350), (300, 350)], "SIG")
s.wire([(285, 350), (285, 222)], "SIG", None, dashed=True)
s.note(289, 276, "ALERT → BAT54 ×2 → IN A, IN B", "#7c3aed")
s.box(480, 55, 170, 75, "CC/CV charger", ["current-limited, set by hand", "(XL4015/XL4016 or lab PSU)"], fill="#fef2f2")
s.box(650, 160, 100, 60, "K1 relay", ["5 V coil, 10 A"], fill="#fef2f2")
s.wire([(650, 95), (700, 95), (700, 160)], "PWR", "F2")
s.wire([(450, 190), (550, 190), (650, 190)], "SIG", "OUT A → coil (+1N4148)")
s.wire([(700, 220), (700, 330)], "PWR")
s.note(708, 262, "D1 Schottky", "#dc2626")
s.note(708, 277, "(no back-feed)", "#dc2626")
s.box(600, 420, 180, 80, "Load", ["power resistor on heatsink", "OR constant-current stage", "(LM358 + IRFP150N, 12 V)"], fill="#fef2f2")
s.box(600, 540, 180, 50, "Q1 IRLZ44N", ["low-side switch"], fill="#fef2f2")
s.wire([(700, 330), (700, 420)], "PWR", None)
s.note(708, 395, "F3", "#dc2626")
s.wire([(700, 500), (700, 540)], "PWR")
s.wire([(450, 220), (560, 220), (560, 565), (600, 565)], "SIG", "OUT B → gate")
s.wire([(220, 250), (260, 250), (260, 405), (585, 405), (585, 470), (600, 470)], "SIG", None, dashed=True)
s.note(268, 418, "PWM → RC filter → CC reference (CC stage only)", "#7c3aed")
py = {"+": 330, "-": 470}
s.box(810, 290, 120, 220, "Battery pack", ["PACK+ / PACK−", "its own BMS", "stays in charge"], fill="#ecfdf5")
s.pin(810, 330, "PACK+", "l"); s.pin(810, 470, "PACK−", "l")
s.res(755, 310, "")
s.e[-2] = s.e[-2].replace('width="16" height="40"', 'width="40" height="16"').replace('x="747" y="310"', 'x="737" y="322"')
s.wire([(700, 330), (737, 330)], "PWR")
s.wire([(777, 330), (810, 330)], "PWR", "F1")
s.note(737, 354, "R010", "#92400e")
s.wire([(450, 300), (727, 300), (727, 322)], "SIG", None, dashed=True)
s.wire([(450, 315), (787, 315), (787, 322)], "SIG", None, dashed=True)
s.wire([(700, 590), (700, 640), (790, 640), (790, 470), (810, 470)], "GND", "thick")
s.wire([(490, 130), (490, 145), (475, 145), (475, 640), (700, 640)], "GND", None)
s.wire([(220, 460), (240, 460), (240, 640), (475, 640)], "GND", None)
s.wire([(220, 400), (250, 400), (250, 690), (870, 690), (870, 510)], "NC")
s.note(640, 685, "pack NTC 10 kΩ B3950, taped to the cells", "#4b5563")
s.wire([(220, 430), (230, 430), (230, 675), (620, 675), (620, 590)], "NC")
s.note(300, 670, "load NTC on the heatsink", "#4b5563")
y = 712
for t, c in (
        ("Every output is OFF by default: 10 kΩ pull-downs on both TC4427A inputs, 2.2 kΩ in series from each GPIO. INA226 ALERT (10 kΩ pull-up)", "#7f1d1d"),
        ("pulls both inputs low through BAT54 diodes on over-current, without the firmware. NTCs: 3V3 → 10 kΩ → GPIO → NTC → GND.", "#7f1d1d"),
        ("Star ground at PACK−: charger −, load return and the board's GND meet there; heavy current never runs through USB. Full parts list: docs/ESP32-POWER.md.", "#374151")):
    s.note(20, y, t, c); y += 16
s.save("wiring_esp32_power.svg")

print("wrote", sorted(os.listdir(OUT)))
