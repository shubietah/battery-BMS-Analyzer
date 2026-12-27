# Dyson cordless vacuum packs

The **Controller → Dyson** menu includes PIC EEPROM service, V11/V15 listen-only telemetry, and V12 Detect Slim firmware reference. The app does not flash battery firmware.

| Controller choice | Packs | Hardware | What you get |
|---|---|---|---|
| Dyson V11 / V15 • data line | V11 and V15 (SAMD20 + bq7693x) | 3.3 V USB-serial adapter, RX only | State of charge, runtime estimate, charger and trigger state, from the pack's own replies |
| Dyson V6 / V7 / V8 • PICkit | V6, V7 (SV11), V8 (SV10) (PIC16LF1847 + ISL94208) | PICkit 3 or 4 | Decoded EEPROM: firmware name, runtime counter and fault log for FU-Dyson-BMS packs; raw bytes for stock packs. LED code guide |

## V11 / V15: listen-only read

The pack and the vacuum share one half-duplex data wire at 115200 baud, 8N1. The vacuum asks; the pack answers.
The app only listens.

1. Wire a 3.3 V USB-serial adapter (CP2102, CH340, FT232 at 3.3 V): **RX** through a 1 kΩ resistor to the pack's
   data pin, **GND** to pack negative. Leave **TX** unconnected. Never connect the adapter's supply pins.
2. Fit the pack to the vacuum (or tap the wire between them on a fixture).
3. Choose **Dyson → Dyson V11 / V15 • data line**, pick the port in **Device / port** at the top and press **Read Dyson** (or Connect).
4. Pull the trigger or put the vacuum on its dock. The app keeps listening until it hears a pack data reply whose
   CRC-32 checks out, then beeps once, stops and shows the reading. Press **Stop** to cancel.

The report shows state of charge (0.01 % steps), the runtime estimate (the pack fills it in while the motor runs),
charger connected, trigger, two further fields whose meaning is not confirmed yet, the frame counter and the raw
frame. The line carries no cell voltages; measure the cells and use the 4S–23S CSV profile for those.

The app never sends the vacuum's handshake. That frame switches the pack's output on, so a reader that sent it
could power whatever is connected. The serial wrapper in `bms_dyson.ListenOnly` refuses to transmit.

Frame format used (re-expressed facts, checked here against more than 9,000 recorded pack replies):

* Frames start and end with `0x12`. Inside a frame `0x12` is sent as `DB DE` and `0xDB` as `DB DD`.
* Byte 1 is the length (frame size minus 5), byte 3 the type, byte 8 a rolling counter.
* The pack data reply is type `0xC1`, length `0x38`, followed by records of status (1), key (3), length (2, little
  endian) and value. Keys: `10 00 81` trigger, `10 01 21` charger connected, `10 0D 25` state of charge × 100,
  `10 02 22` runtime in seconds, `10 05 81` and `10 06 81` not confirmed.
* The pack reply ends with a reflected CRC-32 (polynomial 0x04C11DB7, start value 0xA92549BD, no final XOR) over
  bytes 1 to the end of the records. The vacuum's data request (type `0x53`) ends with a CRC-16 (polynomial 0xC9A7,
  processed reflected as 0xE593, start value 0xF69C).

## V6 / V7 / V8: PIC EEPROM read

These packs have no data line: the ISL94208 passes cell voltages to the PIC as analog signals, so nothing can be
read from outside without a programmer.

1. Open the pack and connect a PICkit 3 or 4 to the PIC's ICSP pads.
2. Power the board from its own cells. Set the PICkit **not** to power the target: PICkit VDD can damage the ISL94208.
3. Wake the board (press the trigger button; a V7 may need a magnet on its reed switch). The LED lights when awake.
4. Read the device with EEPROM selected:
   * **MPLAB IPE / PICkit 3 app:** Read, then export the HEX file (EEPROM area included), or copy the EEPROM window
     as hex text into a `.txt` file.
   * **MPLAB X:** Read Device Memory, Window → Target Memory Views → EE Data Memory, Export Table (0x00–0xFF).
5. Choose **Dyson → Dyson V6 / V7 / V8 • PICkit** and press **Open PICkit EEPROM read…**.

Accepted files: Intel HEX (EEPROM at byte address `0x1E000`, one byte per program word), copied hex text with or
without an address column, text with a zero byte after each value, and a raw 256-byte `.bin`.

* **FU-Dyson-BMS firmware** (tinfever): firmware name, total runtime since flashing (32 ms ticks) and every logged
  fault with its time and whether the trigger or charger was active.
* **Stock Dyson firmware:** Dyson's layout is not public, so the bytes are shown as read. Keep the read as a backup.
* **All `0x00`:** probably read-protected (CPD) or a failed read. **All `0xFF`:** blank.

**LED codes** lists the stock 32-red-blink lockout and the FU-Dyson-BMS colour and error codes.

### Clear fault log, restore a backup, or edit bytes

All three work the same way. The app never talks to the PIC itself: it makes an EEPROM-only HEX file that you
write with the PICkit, then checks your next read.

1. Open the pack's EEPROM read (above). Tick **Authorised for this pack**.
2. Choose one:
   * **Clear fault log…** (FU-Dyson-BMS packs only): sets 0x20–0xFF to `FF` and the next-log pointer at 0x19 back
     to 0x20. Firmware name and runtime counter stay. Refused on stock packs, whose layout is not public.
   * **Restore backup…**: puts back a full EEPROM read taken from this same pack earlier. On a stock pack this is
     the one reported way (EEVblog, tinfever) to undo the 32-blink lockout without new firmware.
   * **Edit EEPROM (hex)…**: offset / 16 bytes / ASCII editor. Double-click a byte or type an offset and bytes.
     Changed bytes are marked and listed.
3. The app first saves a backup of the current read as `.bin` and `.hex` and reads it back. It then shows exactly
   which bytes change and asks before saving the file to program.
4. Write the file with the **PICkit 3 Programmer App v3.10**: Import Hex, untick Program Memory, keep EEPROM Data,
   Write. Do not erase or write program memory on a stock pack: Dyson's firmware is read-protected and would be lost.
5. Read the pack again and press **Verify read-back…**. The app compares every byte; only the runtime counter may
   move if the pack woke up.

What clearing does **not** do:

* FU-Dyson-BMS does not lock the pack. Its fault log is history; the firmware rechecks cells, temperatures and
  current at every wake, so a fault that is still there comes back.
* A stock pack with 31/32 red blinks is not unlocked by clearing a log. Its lockout lives in Dyson's own EEPROM
  data. Use **Service (writes) → Cell replacement → Dyson** (patches only bytes 0x1E–0x21, from the kumdzio
  unlocker), or **Restore backup…** with a pre-lockout read of the same pack or the known-good image for the same
  PCB. Otherwise the fix is replacement firmware. Either way, replace or balance the cells first: a pack that
  locked itself usually has a bad cell group.

**V10 (SV12)** uses the same delimited frames, but its data reply has not been decoded by anyone yet, so the reader
would keep listening without a result. V10 is not offered until a V10 capture can be decoded and checked.

## How to connect

The **How to connect** button in each Dyson entry shows the wiring in the app. In short:

| Tool | Pack | Wiring | Pack state |
|---|---|---|---|
| 3.3 V USB-serial | V11/V15 read | RX via 1 kΩ to the data line, GND to B−, TX and supply pins open | on the vacuum, trigger pulled or docked |
| PICkit 3/4 | V6/V7/V8 | 1 VPP, 3 GND, 4 ICSPDAT, 5 ICSPCLK; pin 2 VDD left open | opened, cells above 3.0 V, board awake (V7: magnet on reed switch) |
| SWD probe | V10/V11/V15 firmware | SWDIO (PA31), SWCLK (PA30), RESET, GND, VTref sense only | opened, board awake |

## SWD programmer setup

Open **Connect → Adapter firmware → SWD programmers…** or **Dyson → Firmware → SWD programmers…**. The setup page covers generic factory-programmed USB CMSIS-DAP/DAPLink probes, Raspberry Pi Pico/Pico H (RP2040), and Pico 2/Pico 2 H (RP2350). For the Pico use the matching official Raspberry Pi Debug Probe v2.3.1 UF2, downloaded and checked against the publisher SHA-256 before saving. The browser release link and local file checker are a fallback for older Windows TLS stacks. Disconnect all target wiring before installing the probe firmware; use BOOTSEL and manually copy the verified file to the correct Pico. For an unknown DAPLink clone no generic firmware is offered. The app does not erase or program a battery and does not automatically flash a programmer. OpenOCD is external; physical Windows 7 USB and SWD testing remains pending. See [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html) and [official firmware release](https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1).

## Replacement firmware

**Firmware → Upstream releases…** lists V10 v1.2 and V11/V15 v1.0.1 publisher assets and PCB reference links. Download the selected file in your browser, then import it into the local library; the app checks its size and publisher SHA-256 (where available). V10 publisher hashes are unavailable, so those files remain unverified. Verify the actual PCB and MCU separately. This is a file workflow, not a hardware programmer.

**Firmware** lists the matching file for each pack (also in `firmware/dyson/manifest.json`) with steps.
**Check firmware file…** shows a file's SHA-256 and what it is (PIC firmware, PIC EEPROM image, SAMD20 image) and
compares it with the manifest. Flashing is one-way and stays outside the app.

* Bundled: tinfever FU-Dyson-BMS V1 (`firmware/dyson/tinfever-FU-Dyson-BMS/`), GPL-3 with its COPYING.
* Your library: **Firmware → Import my stock file…** keeps your own stock Dyson files (V10 stock image, stock
  EEPROM images) in the app's private firmware library on your computer (Tools → Firmware library). They are
  Dyson's code and data, so the public app never ships them. The picker offers bundled open firmware, your stock files or another file.
* Recognised by checksum, not bundled: known-good stock EEPROM images for PCB 61462, 188002 (SV03, SV04), 180207
  and 228499. On a stock pack, **Restore backup…** with the image for the same PCB is the EEPROM fix for the
  32-blink lockout; the app warns when the pack's firmware tag (for example `PS1 V16.000.09`) differs.

* V6/V7/V8: PICkit 3 Programmer App v3.10, target not powered by the PICkit, board awake, Import the FU-Dyson-BMS
  `.hex`, Write. Back up the EEPROM first.
* V10/V11/V15: SWD probe and OpenOCD with the project's `openocd_samd20` config for your probe. The security bit
  forces `at91samd chip-erase` first, which removes Dyson's firmware for good; then `program <file> verify reset`.
* The stock firmware cannot be extracted first: the PIC's program memory reads as zeros (code protection) and the
  SAMD20's security bit blocks reads.

## Not in this app

* Flashing firmware. It is one-way and would only be added with the owner's explicit go-ahead.
* Clearing the stock lockout by command. Dyson packs have no such command.

## Safety

These packs can deliver well over 100 A into a short. Work on an isolated fixture, with nothing connected to the
output when the pack is open. A pack that locked itself out usually has a weak or unbalanced cell group: measure
every group before charging.

## Sources and licences

Facts only; no code or data files from these projects are included. This app stays MIT.

* V11_Dyson_BMS (David Pye, Vladislav Gyurov; GPL-3): frame layout, byte stuffing, CRC parameters and field
  meanings (`protocol.c`, `crc.c`), and the published bus captures used to check the decoder. One recorded pack reply
  is used as a test vector in `tests/test_dyson.py`.
* V10_Dyson_BMS wiki (David Pye; GPL-3): the V10 and V11 share the delimited frame format; V10 data not decoded.
* FU-Dyson-BMS (tinfever; GPL-3 with a hardware addendum): EEPROM layout, fault bits and LED codes, and the PICkit
  wiring warning.


## V12 toggle firmware and additional research

For V12 Detect Slim, open **BMS profiles → Firmware → Upstream releases**. The separate
[`Dyson_V12_BMS_v1.0.1_toggle.hex`](https://github.com/vladislav1983/V11_Dyson_BMS/releases/tag/v1.0.1)
is GPL-3.0-or-later, 75,748 bytes, SHA-256
`2ea67b301f478ac2d260a309f4eb235919183b2fa7b7e8805882cfb67d487bdb`.
The local file reviewed in this audit matches the publisher's digest. This identifies the file,
not a safe or universally compatible pack. Its upstream requirements are ATSAMD20E15,
BQ7693003 at I²C 0x08, and 7S; V10, LPC804 and motor-controller boards are excluded.
Use the toggle variant only for the matching V12 board. No V12 live reading has been validated.
The V11 SWD PCB photograph is not a V12 pinout. Follow board-specific upstream references.

| Source | Evidence | Status in app |
|---|---|---|
| [ottelo9 V6/V7/V8](https://github.com/ottelo9/Dyson-BMS-V6V7V8/releases/tag/2026-03-02) | Separate V6/V7 and V8 ZIP assets (publisher SHA-256 available) | Research only; verify archive contents, hardware, and license addendum before integration |
| [Pr0metheus2 Boost/Eco](https://github.com/Pr0metheus2/Dyson-BMS-V6-V7-V8-Dual-mode-Boost-Eco/releases) | V6/V7 v3.9 and V8 v3.8 HEX releases | Research only; modified charging behavior, no hardware validation |
| [open-dyson-battery](https://github.com/dr-mark-roberts/open-dyson-battery) | MIT V6 PCB 188002 and V8 PCB 180207 schematics | Educational reference only; prototype lacks charging temperature monitoring |
| [V8 SV25 PCB 233725](https://github.com/tinfever/FW-Dyson-BMS/issues/79) | Board-specific PCB photos | Visual identification only |
| [Coldblackice V11/V15](https://github.com/Coldblackice/Dyson_V11_BMS) | ST-Link V2 SWD documentation; no published release assets found | Research only |
| [V10 upstream continuation](https://codeberg.org/davidmpye/V10_Dyson_BMS) | Source repository moved from GitHub | Reference only; independently confirm release and digest |

## Private local import

Original Dyson code, EEPROM dumps and unlicensed archives are **not redistributed**.
Extract your own ZIP, RAR or 7z archives with a trusted local archive tool, then use
**Firmware → Import local…** to add only the actual HEX, S-record, ELF or BIN file.
The generic Firmware library also supports importing recognised files from an extracted folder
(one folder at a time). The app calculates SHA-256 and stores the image locally;
do not execute any scripts, installers or utilities found inside archives.
Archive extensions are not proof of format. A 512-byte unknown EEPROM file is not assumed to be
a valid 256-byte PIC EEPROM or a complete firmware image. Unknown stock files require
independent provenance and exact board identification before use. No uploads are performed.
