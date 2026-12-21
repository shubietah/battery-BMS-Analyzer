# Shubietah battery service board: design proposal

> **Status: DESIGN PROPOSAL ONLY.** Nothing here has been built, simulated in SPICE or tested. Do not order
> boards or use this on a real Li-ion pack until the design review and every validation step in
> [VALIDATION.md](VALIDATION.md) has passed. Values marked *TBD* are set during the design review.
> Part numbers are real catalogue parts picked for this proposal. Check stock and the latest datasheets before ordering.

**One box replaces three:** the SMBus adapter, the bench power supply and the electronic load. It plugs into the PC
over USB and the battery-BMS-Analyzer app drives it with the protocols it already speaks. The app does not need to
change (see [FIRMWARE.md](FIRMWARE.md)).

| Document | What's in it |
|---|---|
| this file | specs, block diagram, every protection, schematic sections, cooling, enclosure |
| [BOM.csv](BOM.csv) | bill of materials (real parts, quantities, what each one is for) |
| [FIRMWARE.md](FIRMWARE.md) | RP2040 firmware design and how it maps to the app's bridge and SCPI protocols |
| [VALIDATION.md](VALIDATION.md) | bench tests and safety validation, in the order to run them |
| [make_diagrams.py](make_diagrams.py) | redraws every picture in `img/` (`python3 docs/service-board/make_diagrams.py`, no dependencies) |

## 1. Target specification

The reference is the NLBA-class bench unit the tool already models: 20 V / 3 A input, 2.3–18.4 V output,
~60 W, 3 A cap. This board covers that range and goes up to 25.5 V for 5S/6S packs.

| | Target | Hard limit (hardware) | Notes |
|---|---|---|---|
| Input | 12–24 V DC, laptop adapter 20 V ≥ 3.25 A | eFuse OVP cut-off ≈ 26 V, ILIM 3.5 A (latch-off) | reverse polarity blocked |
| Charge / wake output | 2.3–25.5 V, 0–3.0 A, ≤ 55 W | LM51772 ILIM resistor clamp ≈ 3.2 A, port OV ≈ 26.5 V | 10 mV steps up to 24 V, 20 mV above |
| Wake current (gauge wake-up) | 50 / 100 / 200 mA (LT3092) | 200 mA by the part itself | the app's wake helper caps at 500 mA. Below 250 mA the board uses this path |
| Electronic load | 0–3.0 A (2 × 1.5 A), ≤ 60 W, pack 1–25.5 V | heatsink 85 °C comparator + 80 °C bimetal | constant current only (CC) |
| Measurement | V, I, P, charge (INA228 20-bit), pack NTC, 2 heatsink NTCs | INA228 ALERT → hardware latch | V ±0.1 %, I ±0.5 % after calibration (target) |
| Pack comms | SMBus 100 kHz (0x0B), I²C gauges at 0x55 | lines survive 25.5 V shorts | same bridge commands as the Uno/ESP32 adapter |
| PC link | USB full speed, isolated (ADuM3160) | | 3 virtual COM ports |

The charge output is capped at 55 W, not 76.5 W (25.5 V × 3 A). A 20 V / 3.25 A adapter can't deliver more
after converter losses. The firmware lowers the current limit at high voltage (for example 3 A up to 18.3 V,
2.15 A at 25.5 V).

## 2. Block diagram

![Block diagram](img/block_diagram.svg)

The power path, left to right: input eFuse → buck-boost charge source (plus the small wake current source) →
back-feed block → **pack port switch** → shunt → fuse → PACK+. The electronic load hangs off the switched side
of the port switch, so **one switch disconnects both charging and discharging**. The orange lines are the hardware
safety chain. It decides alone whether the port switch, the charger and the load may turn on. The MCU can only
*request* them.

## 3. Every protection, and what it protects against

| # | Hazard | Protection (hardware first) | Backup | Section |
|---|---|---|---|---|
| P1 | Adapter plugged in reversed | TPS2663 B-FET blocks reverse current | TVS SMBJ28A | 1 |
| P2 | Wrong adapter (> 24 V) / input surge | TPS2663 OVP cut-off ≈ 26 V | TVS, 60 V-rated input parts | 1 |
| P3 | Short / overload inside the board | TPS2663 fast trip + current limit 3.5 A, latch-off | PGOOD → fault latch. Firmware input-power cap | 1 |
| P4 | **Output short (PACK+ to PACK−, clip slips)** | TPS48110-Q1 short-circuit trip in ≈ 4 µs, latch-off | 4 A fast fuse F1. INA228 ALERT. LM51772 current limit | 3 |
| P5 | **Over-current into or out of the pack** | LM51772 average current limit (DAC) + resistor clamp ≈ 3.2 A. E-load DAC full scale 1.56 A/channel | TPS48110 IWRN timer. INA228 ALERT (hardware threshold). Firmware stop | 2, 3, 4 |
| P6 | **Pack connected reversed** | Back-to-back port FETs: OFF = blocks both directions. Polarity comparator → latch | Fuse, TVS | 3 |
| P7 | Over-voltage on the pack | Firmware never sets VOUT above the user ceiling. LM51772 OVP | TPS48110 OV ≈ 26.5 V → off. INA228 bus-over-voltage ALERT | 2, 3 |
| P8 | **Pack feeding back into the charger** (charger off, power cut, pack higher than VOUT) | LM74700-Q1 ideal diode + FET (20 mV regulation, < 0.75 µs reverse block) | Port switch OFF whenever CHG_EN is low | 2 |
| P9 | **Charging and discharging at the same time** | Hardware logic: CHG_EN = SAFE·CHG·¬LOAD, LOAD_EN = SAFE·LOAD·¬CHG | Firmware refuses `OUTP ON` while `INP ON` | 6 |
| P10 | **Over-temperature (load heatsink)** | NTC comparator latches at 85 °C. Bimetal 80 °C cut-out removes op-amp supply | Fan PWM curve. Firmware derating from 60 °C | 4, 6 |
| P11 | **Pack over-temperature** | Firmware stop at the user limit (app default 45 °C) on pack NTC or gauge temperature | Board-level hard stop 60 °C on the external NTC | FW |
| P12 | Port FET over-temperature | TPS48110 remote diode sensing → FLT_T → latch | | 3 |
| P13 | **SMBus / SDA / SCL / thermistor line touching VBAT** | 60 V 2N7002 isolating stage per line + PTC + TVS. RP2040 pins never exceed 3.3 V | > 6 V window comparator → latch. Pull-ups stay off until the lines read safe | 5 |
| P14 | Load MOSFET outside its safe operating area | Linear-rated IXTH75N10L2, two in parallel (≤ 30 W each), firmware power cap 60 W | Temperature latch | 4 |
| P15 | **Firmware hang / crash / wrong code** | TPS3431 watchdog (≈ 1.6 s) → SAFE low → everything OFF | Brown-out reset leaves all enables low (pull-downs) | 6 |
| P16 | PC crash, app crash, USB cable pulled | Host-silence timer (default 30 s, app polls every 5 s) → outputs OFF. USB suspend/disconnect → OFF at once | Watchdog | FW |
| P17 | Operator needs to stop *now* | Latching mushroom E-STOP drives SAFE low in hardware | App "Stop" button | 6 |
| P18 | Inrush when connecting the charger to a pack | Soft connect: VOUT preset to pack voltage, switch closes, then VOUT ramps under the current limit | TPS48110 IWRN | FW |
| P19 | Ground loop / fault current through the PC | ADuM3160 USB isolation | | 2 |
| P20 | Over-discharge | Firmware stop at the user's minimum pack voltage (app `vmin`) | Pack's own protection still works: the board never overrides it | FW |
| P21 | Board unpowered with a pack connected | Port FETs off by default (no gate drive), body diodes opposed | | 3 |

**Same guardrails as the app.** The board never forces current. It never talks to the pack's protection FETs.
It never writes to the gauge on its own. Every gauge write goes through the bridge commands the app already
gates (MAC 0x00 word, 0x2F 20-byte block, 0x3E word at 0x55). If the pack's protection opens, the board just
reads the result and stops. A breached limit turns the output OFF. It is never "retried harder".

## 4. Schematic sections (simplified, key parts only)

These are review drawings. They are **not** a netlist. Compensation, bootstrap, soft-start and most decoupling are
left out. The full schematic is drawn in KiCad after the review (see "next steps").

### 4.1 DC input protection and aux rails
![Section 1](img/sch_1_input.svg)

### 4.2 Charge source, back-feed block, wake path
![Section 2](img/sch_2_charge.svg)

Why the wake path exists: the LM51772's I²C current limit works from 5 mV to 70 mV across its sense resistor
(0.5–7 A at 10 mΩ, TI SNVSC22). With 20 mΩ the range is 0.25–3.5 A in 25 mA steps. That is too coarse for the
50–200 mA the app uses to wake a sleeping gauge. A separate LT3092 current source handles that. It can't exceed
200 mA by design and has its own thermal shutdown.

### 4.3 Pack port: two-way switch, short-circuit trip, measurement
![Section 3](img/sch_3_port.svg)

### 4.4 Electronic load (one of two channels)
![Section 4](img/sch_4_load.svg)

### 4.5 SMBus line guard
![Section 5](img/sch_5_smbus_guard.svg)

### 4.6 Hardware safety chain
![Section 6](img/sch_6_safety.svg)

## 5. Cooling

| Source | Worst case | Plan |
|---|---|---|
| E-load FETs | 60 W total, 30 W each | one shared heatsink + 60 mm fan |
| Buck-boost | ≈ 3–5 W at 55 W out (≈ 92–95 %) | copper pours, in the heatsink air stream |
| LT3092 wake source | < 0.4 W (VOUT kept ≈ 1.5 V above the pack) | PCB copper |
| Sense resistors, port FETs | < 1 W | PCB copper |

**Heatsink size:** IXTH75N10L2 RθJC = 0.31 °C/W (Littelfuse datasheet). With a 0.2 °C/W insulating pad, each
FET at 30 W sits about 15 °C above the heatsink. Littelfuse rate its FBSOA at TC = 75 °C, so keep the heatsink at
70 °C or less with 35 °C room air. 60 W / (70 − 35) °C means the heatsink + fan must be **≤ 0.58 °C/W**. A
≈ 100 × 80 × 40 mm finned aluminium heatsink with a 60 mm fan usually does this. A small tower CPU cooler
(≥ 65 W TDP class) also works and is cheap. **Measure it** (test T-14) before trusting the 60 W rating.

**Fan control:** 4-pin 12 V PWM fan. Speed follows the hotter heatsink NTC: off below 35 °C, 100 % from 55 °C.
The fan tach is monitored. A stopped fan with load ON means FAULT.

**Derating:** the firmware lowers the allowed load power linearly from 60 W at 60 °C to 0 W at 80 °C. The 85 °C
comparator and the 80 °C bimetal cut-out are hardware backstops. They don't depend on the firmware.

## 6. Enclosure and connections

* **Metal case** (aluminium or steel, about 220 × 160 × 90 mm), not plastic. Air in at the front, out through the
  heatsink at the back. Keep the fan intake clear.
* **Front:** red latching mushroom E-STOP, 4 status LEDs (power, charge, load, FAULT), fuse holder for F1,
  4 mm PACK+ / PACK− binding posts (red/black), keyed 5-pin service connector (Molex Micro-Fit 3.0: PACK+, PACK−,
  SDA, SCL, T).
* **Back:** DC input (5.5 × 2.5 mm barrel *and* XT30), USB-B (isolated), fan exhaust.
* **Service lead:** 5-pin keyed cable to the pack, plus a breakout to mini-hook clips for odd connectors. PACK+ and
  PACK− in 18 AWG silicone wire. SDA/SCL/T in a separate thinner lead so they can't share a clip with PACK+.
* **Labels on the case:** "Li-ion — never leave unattended", input rating, output limits.
* **Work area (not part of the board, but required):** a fire-safe surface (ceramic tile / steel tray) or a
  LiPo-safe bag for the pack, a Class D / sand bucket nearby, and never charge a swollen, hot or punctured pack.

## 7. What is deliberately NOT in this design

* No "force" mode, no bypass of the pack's protection, no high-voltage pulse "revive". The app doesn't have one
  and the board doesn't either.
* No wireless control. The ESP32 was considered, but the RP2040 was picked: no radio means no remote way to
  switch on a Li-ion charger, two cores give the safety loop a core of its own, and it supports 3 USB CDC ports
  easily (TinyUSB).
* No constant-voltage / resistance / power load modes. Constant current only, which is what the app uses.
* No mains (AC) input inside the box. It runs from an external, certified laptop adapter.

## 8. Next steps (after the owner's review)

1. Design review of this proposal (owner + one more pair of eyes on the power stage).
2. Full KiCad schematic + LM51772 / TPS48110 calculations from the TI quick-start calculators.
3. 2-layer bring-up PCB *without* the e-load, then the full 4-layer board.
4. Firmware (FIRMWARE.md) on a Raspberry Pi Pico first, against a resistive dummy load.
5. Every test in VALIDATION.md, in order. Only then a real pack, and only a sacrificial one first.

App follow-ups, **not** part of this proposal (each a separate, small change): a "Service board" preset that
picks the three COM ports, reading `SYST:ERR?` after each setpoint so a refused value shows in the app, UF2
flashing for the RP2040, and showing the board's fault flags (`STAT:QUES?`) in the status bar.

## Sources

* TI LM51772 datasheet SNVSC22D (I²C buck-boost, 1–24 V in 10 mV / 3.3–48 V in 20 mV steps, current limit 5–70 mV, I²C 0x6A/0x6B)
* TI TPS4811-Q1 datasheet SLUSEE5E (smart high-side driver, back-to-back FETs, 4 µs short-circuit trip on TPS48110)
* TI TPS2663 datasheet SLVSE94G (60 V 6 A eFuse, reverse-polarity B-FET driver; TPS26630 = adjustable OV cut-off)
* TI LM74700-Q1 datasheet SNOSD17G (ideal diode controller, < 0.75 µs reverse block)
* TI INA228 datasheet SLYS021A (85 V, 20-bit power/energy/charge monitor, 75 µs alert)
* TI TPS3431 datasheet SNVSB66A (programmable watchdog) · TI OPA2192 datasheet SBOS620E (36 V RRIO op-amp)
* Analog Devices LT3092 product page (200 mA two-terminal current source, 1.2–40 V)
* Littelfuse IXTH75N10L2 / IXTT75N10L2 datasheet (linear L2 MOSFET, RθJC 0.31 °C/W, FBSOA)
