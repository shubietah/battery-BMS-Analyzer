# Hardware setup, wiring and adapter firmware

battery-BMS-Analyzer talks to a battery pack's gauge over **SMBus** (I²C-compatible, 7-bit address `0x0B`,
≤100 kHz). You need an **adapter** between your computer and the pack. Four are supported:

| Adapter | OS | Flash needed? | Logic level | Level shifter? |
|---|---|---|---|---|
| **CP2112** USB→SMBus | Windows + Linux | No (fixed vendor firmware) | 3.3 V | No |
| **ESP32-C3** DIY bridge | Windows + Linux | **Yes** (our firmware) | 3.3 V | No |
| **Arduino Uno / Nano** DIY bridge | Windows + Linux | **Yes** (our firmware) | **5 V** | **Yes** |
| **TI EV2400 / EV2300** | **Windows only** (TI driver) | No (fixed vendor firmware) | 3.3 V | No |

Recommended for laptop packs (TI bq30 / bq40): **CP2112** — no flashing, 3.3 V native, works on both OSes.

## Rules that apply to every adapter

1. **Connect only SDA, SCL and GND to the pack** (plus, optionally, a separate wake supply — next section). Never
   connect the adapter's 5 V / 3.3 V / VOUT pin to the pack's `+` terminal or power the pack from the adapter.
   The gauge is normally powered by the pack's own cells.
2. **Common ground is mandatory.** Without GND shared, nothing works (and levels are undefined).
3. **3.3 V logic.** Packs' SMBus lines are 3.3 V-class. A 5 V adapter (Uno/Nano) needs a level shifter. Check your
   gauge datasheet if in doubt.
4. **Pull-ups.** SMBus lines are open-drain and need ~4.7 kΩ pull-ups to 3.3 V — on a bench pack nothing provides them
   (a laptop mainboard normally does). Many adapter boards include them; measure SDA/SCL to GND with the board
   powered and the pack disconnected: ~3.3 V means pull-ups are present. Use *one* set only.
5. **Identify the pack's SMBus pins before connecting.** Laptop pack connectors differ by model. Look for silkscreen
   `SMD`/`SMC`, `D`/`C`, `SDA`/`SCL` (data/clock), `T` (thermistor), `+`/`−`/`GND`. Never probe unknown pins with a hot
   probe on a connected pack — a short across cells is a fire risk. Use a multimeter on the *disconnected* connector,
   or the maker's service manual. Never use a swollen, hot or visibly damaged pack.
6. Use only on packs you own or are authorised to service.

## Power / wake (optional): when the pack does not answer

The gauge is powered from the pack's own cells. If the cells are **flat or have just been replaced**, the gauge is
**asleep**, or a protection has latched the pack's FETs off, the pack may not answer on SMBus at all. All four
diagrams above show an optional **wake supply** (dashed red/black wires):

1. **Which terminals.** The main power terminals **PACK+** and **PACK−** (the same ones the charger uses — not the
   SMBus pins). PACK− is the same net as the SMBus GND pin.
2. **What supplies it.** Either the pack's own **OEM charger**, or a **current-limited bench supply**. For the bench
   supply: set the voltage to about **cells × 3.7 V** (e.g. 4S ≈ 14.8 V, never above cells × 4.2 V or the pack's
   rated maximum), and the **current limit low — about 100 mA to start**. If the maker documents a pre-charge /
   wake current for that pack, use it (the app caps this helper at 500 mA; use the OEM charger beyond that).
3. **One common ground.** The adapter's GND, the supply's − and the pack's PACK− must be the same ground. No other
   adapter pin (5 V / 3.3 V / VOUT) goes to the pack.
4. **Do it from the app.** *Charge / Discharge → Wake a sleeping pack* drives the same SCPI supply with those
   limits: it applies the low voltage and current, watches for the gauge to answer over your SMBus adapter, then
   switches the supply **off** (or holds it, still limited, if you tick *keep on*). It stops on a timeout, if the pack
   just soaks up the full current limit without waking, or on over-temperature. Connect the SMBus adapter first.
   Without a SCPI supply, use a manual bench supply with the current limit set the same way, or the OEM charger.

**Warnings.**
* Never connect the adapter's 5 V, 3.3 V or VOUT pin to the pack.
* Never exceed the pack's rating, and do not push current into **deeply discharged (~0 V per cell), swollen, hot or
  damaged cells**: that is a fire risk. Replace those cells instead.
* Do not exceed the maker's documented wake/pre-charge current. Our 100 mA starting point is a conservative
  guideline of ours, not a maker figure.
* Watch the pack the whole time; **stop on heat or swelling**. Disconnect the supply when finished.
* Waking a gauge is not a repair: after it answers, read the pack (Read / Health) and hardware-test it before use.

## CP2112 (Windows + Linux)

![CP2112 wiring](img/wiring_cp2112.svg)

* Get a CP2112 breakout (USB-to-SMBus bridge, 3.3 V logic). No flashing. USB IDs `10C4:EA90`.
* Wire SDA→pack SDA, SCL→pack SCL, GND→pack GND. Add 4.7 kΩ pull-ups to the board's 3.3 V only if it has none.
* **Linux:** the app uses hidapi. Install `pip install hidapi` and add a udev rule so you don't need root:
  ```
  # /etc/udev/rules.d/99-cp2112.rules
  SUBSYSTEM=="hidraw", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea90", MODE="0660", TAG+="uaccess"
  ```
  then `sudo udevadm control --reload-rules && sudo udevadm trigger` and replug.
* **Windows:** `pip install hidapi` (the Silicon Labs driver is not required for HID access).
* In the app choose **CP2112** → Connect.

## Arduino Uno / Nano bridge (needs our firmware)

![Uno wiring](img/wiring_uno.svg)

**The Uno does nothing useful until our bridge firmware is flashed onto it.** The app does this for you
(Hardware firmware tab, below).

* Arduino Uno / Nano are **5 V** boards; the pack is 3.3 V. Use a **bidirectional BSS138-type level shifter module**
  (HV = 5 V from the Uno's `5V`, LV = 3.3 V from the Uno's `3V3`, both grounds common).
* Wiring: Uno `A4` (SDA) ↔ shifter HV1/LV1 ↔ pack SDA; Uno `A5` (SCL) ↔ shifter HV2/LV2 ↔ pack SCL; GND common.
* Our firmware keeps the ATmega's **internal pull-ups off** (the Arduino `Wire` library would turn them on and pull
  the lines to 5 V). Pull-ups come from the level-shifter module (usually 10 kΩ on both sides). If edges look slow
  or reads fail, add 4.7 kΩ from each LV line to 3.3 V.
* Opening the Uno's serial port resets it; the app waits ~2 s before talking.

## ESP32-C3 bridge (needs our firmware)

![ESP32-C3 wiring](img/wiring_esp32c3.svg)

* The ESP32-C3 is a **3.3 V** part: wire directly, no level shifter. Default pins: **SDA = GPIO8, SCL = GPIO9**
  (change `PIN_SDA/PIN_SCL` in `firmware/esp32c3/esp32c3_bridge/esp32c3_bridge.ino` and rebuild if your board differs).
* Add 4.7 kΩ pull-ups from SDA and from SCL to the board's `3V3` pin.
* USB: the sketch uses the chip's native USB serial (USB-CDC). To flash a blank/unresponsive board, hold **BOOT**
  while plugging in USB (ROM bootloader).
* **Status:** the ESP32-C3 firmware *source* is included, but it could not be compiled or tested in the project's
  build environment (no ESP32 toolchain there). Build it with `firmware/build_firmware.sh` (needs `arduino-cli` with
  the `esp32:esp32` core) and verify on your hardware. The app only offers to flash images that exist in
  `firmware/dist/`.

## ESP32-C3 power board (charge / discharge switching, separate image)

A second ESP32-C3 can switch a CC/CV charger and a discharge load for **Charge & test → Charge / discharge**, as a
low-cost alternative to SCPI instruments. It is its own firmware image (`power_esp32c3.bin`), not the SMBus bridge.
Parts, wiring and safe first tests: [ESP32-POWER.md](ESP32-POWER.md).

## TI EV2400 / EV2300 (Windows only)

![EV2400 wiring](img/wiring_ev2400.svg)

* Install TI's driver / BQ80xRW control (the same one bqStudio uses) and `pip install pywin32`. Close bqStudio
  first — only one program can hold the adapter.
* EV2400 **Port 1: SMBus** — pin 1.1 VSS (GND), 1.2 SCL, 1.3 SDA, 1.4 VOUT1. Connect GND, SCL, SDA only. SCL/SDA have
  on-board 20 kΩ pull-ups to 3.3 V (TI EV2400 user guide). Leave `VOUT` pins and the 5 V port unconnected.
* EV2300 is the older model; same idea. On **Linux** this adapter is unavailable — the app tells you so and you
  can use a CP2112 or a DIY bridge instead.
* No firmware to flash on these adapters.

### EV2400-style clone adapters (10-pin header)

Some low-cost "EV2400" clones print this 10-pin header (seller diagram, **not verified against TI's EV2400 documentation**):
pin 1 HDQ, 2 HD, 3 GND, 4 GND, 5 SMBC (SCL), 6 SCL, 7 SMBD (SDA), 8 SDA, 9 Vref, 10 Vref. The pairs look duplicated (SMBC/SCL, SMBD/SDA, two GND, two Vref),
so confirm with a meter before connecting a pack. This differs from the TI EV2400 Port 1 pins in the section above (1.1 VSS, 1.2 SCL, 1.3 SDA, 1.4 VOUT, from
TI SLUU446), so do not assume the two connectors are the same. Wire only GND, SCL and SDA to the pack; leave Vref unconnected unless you know your gauge needs it.

The seller's list of chips the clone "works with" (gauges, monitors, chargers, wireless-charging ICs) is shown on the **Tools › Chips** tab as names only.
It is a hardware-compatibility claim, not evidence of unseal or reset support: only the TI bq40z50 family is executable in this app.

## Dyson V6 / V7 / V8 packs: PIC16LF1847 ICSP wiring (reference)

These packs (V6 PCB 61462 and 188002, V7 PCB 279857, V8 PCB 180207) have no SMBus or data line. A Microchip
**PIC16LF1847** runs the pack and talks only to an **ISL94208** cell monitor over I²C inside the pack. The only way in
is the PIC's ICSP pads, with a high-voltage PIC programmer (PICkit 3, 4 or 5; see *Which programmer* below). None of
the four adapters above can do this: ICSP needs an 8.0–9.0 V programming voltage on VPP.

![Dyson PIC ICSP wiring](img/wiring_dyson_pic_icsp.svg)

| PICkit pin | Board pad | PIC16LF1847 pin (UQFN-28) | Connect? |
|---|---|---|---|
| 1 VPP / MCLR | N8-4 VPP | 1 RA5/MCLR/VPP | Yes (the tool applies 8.0–9.0 V) |
| 2 VDD | N8-1 VCC 3.3 V | 17, 19 VDD | **No.** The board runs on its own cells. PICkit VDD can damage the ISL94208 |
| 3 GND | N9 GND | 3, 5, exposed pad VSS | Yes, first |
| 4 ICSPDAT / PGD | N8-2 ICSPDAT | 16 RB7/ICSPDAT | Yes |
| 5 ICSPCLK / PGC | N8-3 ICSPCLK | 15 RB6/ICSPCLK | Yes |
| 6 N/C | none | none | Leave open |

Before you connect:

1. Every cell group must be at 3.0 V or more. Charge low groups on their own at 50–100 mA first.
2. Turn the tool's target power off (PICkit 3 app: *VDD On* unticked; MPLAB IPE: power the target from the board).
3. Wake the board from its own cells: press the trigger button or plug in the charger. A V7 also needs a magnet on
   its reed switch. The LED lights when the PIC is awake.
4. Program memory must stay **unticked**. The stock firmware is read-protected (CONFIG1 `0x0F7C`: CP on, CPD off) and
   has low-voltage programming off (CONFIG2 `0x18FF`), so it cannot be backed up and anything that erases or writes
   program memory deletes it for good. The 256-byte data EEPROM is not protected: it can be read and exported.
5. Read the device and check the device ID is `0x14A0` to `0x14A3` (PIC16LF1847). Export the EEPROM as HEX and keep it
   as the pack's backup.

The ICSP pads have 100 kΩ pull-ups on V6 PCB 61462 and 100 kΩ pull-downs on V7 PCB 279857; both work with a PICkit.
The N8/N9 names come from the reverse-engineered schematics. Other PCB revisions may place the pads differently, so
check each pad with a meter against the PIC pin numbers before you connect. The cells can deliver more than 100 A
into a short: insulate the cell tabs and keep the output terminals free.

### Which programmer, and how to connect each one

Any tool that can do **high-voltage** ICSP (8.0–9.0 V on VPP) on a PIC16LF1847 works. The same five wires go to
the same pads in every case: VPP → N8-4, GND → N9, ICSPDAT/PGD → N8-2, ICSPCLK/PGC → N8-3, and the tool's VDD/VCC
wire stays **off** (N8-1 is only for checking the board voltage with a meter). Whatever the tool:

* target power from the tool **off**, board awake on its own cells;
* **no erase**: on this chip any erase that includes program memory deletes Dyson's firmware, and "Chip erase" /
  "Erase before programming" does exactly that;
* read or write the **data EEPROM (256 bytes) only**. Never program memory or configuration words;
* first read the device ID: `0x14A0`–`0x14A3` means the connection is good.

| Tool | High voltage? | Software | Fits this job? |
|---|---|---|---|
| PICkit 3 | Yes | PICkit 3 Programmer app v3.10 (standalone) or MPLAB IPE | Yes, the method used in the community reports |
| PICkit 4 | Yes, when target VDD ≥ 2.8 V (the board runs at 3.3 V) | MPLAB IPE | Yes |
| PICkit 5 | Yes | MPLAB IPE | Yes |
| MPLAB Snap | **No** (Microchip lists Snap and PICkit Basic as low-voltage only) | none | **No**: the stock firmware has LVP off, so Snap cannot enter programming mode |
| XGecu T56 / T48 / TL866II Plus | ICSP port with programmable VPP | Xgpro | **Check your device list**, see below |

**PICkit 3: full read and write guide.** The PICkit 3 is Microchip's older programmer (clones are common). It can
be driven by two programs. Use **one** of them.

*Software (official Microchip downloads):*

| Program | Where | Notes |
|---|---|---|
| **PICkit 3 Programmer App v3.10** (recommended for this job) | [PICkit3 Programmer Application v3.10.zip](https://ww1.microchip.com/downloads/en/DeviceDoc/PICkit3%20Programmer%20Application%20v3.10.zip), also listed on the [MPLAB ecosystem downloads archive](https://www.microchip.com/en-us/tools-resources/archives/mplab-ecosystem) | Windows. Small standalone app with an EEPROM-only mode; it is what the community reports used |
| **MPLAB X IDE v6.20 or older** (it installs **MPLAB IPE**) | [MPLAB ecosystem downloads archive](https://www.microchip.com/en-us/tools-resources/archives/mplab-ecosystem) | Windows, Linux, macOS. Microchip [dropped PICkit 3 support from MPLAB X v6.25](https://www.microchip.com/en-us/about/media-center/blog/2024/discontinued-ide-support-for-gen3-tools), so the current MPLAB X will not see a PICkit 3 |

The standalone app and MPLAB use different firmware inside the PICkit 3. If the app says the PICkit 3 operating
system does not match, use *Tools → Download PICkit Operating System* and pick the `.hex` file in the app's folder.
MPLAB IPE puts its own firmware back by itself the next time it connects.

*Wiring:* 6-pin header, pin 1 at the ▲ arrow: 1 VPP/MCLR → N8-4, 2 VDD → **not connected**, 3 GND → N9 (connect
first), 4 PGD → N8-2, 5 PGC → N8-3, 6 not used. Hold the wires so they keep contact (or solder short wires to the pads)
for the whole read or write.
The PICkit makes the 8–9 V VPP itself during the read and write; never feed VPP from anything else. Dyson's
firmware cannot be read out or backed up, so only the 256-byte EEPROM is ever read or written.

*READ (backup, and the file you open in the battery app):*

1. All cell groups ≥ 3.0 V. Insulate the cell tabs. Nothing on the pack's output terminals.
2. Plug the PICkit 3 into the PC, start **PICkit 3 Programmer**.
3. *Device Family → Midrange → 1.8V Min*. Leave **VDD PICkit 3 → On unticked** (and leave /MCLR unticked).
4. Untick **Program Memory → Enabled**. Keep **EEPROM Data → Enabled** ticked. The red text *Write and Read EEPROM data
   only* appears. Check it every time before you press any button.
5. Wake the board (trigger button, or the charger; V7 also a magnet on the reed switch), connect the five wires.
6. The status should show *PIC Device Found* and *Device: PIC16LF1847*. If not: check GND and the wake, and try
   again. Do not continue on a different device name.
7. Press **Read**. The EEPROM window fills with 256 bytes (rows 00 to F0).
8. *File → Export Hex*. Save it as e.g. `SN1234_read.hex`. Copy this file somewhere safe: it is the pack's only backup.
9. In the battery app: *Service → Cell replacement*, tick *Dyson V6, V7 or V8 battery*, and open this file.

*WRITE (the patched file the app made, `…_lockclear_….hex`):*

1. Same setup: Program Memory still **unticked**, red *EEPROM data only* text showing, VDD On unticked.
2. *File → Import Hex* and pick the `_lockclear_` file. (Or press **Auto Import Hex + Write Device** and pick it.) Never
   press **Erase**: it wipes program memory too, and Dyson's firmware with it.
3. Press **Write**, then **Verify**. Both must report success.
4. Press **Read** again, *File → Export Hex*, save as e.g. `SN1234_reread.hex`.
5. In the battery app press **Open re-read and verify…** and pick that file. It must show `00 00 7F 00` at
   `0x1E`–`0x21` and the `PS1 V1` header.
6. Disconnect the PICkit, reassemble, bench-test (charge, discharge under load, temperature).

*Using MPLAB IPE instead (v6.20 or older):* pick device `PIC16LF1847` → **Apply**, tool *PICkit 3* → **Connect**.
*Settings → Advanced Mode* (Microchip's default password is `microchip`). Under *Power*, do **not** power the target
from the tool. Under the memory selection, choose to select memories manually and tick **EEPROM only**: untick
Program Memory, Configuration and ID, and make sure no *erase all before program* option is on (labels differ
between IPE versions: verify in MPLAB IPE). Then **Read** and *File → Export → Hex* for the backup; to write,
*File → Import → Hex*, check EEPROM is still the only memory selected, **Program**, **Verify**, **Read** and export the
re-read for the app.

**PICkit 4 / PICkit 5.** 8-pin header, pin 1 at the ▲ arrow: 1 MCLR/VPP, 2 VDD, 3 GND, 4 PGD, 5 PGC, 6–8 not used here.
Wire 1, 3, 4, 5. In MPLAB IPE: *Settings → Advanced Mode*; Device `PIC16LF1847`; *Power*: do not power the target
from the tool; *Memory*: select EEPROM only (Program Memory, Configuration and ID unticked) and turn off any erase
before programming. *Read*, then *File → Export → Hex* for the backup. To write: *File → Import → Hex* (the patched
file), check that only EEPROM is selected, *Program*, then *Read* again and export the re-read.

**XGecu T56, T48 or TL866II Plus (Xgpro).** These program many PICs in circuit through their ICSP port, but we could
not confirm the exact `PIC16LF1847` entry: the open-source minipro copy of the Xgpro chip database has PIC16(L)F1823–1829
and no PIC16(L)F1847 for TL866II Plus/T48/T76, and the T56 list we found was incomplete. So: in Xgpro, *Select IC*,
search `1847`. Use it only if `PIC16LF1847` is listed (not `PIC16F1847`, which is the 5 V part with another device ID).
Then: tick *ICSP port*, **untick** *ICSP_VCC_Enable* (otherwise the programmer powers the board), press *View ICSP
Connection* and wire VPP, PGD (may be labelled SDA/DATA), PGC (SCL/CLK) and GND from its picture to the pads above.
Do not trust a pinout from memory: the header differs between models. Untick *Erase before programming* and any
*Code Memory* / *Config* write options, keep *Data Memory (EEPROM)* only. If your Xgpro has no PIC16LF1847 entry, use a
PICkit for this job. Never pick a similar chip to "make it work".

**Arduino as a programmer.** [PIC16LF1847arduino-programmer](https://github.com/kumdzio/PIC16LF1847arduino-programmer)
(kumdzio, GPL-3) drives ICSPDAT/ICSPCLK from an Uno at 3.3 V logic and needs a separate 8–9 V VPP supply switched in
by hand. It is not part of this app and our bridge firmware cannot do ICSP.

Sources: Microchip online docs *About High Voltage* (MPLAB Snap and PICkit Basic: no high voltage; PICkit 4: high
voltage when VDD ≥ 2.8 V); PICkit 3 app screenshots in tinfever FW-Dyson-BMS issue #34; Xgpro T56/TL866II user guide
(*ICSP port*, *ICSP_VCC_Enable*, *View ICSP Connection*); minipro `infoic.xml` (GitLab, DavidGriffith/minipro).

![Dyson PIC pin map](img/wiring_dyson_pic_pins.svg)

Inside the pack (V7 PCB 279857): RB1/SDA1 (pin 8) and RB4/SCL1 (pin 12) are the I²C bus to the ISL94208 at 7-bit
address `0x50`, with 4.7 kΩ pull-ups to the 3.3 V rail. To watch it, clip a logic analyser to SDA, SCL and GND and
drive nothing. RB5 (pin 13) senses trigger or charger, RA7/RB3/RA6 drive the red/green/blue LED, RA3 takes the
MCP1525 2.5 V reference, and RA0, RA1, RA4 are analog sense inputs whose roles differ between PCB revisions.

Sources (facts only, redrawn; nothing copied): Microchip PIC16(L)F1847 datasheet DS40001453 (pinout) and memory
programming specification DS41439A (VIHH 8.0–9.0 V, LVP, CP/CPD and device ID bits); tinfever,
[FW-Dyson-BMS](https://github.com/tinfever/FW-Dyson-BMS) reverse-engineered schematics of PCB 61462 and 279857 and
the PICkit wiring notes (GPL-3); Mark Roberts, [open-dyson-battery](https://github.com/dr-mark-roberts/open-dyson-battery)
schematics of PCB 188002 and 180207 (MIT); the stock configuration words as read by
[PIC16LF1847arduino-programmer](https://github.com/kumdzio/PIC16LF1847arduino-programmer) (GPL-3).

## Hardware firmware tab: flash / update the Uno or ESP32-C3

Open **Hardware firmware** in the app:

1. Plug in the board. **Disconnect any battery pack.** Flashing only writes the adapter board.
2. Click **Detect**. The app lists serial ports and guesses the board (Uno, CH340 clone, ESP32-C3). Check the
   board and port in the boxes.
3. **Read installed version** asks the board `V` and tells you whether a newer bundled version exists.
4. **Flash bundled firmware…** shows the board and port and asks you to confirm, verifies the image's SHA-256,
   flashes it, then reads the version back with the `V` command. It only says **VERIFIED** if the board reports the
   bundled version (and the right board name).
5. Tools: Uno uses **avrdude** (bundled in the release builds; otherwise `sudo apt install avrdude` on Linux, or put
   `avrdude.exe` from avrdudes/avrdude releases next to the app on Windows). ESP32-C3 uses **esptool** — click
   **Fetch esptool** to `pip install esptool` (asks first; needs internet).
6. Older Nano clones with the old bootloader use 57600 baud (the Uno R3 and newer Nanos use 115200).

### Flash by hand (no app)

```bash
# Uno / Nano (ATmega328P):
avrdude -p atmega328p -c arduino -P /dev/ttyACM0 -b 115200 -D -U flash:w:firmware/dist/bridge_uno.hex:i
# ESP32-C3 (merged image at 0x0):
python -m esptool --chip esp32c3 --port /dev/ttyACM0 write_flash 0x0 firmware/dist/bridge_esp32c3.bin
```
Windows ports look like `COM5`. Test the board with any serial terminal at 115200 baud: type `V` + Enter and it
answers `V fwstudio-diy-bridge 2 uno`.

### Build the firmware yourself

```bash
firmware/build_firmware.sh        # Uno: needs gcc-avr + avr-libc;  ESP32-C3: also needs arduino-cli + esp32 core
```
This writes `firmware/dist/*` and `firmware/manifest.json` (version + SHA-256 per image).

## The bridge protocol (115200 baud, newline-terminated)

| Host sends | Board answers | Meaning |
|---|---|---|
| `V` | `V fwstudio-diy-bridge <version> <board>` | identify (used to verify a flash) |
| `R <cmd hex>` | `R <word hex4>` | SMBus **read** word from command `<cmd>` |
| `B <cmd hex>` | `B <hex bytes>` | SMBus **block** read (strings, ManufacturerData), up to 32 bytes — read only, firmware v3+ |
| `W <word hex>` | `K` | SMBus **write** word to ManufacturerAccess (command `0x00`) |
| `A <40 hex>` | `K` | firmware v4: SMBus block write of exactly 20 bytes to ManufacturerInput (`0x2F`) — the bq30z554-R1 SHA-1 answer |
| `G <word hex>` | `K` | firmware v4: I2C write word to AltManufacturerAccess (`0x3E`) of the gauge at 7-bit `0x55` (bq28z610, bq78z100) |
| `H <reg hex> <n hex>` | `H <hex bytes>` | firmware v4: I2C read of 1–36 bytes from the gauge at `0x55` — read only |
| anything else | `E <message>` | error |

The firmware can write only those three fixed targets: each write function in the board code has its target built
in and takes no address or command from the host.

The firmware is our own independent code (MIT). It is not derived from OpenBatteryInformation. The Makita OBI
firmware is a separate image (<https://github.com/mnh-jansson/open-battery-information>, MIT; its web port is GPL-3.0).
