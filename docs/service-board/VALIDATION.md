# Service board: bench tests and safety validation

**Nothing in this folder has been tested.** This is the order to prove the board, from "no power" to "real
pack". Don't skip ahead: each stage assumes the ones before it passed. Write the date, the board serial, the
firmware version and the measured values for every test in a log. A failed test means stop, fix, and re-run from
the start of that stage.

**Equipment:** bench PSU with current limit (for powering the board *and* for simulating a pack), resistive
dummy loads (power resistors 2–10 Ω / 100 W), a calibrated DMM, an oscilloscope (≥ 50 MHz, 2 channels + current
probe or shunt), a thermocouple or IR thermometer, a heat gun, a fire-safe surface. Real packs come **only** in
stage E.

## Stage A: before power

| # | Test | Pass when |
|---|---|---|
| T-01 | Design review: every protection in README §3 traced to a part on the full KiCad schematic. LM51772 + TPS48110 values from TI's calculators | a second person signs off |
| T-02 | Bare PCB: no shorts between VIN, 12 V, 5 V, 3.3 V, PACK+, GND | > 1 kΩ (or as expected for each rail) |

## Stage B: power-up without a pack (bench PSU as the input, current limit 0.5 A)

| # | Test | Pass when |
|---|---|---|
| T-03 | Firmware on the board, power stage disabled (jumpers out): 3 COM ports appear, `V` answers on COM-A, `*IDN?` on COM-B/C | the app connects to all three |
| T-04 | Power-up state: measure CHG_EN, LOAD_EN, PORT_EN, DAC outputs, LM51772 EN | all LOW / 0 V for 10 power cycles, also with the MCU held in reset |
| T-05 | Input reversed (−20 V, PSU limited to 0.5 A) | no current flows, nothing warms up, board works afterwards |
| T-06 | Input over-voltage: ramp to 30 V | eFuse cuts off at 25.5–26.5 V, PGOOD → FAULT, recovers |
| T-07 | SMBus line guard: SDA, then SCL, then T tied to 25.5 V through the PSU (limit 0.1 A) | RP2040 pins ≤ 3.6 V (scope), FAULT latches, the app shows the line fault, board + PC fine afterwards. Also check SMBus VOL ≤ 0.4 V with a real gauge in stage E |
| T-08 | Watchdog: test build that hangs core 0, then core 1 | SAFE drops within 1.6 s (scope), FAULT LED on |
| T-09 | E-STOP pressed during each state | all outputs OFF in < 1 ms, no restart until released + cleared |

## Stage C: charge source on dummy loads (no batteries)

| # | Test | Pass when |
|---|---|---|
| T-10 | VOUT accuracy 2.3 V → 25.5 V in steps, 10 Ω load | within ±(0.5 % + 20 mV) before calibration, ±0.1 % after |
| T-11 | Current limit 0.25 → 3.0 A into a near-short (0.5 Ω) | regulates within ±5 % before calibration. **Never above 3.2 A** with the I²C DAC set to maximum (resistor clamp) |
| T-11b | Wake path 50/100/200 mA into 0.5 Ω and into a pack simulator | within ±10 %, never above 220 mA |
| T-12 | Short PACK+ to PACK− while charging at 3 A (relay or MOSFET switch, scope on current) | TPS48110 trips in ≈ 4–10 µs, peak current recorded, latch holds, F1 intact |
| T-13 | Back-feed: pack simulator (PSU at 16.8 V, limit 1 A) on the port, board off / converter off / converter set to 12 V | current *into* the board < 1 mA in every case |

## Stage D: electronic load (no batteries)

| # | Test | Pass when |
|---|---|---|
| T-14 | Thermal soak: 60 W (20 V × 3 A from a big PSU) for 2 h, fan auto | heatsink ≤ 70 °C, FET case ≤ 75 °C at 35 °C room. If not, get a bigger heatsink or lower the rating |
| T-15 | Over-temperature: heat gun on the heatsink NTC, fan unplugged | derating from 60 °C, FAULT latch at 85 °C (±3 °C), bimetal opens at 80 °C if the NTC is bypassed |
| T-16 | Calibration: DMM in series and across the port, 5 points per range | stored, CRC OK, then ±0.5 % current and ±0.1 % voltage across the range |
| T-17 | Load step 0 → 3 A → 0 with 1 m leads (scope on current) | no oscillation, overshoot < 10 %, settles < 1 ms. Tune R3/C1 here |
| T-18 | Interlock: send `OUTP ON` while `INP ON` (and the reverse), then force both REQ GPIOs high in a test build | refused by firmware, and with the test build the hardware keeps both OFF |
| T-19 | Host silence: start a load, unplug USB / kill the app | OFF on USB loss at once, and on silence after `SYST:COMM:TIM` |

## Stage E: real packs (only after A–D pass)

Rules: fire-safe surface, never unattended, the pack's own protection left intact, start with a **sacrificial**
healthy 3S/4S pack at 40–60 % charge. The app's own limits are set first (vmax, vmin, tmax 45 °C).

| # | Test | Pass when |
|---|---|---|
| T-20 | Bridge only: read a pack (`V`, SBS reads) through COM-A | same values as the Uno/CP2112 adapter on the same pack |
| T-21 | Pack connected reversed (deliberately, through the 5-pin lead) | nothing flows, FAULT "reversed", pack and board fine |
| T-22 | Wake assist on a pack in shipping/sleep mode | gauge answers, current never above the chosen step |
| T-23 | Charge 1 A to the app's vmax, watching gauge V/I/T vs board V/I | board and gauge agree within 2 %. Stops at vmax. No overshoot |
| T-24 | Discharge 1 A then 3 A to the app's vmin | stops at vmin. Heatsink within limits. Board and gauge agree |
| T-25 | Pack protection trips (discharge a pack that has a low UV threshold) | board sees the current stop, reads it, turns OFF. **No retry** |
| T-26 | One full autocycle (charge-rest-discharge-rest-charge) | completes, no faults, log complete |

**Only after T-26 passes** may the board be called "bench-tested", and only for the pack types actually tested.
Each new chemistry or cell count gets its own T-23 to T-26 run.

## Safety sign-off list (all must be true before regular use)

- [ ] Every row of README §3 has a passing test above (P1–P21).
- [ ] The board starts with everything OFF in every power-up and reset case (T-04).
- [ ] No single firmware fault can turn on charge or load (T-04, T-08, T-18).
- [ ] A slipped SMBus clip on PACK+ damages nothing (T-07).
- [ ] A shorted output trips in hardware (T-12).
- [ ] Back-feed is blocked in every state (T-13).
- [ ] 60 W is sustainable with margin, or the rating is lowered (T-14).
- [ ] The app and the board agree on V/I within 2 % (T-23, T-24).
