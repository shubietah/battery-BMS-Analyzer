# ESP32 power board: low-cost charge / discharge control

**Status: experimental and untested on real hardware.** The firmware compiles in CI and its protocol core passes
host tests, and the app's driver is tested against that same core, but no board has been built and nothing below
has been bench-tested yet. Build it, then run every step of [Safe first tests](#safe-first-tests) before you
connect a pack you care about.

This is a cheaper alternative to the SCPI bench supply and electronic load on **Charge & test → Charge / discharge**.
An ESP32-C3 switches a current-limited CC/CV charger on and off through a relay, switches a discharge load, and
measures the pack's voltage, current and temperature. The app drives it with the same stop limits, stop conditions,
live graph and Autocycle as the SCPI instruments. Choose **Transport = esp32** and set **Target** to the board's
serial port.

![ESP32 power board wiring](img/wiring_esp32_power.svg)

A one-page build sheet with the same diagram, pin table, power paths and parts list, to open on a phone or
print: [ESP32-POWER-wiring.html](ESP32-POWER-wiring.html).

## What it never does

* **It never sets or raises a charge current.** The charger's own current knob sets it. The board only connects or
  disconnects the charger. If the charger is set too high, the board trips on over-current and disconnects it.
* **It never overrides the pack's protection.** It talks only to PACK+ and PACK−, never to the gauge, and it refuses
  to start a charge when the pack voltage is at or below the minimum, which is what an open protection FET or a
  deeply discharged pack looks like. Use the pack's OEM charger or the SCPI *Wake* helper for those packs.
* **It cannot wake a pack.** *Wake a sleeping pack* needs a supply whose current the app can limit, so it stays SCPI
  only and the app says so if you try it with esp32.

## Why it is a separate firmware image, not part of the SMBus bridge

The SMBus bridge (`bridge_esp32c3.bin`) is deliberately narrow: it reads the gauge and can write only three fixed
gauge registers. Switching power has very different failure modes, so it gets its own image (`power_esp32c3.bin`)
on its own ESP32-C3:

1. **Fail-safe stays simple.** The power board's loop does nothing but read its sensors and enforce limits every
   10 ms. Long SMBus transactions or a stuck gauge never delay a trip.
2. **The bridge's safety promise stays true.** Its protocol still cannot switch anything, and the power board's
   protocol cannot touch the gauge.
3. **Any adapter works.** You can read the pack with a CP2112, EV2400, Uno or ESP32-C3 bridge while the power board
   switches the power. The app combines both: gauge readings (cells, SoC) for the stop conditions, and the board's
   own voltage, current and NTC readings for its trips.
4. **An ESP32-C3 board costs a few dollars**, so a second board is cheaper than the risk of sharing one.

## How it stays safe (layers)

| Layer | What it does | Works without |
|---|---|---|
| Pull-down resistors | 10 kΩ on both driver inputs: a reset, unflashed, unpowered or unplugged board leaves the relay open and the load MOSFET off | firmware |
| INA226 hardware alert | The current sensor's latched ALERT pin pulls both driver inputs low through diodes when the current passes the limit (armed for the active direction) | firmware |
| Board trips (every 10 ms) | Over-current, charge over-voltage, discharge under-voltage, current the wrong way, pack over-temperature, load heatsink over 85 °C, sensor missing/open/shorted, 3 failed sensor reads, and the **link watchdog** (no command from the app for 0.5–10 s, default 2 s). Any trip switches **everything off and latches** until *Clear trip* with outputs off | the app |
| Chip watchdog | A hung loop resets the ESP32 within 1 s; it boots latched as `WDT_RESET` | — |
| App keepalive | The app feeds the link watchdog only while its test loop is running. If the loop stops for 30 s or the app closes, the board trips on its own | — |
| App limits | Current and voltage ceilings, Stop V max, Stop temp, and every stop condition (target SoC, cell min/max, time, current) still switch the output off, as with SCPI | — |
| Start checks | Refuses to switch on without limits, while tripped, with the alert active, with a sensor fault, too hot, or outside the voltage window; charge and discharge can never be on together | — |

## Parts list

| Ref | Part | Rating and notes |
|---|---|---|
| — | **ESP32-C3** dev board (SuperMini or DevKitM-1), 4 MB flash, native USB | Your second ESP32-C3; flash it with `power_esp32c3.bin`. Powered from the PC's USB. |
| U1 | **TC4427A** dual non-inverting MOSFET driver (DIP-8) | VDD = 5 V from the board's 5V pin; 0.1 µF + 4.7 µF across VDD. Inputs: 2.2 kΩ in series from each GPIO, 10 kΩ to GND. |
| U2 | **INA226** module | **Replace its R100 (0.1 Ω) shunt with R010 (10 mΩ, 2512, ≥ 1 W)**, or wire an external 10 mΩ shunt. 10 mΩ gives ±8.19 A full scale. Bus input max 36 V. With another shunt, change `POWER_SHUNT_MOHM` and rebuild. |
| K1 | 5 V relay, normally-open contacts rated **≥ 10 A DC at your highest pack voltage** | Coil from U1 OUT A, **1N4148 across the coil**. A common SRD-05VDC-SL-C is rated 10 A at 28 V DC: fine to 6S (25.2 V), not for 7S/8S. |
| D1 | Schottky diode, **10SQ045** (10 A, 45 V) or SR560 (5 A, 60 V) | In series after the relay, anode on the charger side. Stops the pack feeding back into the charger. |
| Q1 | **IRLZ44N** (55 V logic-level) on a heatsink, or IRL540N (100 V) | Low-side load switch. 10 Ω gate resistor from U1 OUT B, 100 kΩ gate to source. |
| R_load | Aluminium-clad power resistors on a heatsink | Current = pack V / R, power = V² / R. Example 4S: two 3.3 Ω 50 W in series = 6.6 Ω → 2.5 A at 16.8 V, about 21 W each. Keep the current below your current ceiling at the **highest** pack voltage. |
| CC stage (optional) | LM358, **IRFP150N** on heatsink with fan, 0.1 Ω 5 W sense resistor, 12 V auxiliary supply | Constant current 0–5 A. Reference from GPIO10 PWM through two RC stages (10 kΩ / 1 µF each) and a 5.6 kΩ / 1 kΩ divider (0–0.5 V). Op-amp + = reference, − = top of the sense resistor, output → 100 Ω → IRFP150N gate. |
| Charger | CC/CV buck module with current and voltage adjustment (XL4015 5 A, XL4016 8 A) or a lab supply | Its own DC adapter. Set the CV and the current limit **by hand** before you start (see below). |
| F1 | Fuse in **PACK+**, next to the pack clip | DC-rated blade fuse, about 1.25 × your current ceiling, never above 10 A. |
| F2 | Fuse at the charger output | The charger's rated current. |
| F3 | Fuse in the load lead | About 1.25 × the load current. |
| NTC1, NTC2 | 10 kΩ B3950 NTC probes | NTC1 taped to the cells, NTC2 on the load heatsink. Each: 3V3 → 10 kΩ (1 %) → GPIO → NTC → GND. |
| Misc | 2 × BAT54, 10 kΩ pull-up for ALERT, wire **≥ 1.5 mm² (16 AWG)** for every power path | |

**Limits of the reference build:** up to **8S** Li-ion (33.6 V, the INA226 allows 36 V) and **8 A** (shunt, relay,
fuse). The firmware refuses limits above these.

## Wiring

| ESP32-C3 pin | Goes to |
|---|---|
| GPIO4 `CHG_EN` | 2.2 kΩ → U1 IN A (10 kΩ to GND). U1 OUT A → relay coil (1N4148 across it) → GND. |
| GPIO5 `LOAD_EN` | 2.2 kΩ → U1 IN B (10 kΩ to GND). U1 OUT B → 10 Ω → Q1 gate (100 kΩ gate–source). |
| GPIO10 `LOAD_SET` | CC stage only: PWM → RC → RC → divider → op-amp +. Leave open with a plain resistor load. |
| GPIO6 SDA, GPIO7 SCL | INA226 SDA, SCL (module pull-ups are enough); INA226 VS = 3V3, address 0x40 (A0, A1 to GND). |
| GPIO3 `ALERT` | INA226 ALERT, 10 kΩ pull-up to 3V3, and two BAT54: anodes on U1 IN A and IN B, cathodes on ALERT. |
| GPIO0, GPIO1 | NTC pack, NTC load (3V3 → 10 kΩ → pin → NTC → GND). |
| 5V, GND | U1 VDD and the relay; GND to the star point at PACK−. |

Power paths:

* **Charge:** charger + → F2 → K1 contacts → D1 → node J → INA226 shunt → F1 → PACK+.
* **Discharge (resistor):** node J → F3 → R_load → Q1 drain; Q1 source → PACK−.
* **Discharge (CC stage):** node J → F3 → IRFP150N drain; its source → Q1 drain; Q1 source → 0.1 Ω sense → PACK−.
  The firmware puts the reference at 0 before it closes Q1, then ramps it over 50 ms, so the stage never starts
  with a spike.
* **INA226:** IN+ on the node J side of the shunt, IN− and VBUS on the pack side. Current into the pack reads
  positive.
* **Star ground at PACK−:** the charger −, the load return and the board's GND meet at PACK− with thick wire. Heavy
  current must never flow through the ESP32 board or the USB cable. The SMBus adapter's GND also goes to PACK−.

The pins avoid the ESP32-C3 strapping pins (GPIO2, 8, 9) and the USB pins (18, 19). If your board differs, change
the `PIN_*` constants in `firmware/esp32c3/esp32c3_power/esp32c3_power.ino` and rebuild.

## Using it in the app

1. **Flash:** *Connect → Hardware firmware*, choose **ESP32 power board**, Detect, then *Flash bundled firmware…*.
   Disconnect the charger, load and pack first. The app checks the image's SHA-256 and reads `V` back.
2. **Charge & test → Charge / discharge:** set **Transport = esp32** and **Target** to the board's port (for example
   `COM7` or `/dev/ttyACM1`). Press **Check board**: it shows the firmware version, shunt, maximum ratings, state,
   pack voltage and both temperatures.
3. The fields map like this:

   | Field | On the board |
   |---|---|
   | Current ceiling (A) | Over-current trip, in firmware and in the INA226 hardware alert |
   | Voltage ceiling (V) | Charge over-voltage trip, and charging is refused at or above it |
   | Stop temp (C) | Pack NTC trip (the board's NTC stands in when no gauge temperature is read) |
   | Pack minimum (mV) | Discharge under-voltage trip, and charging is refused at or below it |
   | Board watchdog (s) | Link watchdog, 0.5–10 s |
   | Load | `resistor` (the resistor sets the current) or `constant current` (Set current is the set point) |
   | Set current (A) | Charge: what you set on the charger, checked against the ceiling. Discharge: CC set point. |

4. **Before every charge, set the charger by hand:** current at or below *Set current*, and CV at the pack's normal
   charge voltage (for example 16.8 V for 4S) and **below the voltage ceiling**, measured at the charger's output.
   The diode drops a few tenths of a volt, so the pack ends a little below the CV: that is the safe side. **Never
   raise the CV to make up for the diode.** The app asks you to confirm this each time.
5. **Start test** asks you to confirm the charger settings, fuses and NTC placement, then switches on. A board trip
   stops the test and names the reason. **Clear trip** clears it once the outputs are off.
6. **Calibrate → Autocycle** uses the same board for both charge and discharge when Transport is esp32, and stops
   the whole run on any board trip.

## Safe first tests

Do these in order, with the pack disconnected until step 5. Stop at the first surprise.

1. **Outputs stay off without firmware.** Power the bare board from USB with U1, the relay and Q1 fitted. Press and
   hold RESET, and also try it before flashing: U1 IN A and IN B must stay **below 0.4 V** and the relay must not
   click. Measure Q1 gate to source: **0 V**.
2. **Board answers.** Flash it, press *Check board*: state `OFF`, both NTCs near room temperature. Unplug an NTC:
   it reads `n/a`, and a start is refused with *temperature sensor fault*.
3. **Discharge on a stand-in.** Use a current-limited bench supply as the "pack" (for example 14.8 V, limit 0.5 A)
   with a small load resistor (47 Ω 10 W gives about 0.3 A). Start a discharge: the measured current should match.
   * Lower the supply below *Pack minimum*: the board trips **UNDERVOLT**.
   * Set *Current ceiling* below the load current (0.2 A) and start: it trips **OVERCURRENT** within a fraction of a
     second.
   * Start again and pull the USB cable: Q1 must switch off at once. Start again and close the app: it trips
     **LINK** within the watchdog time plus 30 s at most.
4. **Temperature trip.** Set *Stop temp* to 30 °C and warm the pack NTC with your fingers or a hair dryer: it
   trips **OVERTEMP**.
5. **First real pack, low current.** A healthy pack at 40–60 % charge, charger current 0.3–0.5 A, current ceiling
   1 A, watchdog 2 s, the SMBus adapter connected so the app sees cell voltages, and a *Max cell voltage* stop of
   4200 mV. Watch the first full charge. Raise the current in steps only after that.

Never use it on swollen, hot or damaged packs, or on cells near 0 V. Stay with the pack and stop on heat or
swelling. Use only on packs you own or are authorised to service.

## Protocol (115200 baud, newline-terminated, decimal)

| Host sends | Board answers | Meaning |
|---|---|---|
| `V` | `V fwstudio-diy-power <version> esp32c3_power` | identify |
| `I` | `I shunt_mohm=10 vmax_abs=36000 imax_abs=8000 tmax_abs=600 tload_max=850 load_fs=5000 wd_min=500 wd_max=10000` | board ratings |
| `L <vmax mV> <vmin mV> <imax mA> <tmax 0.1 C> <wd ms>` | `K` | set the trip limits (refused while an output is on) |
| `C` | `K` | charge relay on (checks above) |
| `D <mA>` | `K` | discharge on; `0` = plain resistor, otherwise the CC set point |
| `O` | `K` | everything off (always accepted) |
| `X` | `K` | clear a latched trip (outputs must be off) |
| `S` | `S <OFF\|CHG\|DSG\|TRIP> <mV> <mA> <pack 0.1 C> <load 0.1 C> <reason>` | status; mA positive = charging |
| anything else | `E <message>` | error |

Trip reasons: `OVERCURRENT`, `HW_OC`, `OVERVOLT`, `UNDERVOLT`, `REVERSE`, `OVERTEMP`, `LOAD_HOT`, `SENSOR`, `LINK`,
`WDT_RESET`, `PANIC_RESET`, `BROWNOUT`.

## Known limits

* Untested on hardware (see the top of this page).
* The constant-current stage is open loop: expect a few percent error from resistor tolerance and the 3.3 V rail.
  The app logs the measured current.
* The NTC readings come from the ESP32-C3's ADC and the 3.3 V rail: about ±2 °C. Below about 3 °C the pack NTC reads
  as a fault, so the board will not run on a cold pack. Charging Li-ion that cold is unsafe anyway.
* With a plain resistor the discharge current falls as the pack voltage falls.
* The relay breaks DC current when it trips. Keep within its DC rating.

## Build it yourself

`firmware/build_firmware.sh` builds `firmware/dist/power_esp32c3.bin` beside the bridge images when `arduino-cli`
with the `esp32:esp32` core is installed. The source is `firmware/esp32c3/esp32c3_power/esp32c3_power.ino` plus the
shared, hardware-independent core `firmware/common/power_proto.c`, which `firmware/tests/power_host_test.c` tests on
the PC. Flash by hand:

```bash
python -m esptool --chip esp32c3 --port /dev/ttyACM1 write_flash 0x0 firmware/dist/power_esp32c3.bin
```
