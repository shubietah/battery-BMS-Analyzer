# Service board firmware: design (PROPOSAL, not written yet)

Target: RP2040 (Raspberry Pi Pico SDK + TinyUSB), MIT licence, in `firmware/rp2040_svcboard/` when it is built.
Goal: **the existing app drives the board without any app change.** The board shows up as one USB device with three
virtual COM ports. Each port speaks a protocol the app already uses.

| USB port (CDC interface) | Protocol | App setting that uses it | App code that talks to it |
|---|---|---|---|
| **COM-A "Bridge"** | the existing bridge line protocol, v4 (`V R B W A G H`) | Connect → adapter "DIY SMBus bridge", port = COM-A | `hw_adapters.DiyBridgeAdapter` |
| **COM-B "PSU"** | SCPI subset (charge source) | Charge / Discharge → transport "serial", target `COM-B`, mode charge. Wake assist. Autocycle PSU | `bms_scpi.Psu`, `WakeAssist`, `bms_autocycle` |
| **COM-C "LOAD"** | SCPI subset (electronic load) | Charge / Discharge → transport "serial", target `COM-C`, mode discharge. Autocycle load | `bms_scpi.Load`, `bms_autocycle` |

Three ports instead of one keep the meaning of `CURR` clear. On the PSU port it is the charge current limit. On the
LOAD port it is the sink current. The app's own code already opens the PSU and the load as two separate
instruments, so each instrument gets its own port. USB descriptors name the interfaces "Shubietah SVC Bridge",
"... PSU" and "... LOAD", so they are easy to pick in Device Manager. The baud rate is ignored (USB CDC).

## 1. Task layout

| Core | Loop | Job |
|---|---|---|
| **Core 1: safety** | 1 kHz timer, highest priority, no USB, no malloc | reads INA228 (V, I), ADC (heatsink NTCs, pack NTC, SDA/SCL/T line voltages, VIN, polarity), checks every limit, drives CHG_REQ / LOAD_REQ / FAULT_CLR, sets LM51772 + DAC setpoints, pets the TPS3431 watchdog **only if every check passed and core 0 reported in within 100 ms** |
| **Core 0: comms** | main loop | TinyUSB, three line parsers, SCPI → request queue → core 1, bridge commands on I²C1 (pack SMBus), status LEDs, flash (limits/calibration) |

Core 0 never touches power hardware. It posts *requests* (`set charge 12.6 V / 1.0 A`, `output on`) into a
lock-free queue. Core 1 checks each request against the limits and either applies it or refuses it with an error
code. That way a parser bug can't switch power on by itself.

## 2. State machine (core 1)

```
 OFF ──OUTP ON (pre-checks OK)──▶ CHG_CONNECTING ──VOUT ramped──▶ CHARGING ─┐
  ▲ ▲                                                                      │ any stop condition, OUTP OFF,
  │ └──INP ON (pre-checks OK)──▶ LOAD_CONNECTING ──────────────▶ LOADING ──┤ host silence, USB gone, E-STOP
  │                                                                        ▼
  └──────────────── FAULT_CLR (cause gone + operator) ◀──────────── FAULTED (hardware latch set)
```

**Pre-checks before anything connects** (all must pass, otherwise the board refuses with `-221` / `-222`):
1. Pack voltage on the pack side of the switch (INA228 VBUS) is between 1.0 V and the configured ceiling + 0.2 V.
2. Polarity is correct (polarity comparator clear).
3. SDA / SCL / T lines read < 5.5 V.
4. Heatsink < 55 °C. Pack NTC (if fitted) < the pack limit.
5. Not FAULTED. E-STOP released. Watchdog healthy. Fan tach OK (load only).
6. The other mode is OFF (charge and load are exclusive. The hardware enforces it too).

**Soft connect (charge):** set LM51772 VOUT = pack voltage + 0.1 V and ILIM = requested current (or route
< 250 mA to the LT3092 wake path) → enable converter → close the port switch → ramp VOUT to the setpoint at
≈ 1 V / 10 ms → CHARGING. **Load:** close the port switch with the DAC at 0 → ramp the DAC to the setpoint
over 50 ms → LOADING.

**Stop conditions checked every 1 ms (any one → OFF):** pack V above the setpoint + 0.2 V or below the user
minimum. Measured current above the setpoint + 10 % for > 20 ms. Pack NTC above the limit. Heatsink above the
derating curve. Power above the cap (55 W charge, 60 W load). Charge current reversed (> 20 mA flowing *out*
while charging). Load current while the load is off (> 20 mA). Converter nFLT. Any hardware latch input. And on
core 0's side: host silence > `SYST:COMM:TIM` (default 30 s) on an active port, or USB suspend / CDC close
(DTR drop) on an active port.

Stops always go OFF in this order: DAC to 0 / LM51772 disabled → wait 1 ms → port switch off. Nothing is ever
retried on its own. The app (operator) must start again.

## 3. SCPI command set (PSU and LOAD ports)

One command per line, `\n` terminated, case-insensitive, short forms as the app sends them. **Queries answer with
exactly one line** (the app's `SerialTransport.query` reads one line). Set commands give no reply (standard SCPI).
Errors go to the error queue (`SYST:ERR?`).

| Command | Port | App sends it from | Board action |
|---|---|---|---|
| `*IDN?` | both | Start test, autocycle | `SHUBIETAH,SVC-BOARD-PSU,<serial>,<fw>` (or `-LOAD`) |
| `*RST` | both | — | this port's output OFF, setpoints back to 0 |
| `VOLT <v>` / `SOUR:VOLT <v>` | PSU | `Psu.set_voltage` | charge voltage setpoint. Refused (`-222`) outside 2.3–25.5 V or above `SYST:LIM:VOLT` |
| `CURR <a>` / `SOUR:CURR <a>` | PSU | `Psu.set_current` | charge current limit. Refused above 3.0 A or `SYST:LIM:CURR`. Values < 0.25 A use the wake path at the highest step ≤ the request (50/100/200 mA), ≥ 0.25 A use the converter |
| `OUTP ON` / `OUTP OFF` | PSU | `Psu.output` | runs pre-checks + soft connect / stops. `ON` refused (`-221`) while the LOAD port has `INP ON` |
| `FUNC CURR` | LOAD | `Load.set_mode("CC")` | accepted. Any other `FUNC` (VOLT/RES/POW) is refused with `-224`, the load stays OFF |
| `CURR <a>` | LOAD | `Load.set_current` | sink current. Refused above 3.0 A, above `SYST:LIM:CURR`, or if `V_pack × I` > 60 W (or the derated value) |
| `INP ON` / `INP OFF` | LOAD | `Load.input` | pre-checks + connect / stop. `ON` refused while the PSU port has `OUTP ON` |
| `MEAS:VOLT?` | both | `measure()` every sample | pack-port voltage (INA228 VBUS), `%.4f` |
| `MEAS:CURR?` | both | `measure()` | PSU: current *into* the pack. LOAD: current *out of* the pack. `%.4f`, 0 when off |
| `MEAS:POW?`, `MEAS:TEMP?` | both | (extension) | power. Heatsink °C, pack NTC °C, board °C (comma list) |
| `SYST:ERR?` | both | (extension) | `0,"No error"` or the oldest error, for example `-222,"Data out of range"` |
| `STAT:QUES?` | both | (extension) | bit field: FAULT latch, which cause, E-STOP, watchdog, line-on-VBAT, reversed, over-temp, fan |
| `SYST:LIM:VOLT <v>` / `SYST:LIM:CURR <a>` | both | (extension) | lower the board's own ceilings for this session (can only go *down* from the hard caps) |
| `SYST:COMM:TIM <s>` | both | (extension) | host-silence timeout 5–300 s, default 30 |
| `SYST:FAULT:CLEAR` | both | (extension) | pulses FAULT_CLR. Works only when every cause is gone |

**A refused setpoint never leaves an old, higher value active.** If `CURR 5` is refused, the previous current
stays (it was already inside the limits) and an error is queued. If a refused value arrives while the output is
ON, the output turns **OFF**. This matters because today's app does not read `SYST:ERR?` after a set (listed as an
app follow-up in the README). Turning off is the visible, safe outcome.

**How each app feature maps:**
* *Charge / Discharge tab:* `Psu`/`Load` + `ChargeDischargeTest`. The app's own ceilings are checked first in
  Python. The board checks again against its hard caps. Both are needed.
* *Wake assist:* `WakeAssist` sets `CURR 0.1` → the board picks the 100 mA LT3092 step. The app's 0.5 V-above-pack
  rule plus the board's soft connect (VOUT preset to the pack) mean no current spike when the switch closes.
* *Monitor / Log:* the gauge is read over COM-A (bridge) while COM-B/C give the instrument V/I. This matches how
  the app logs `inst_volts` / `inst_amps` next to the gauge values today.
* *Calibrate (autocycle):* opens PSU and LOAD as two instruments. Only one is ever ON. Rest phases send
  `OUTP OFF` + `INP OFF`. The board's interlock is a second guard.

## 4. Bridge port (COM-A)

Re-uses `firmware/common/bridge_proto.c` unchanged with a new HAL `rp2040_hal.c` (I²C1 at 100 kHz behind the
line guard). It answers `V fwstudio-diy-bridge 4 svcboard` so the app's version check and `DiyBridgeAdapter.probe`
work as they do for the Uno/ESP32-C3. The write restrictions stay exactly as they are: each HAL write function
fixes its own target (SBS 0x0B command 0x00 word, 0x0B command 0x2F 20-byte block, I²C 0x55 register 0x3E word).
None takes an address from the host. Before every bridge transaction the firmware checks that the line-guard
comparator is clear and the pull-ups are on. Otherwise it answers `E lines unsafe`.

## 5. Calibration and limits storage

* Factory calibration (INA228 gain/offset, DAC → current per load channel, LM51772 VOUT error, wake step currents)
  in a flash sector with a CRC. Bad CRC → the board refuses `OUTP ON` / `INP ON` until it is calibrated
  (`-240,"Not calibrated"`).
* Calibration commands (`CAL:...`) only work with the CAL jumper fitted. With the jumper off they are refused.
  The calibration procedure is test T-16 in VALIDATION.md.
* The hard caps (25.5 V, 3.0 A, 55 W charge, 60 W load) are compile-time constants. They can't be raised over USB.

## 6. Firmware testing (before any hardware)

* Host build of the SCPI parser + state machine with a simulated plant (same idea as `firmware/tests` for the
  bridge core). Every stop condition gets a test that injects the fault and checks OFF within one 1 ms tick.
* App-side: run the app's existing `FakeTransport`-based tests against a small Python plant model that speaks the
  board's SCPI subset, so the app → board mapping above is checked automatically in CI.
* Then on a bare Raspberry Pi Pico with the power stage replaced by LEDs (VALIDATION.md T-03).
