# battery-BMS-Analyzer

**© 2026 Shubietah · Windows and Linux**

### Portable desktop 1.9.0 (release candidate)

Windows users can run the single executable from [Releases](../../releases) without pip. For USB setup see **Connect → USB drivers** (or the USB setup button at the top right). MCP2221(A) is an experimental read-only SBS option; EV2400 requires the installed TI runtime on Windows. See [release notes](RELEASE_NOTES.md).

## New in 1.9.0 (not released yet)

CP2112 Recovery Center (Connection › Adapter recovery), the shared global firmware library with one-time
opt-in sharing of eligible open-licence firmware, fail-closed firmware identity checks and fuller laptop ACPI
extraction. The simulated pack is no longer offered in the interface. Status and open issues:
[docs/v1.9-status.md](docs/v1.9-status.md).

## New in 1.8.2

Makita LXT wiring diagram for Uno/Nano and ESP32-C3, board pictures in the Battery workshop, and the simulated pack
hidden from the adapter list.

## New in 1.8.1

Dark workshop design with the approved sections, an Overview dashboard, independent lock / security / permanent-failure status,
read-only controller identification, a dynamic 1S-32S cell monitor, a 7-step cell replacement and firmware library
updates. Every 1.8.0 function is kept: [parity matrix](docs/PARITY-1.8.1.md) · [library updates](docs/LIBRARY-UPDATES.md).
Physical validation pending.

## New in 1.8.0

iRobot Roomba 500/600 and Ninebot Max G30 readers, more vacuum and scooter packs with their honest status, logic-analyser
import (AI-Logic-Analyzer `.sr`, LogicAnalyzer `.lac`), **Battery service → Service tools** (cell-replacement record,
data-flash backup, pre-checks, service error clear, stricter PF clear) and **Bench testing → Pack bench tools** (analog
board check, cell resistance, capacity test, pack history, PDF report). Physical validation pending for all of them.
[Service and bench tools](docs/SERVICE-TOOLS.md) · [Packs and sources](docs/PACK-LINKS.md)

## New in 1.7.1

The Linux download starts on Ubuntu 22.04 and later again (glibc 2.35 or later). No other changes to the application.

## New in 1.7.0

* **Vacuum & other packs** (Diagnostics): read, listen to or replay packs that do not use the laptop SMBus. Decoders for
  Xiaomi G11, Xiaomi M365, Ninebot ES, Metabo CAS, Makita XGT, Bosch PowerPack (CAN), JK UART-TTL, ANT, Seplos V2,
  PACE 2.5, JBD and Daly. Tested with public recordings where they exist, **not yet on real packs**. Reading only: there
  is no reset or write function. Dreame, Roborock and other Xiaomi models are listed as research only.
  [Coverage, sources and recording format](docs/PACK-LINKS.md)

**Laptop battery** now keeps trying until a reading arrives, beeps once and stops. It adds manufacturer, chemistry and manufacture date from the Windows battery driver or Linux sysfs, and has **Extract firmware data…** (the reading, the laptop's ACPI battery tables and, on Linux as root, an optional EC RAM snapshot; read-only). The pack's own gauge firmware can't be read from inside the laptop. See [docs/LAPTOP-BATTERY.md](docs/LAPTOP-BATTERY.md).

## New in 1.5.3

Reset and Lock & keys expose documented individual service actions with compatible-adapter checks, explicit authorization, user-supplied keys and verified readback. BQ40Z60 and BQ78Z100 now have exact controller selections. Active safety faults block individual PF clear and reset. Makita and Dyson retain their separate service workflows; Files menu unchanged. Physical hardware testing pending.

## New in 1.5.2

Makita LXT now uses one port selector, Connect (adapter-only firmware check), Test, Disconnect and Read LXT. Serial handles are released after each transaction. Cell replacement follows the selected controller; Dyson is only shown for its own profile. No new reset sequences.

[Download the latest tested release](../../releases/latest)

## New in 1.5.1

Controller-first adapter selection. Choose a controller, then a compatible adapter and port, check wiring, and connect. The bar now shows adapter firmware requirements and connection capability; inventory does not probe the pack. A read-only connection test is available after connecting. Changing the controller closes an idle shared session and clears authorization. Reference-only packs have no live Connect; alternate workflows open their existing tools or guides. Milwaukee M18 links to the external m18-protocol project; no native M18/M12 driver or new reset commands.

[Connection manager guide](docs/CONNECTION_MANAGER.md)

## Changes in 1.5.0

**Files → Firmware library** adds an offline private archive, 18 source records, optional retrieval of four specific VESC BMS builds, independent backup comparison, target matching, integrity checks, guided file review and technician history. Use **Fetch starter** or import the separate starter ZIP. The app verifies all four SHA-256 hashes. Firmware sources for TI, Lenovo and Dyson are links only.

**Service limits** — No automatic flashing, internal battery firmware extraction or new reset commands. Hardware compatibility has not been tested. Keep the local database private and back it up.

[Library instructions and source index](docs/FIRMWARE_LIBRARY.md)

## Changes in 1.4.3

**Files → Protocol Studio** adds independent JSON profiles, a decoder editor, serial and Linux SocketCAN reception, imported SMBus and I2C payloads, simulated replay and before/after reports. Existing manual key fields and Scripts (advanced) remain available. No custom write or reset commands.

**Laptop battery → Firmware check** shows system identity, OS path and external power. Look up Lenovo, HP, Dell, ASUS and Acer models. This read-only check cannot release the embedded controller or read or flash installed pack firmware. No physical hardware testing was performed.

[Setup, examples and manufacturer references](docs/PROTOCOL_STUDIO.md)

## Changes in 1.4.2

**Chip and adapter guide** — Open **Reference → Chips → Chip guide** or use the shortcut on Reset, BMS profiles, Workshop or EEPROM. The guide follows the selected device. Search for a chip number, pack, protocol or adapter. Changing the guide selection leaves the working controller untouched. Each entry covers supported operations, firmware, interface, wiring limits, checks, service availability and sources. Community tools and vendor listings are labeled separately. No new reset commands.

**USB-UART (TTL)** — Open EV BMS Analyzer → 01 → Interface. Open Port / host to refresh the available serial ports, or type the confirmed COM or Linux tty name. Match the pack's documented electrical level and 8N1 baud rate, then select the exact protocol and group count. For supported JBD or Daly variants use page 03. A UART interface alone cannot identify the BMS. Never substitute it for RS-232, RS-485, SMBus or XGT TR.

**Coverage** — 71 controller choices, three additional TI service choices, 22 EEPROM entries, 70 vendor-only listings and 10 adapter guides. Hardware capability is shown per record. The reference includes untested and offline workflows. No physical devices were tested for this release.

[Read the full guide](docs/CHIP_GUIDE.md)

## Changes in 1.4.1

* **Controller → All families** filters 71 choices across TI gauges, laptop/SBS, power tools, Dyson and smart BMS. All 16 tool and vacuum entries and 23 BMS references are selectable. From **Workshop**, pick a record and click **Open Reset**. The selected profile, adapter guidance, diagnostic checks and recovery status appear together.
* **Adapter selection.** Use CP2112 for supported word reads on confirmed SBS packs, or an Uno with SMBus bridge v4 for block identification. Makita LXT needs separate ArduinoOBI firmware and its fixture. Stock Dyson V6/V7/V8 uses a PICkit file workflow. Internal laptop telemetry uses the operating system.
* **Smart BMS setup** routes JBD, Daly and JK PB to their respective read-only protocol in EV Workshop. Check the transport, electrical levels, port, speed, group count and unit before reading. Other families can use imported data. The interface selector now shares available width with the vehicle list.
* **Offline simulation** illustrates two hypothetical outcomes. Neither sends a command, clears an actual fault or validates a physical repair. Use Workshop & log for source links and test records. A profile marked reference only has no implemented hardware reset. No new hardware write commands were added.

## New in 1.4.0

* **BMS Analyzer → Laptop battery** reads local Windows CIM/WMI or Linux power-supply telemetry without an external adapter. Refresh and save JSON. Missing readings depend on firmware and drivers. No internal firmware dump.
* **Workshop → Tool batteries** searches 16 manufacturer-linked records for Milwaukee, DeWalt, Bosch, Ryobi, Makita XGT, Dyson, Hilti, Metabo and Einhell. V11 click-in and screw-in packs are separate. Record bench findings with Log test. Community reset claims and replacement firmware are references only.
* **Workshop → BMS & reset references** distinguishes 16 TI controller entries, including BQ3060 PFKey documentation, legacy revisions and monitor/protectors. New SBS diagnostic choices require confirmed SBS compatibility. Existing TI, LXT and Dyson service workflows remain separate. No new automatic protection clears.
* **Workshop → Advanced diagnostics** compares timed cell captures, estimates load-step resistance and voltage drift, checks up to 12 binary backups and saves technician records. Linux SocketCAN captures up to 200 classic data frames over five seconds. Bluetooth and Windows J2534 inventory do not provide native BLE GATT or vehicle diagnostics.
* **EV BMS Analyzer** exposes 22 tools. Choose the correct isolated interface, exact protocol and group count on page 01, then use page 03 for read-only JBD 03/04, Daly A5 host 40 or JK PB Modbus monitoring. Save a baseline and follow-up, then review flags and group differences on page 11. These readers have synthetic frame coverage only.
* Vehicle scans and capacity tests use imported records. OEM configuration, calibration and high-voltage pages document external service work. ANT, Seplos and PACE require converted CSV. The assistant uses local rules. The app never authorizes return to service.

### Validation

Automated tests cover simulated packs, protocol framing, invalid data, comparisons and desktop startup. Physical laptop telemetry, boards, wiring and recovery behavior require independent verification. Preserve original evidence. A cleared flag cannot establish pack safety.

[Tool pack references](docs/TOOL_PACKS.md) · [Workshop CSV format](docs/EV-Workshop/INTERFACES.md) · [Controller evidence](docs/CONTROLLER_EVIDENCE.md)

### Desktop overview

**Diagnose → Overview** shows live values, identity, capacity, cell voltage bars, state of charge (SOC) and estimated state of health (SOH). SOH is full-charge capacity divided by design capacity. An empty gauge with a dash indicates missing data.

**Find battery** retries a read-only check on the connected adapter at the standard SBS address 0x0B. Verify the exact pack connector, voltage and reference before attaching the interface. Never move live clips between unknown contacts. A response cannot establish a safe pinout. It keeps trying until the pack answers. After two consistent responses the app beeps once, reads every register, stops and keeps the reading on screen. For live polling tick **Continuous** in Registers. Press Stop reading to cancel the search before changing the wiring or servicing a pack. Beep uses the system sound and can be muted. Makita, Dyson and offline profiles use their own readers in BMS profiles, with the same rule: keep trying until a reading, beep once, stop, show the data.

**Layout.** A menu on the left replaces the two rows of tabs, grouped by job: **Home** (three shortcuts: Diagnose a pack, Service after cell swap, Charge / capacity test), **Connect** (Adapter & wiring = USB drivers, wiring and bus self-test; Connectors & pinouts = laptop connectors and the pinout database; Adapter firmware), **Diagnose** (Diagnosis, Overview, Cells, Registers, BMS profiles), **Service (writes)** (Cell replacement; Lock & keys = Service and Keys; Reset), **Charge & test** (Charge / discharge with the passive monitor & log; Calibrate), **Files** (data flash files, EEPROM & recover, bench measurements, scripts) and **Reference** (supported chips, notes & about). Pages that belong together share one menu entry and show small tabs inside. **Diagnosis** (also Home → Start diagnosis) reads the standard SBS registers once, read-only, and shows a plain verdict (pack OK, warnings, cell problem, permanent failure or protection suspected, gauge not answering), the findings and the next step. Diagnosis and service reports are saved automatically to a job folder per pack (Documents/Shubietah BMS jobs/<maker>-<device>-<serial>), and Home lists the recent jobs; untick "Save reports to the pack's job folder" to turn this off. Ctrl+Tab and Ctrl+Shift+Tab step through the pages. Small status chips next to the controller show the cell count and spread, the lock state and the PF state once read; click one to open its page. Registers holds raw values and CSV export. Makita, Dyson and offline controllers use BMS profiles.

**USB setup** shows platform instructions and USB inventory. Windows opens Device Manager or Windows Update on request. Linux users may export a CP2112 desktop access rule. Vendor drivers are installed separately.

**Wiring** includes nine offline signal maps. **Laptop connectors** shows common SMBus signals and numbered community records. Confirm pin 1 and the exact pack independently. Mirror view changes the drawing only.

### New profiles and adapter firmware

See the [controller matrix and bench guide](docs/PROFILES.md) for the exact scope of each profile, Makita LXT, 4S–23S CSV analysis, and hardware updates. Dyson packs are covered in [docs/DYSON.md](docs/DYSON.md). The Controller menu above the tabs synchronizes all 36 choices across Battery Info, Device Control and Reset. Open BMS profiles for details. All new hardware paths are experimental.

### BQ40Z50-R4 fault reports

Connect the pack first. Open Service (writes) → Reset → Read R4 faults, repeat to compare with the preceding successful snapshot, then Save fault report.
Clear comparison or disconnect when changing packs.
For real hardware independently verify the exact revision, stop scripts and polling, and compare the three full values against the manufacturer's tool.
The revision is operator-selected. Other revisions have no verified decoder here.
See [TI SLUUCH2](https://www.ti.com/lit/ug/sluuch2/sluuch2.pdf), SafetyStatus, PFStatus and OperationStatus.
Bit 19 in R4 PFStatus reports a fuse fault. Physical continuity requires separate verification.

CP2112 uses fixed count-prefixed reads. EV2400 uses the Windows TI control and DIY uses bridge v3 or later (v4 for bq30z554-R1, bq28z610 and bq78z100).
USB-ISS cannot supply the required block. Live adapter paths are experimental. Do not rely on simulated checks for pack safety.
**Live pinout finder** (Diagnose → Overview → Pinout finder) helps find SDA/SCL/GND on an unknown connector: you type the multimeter pad voltages, only 2–5.5 V pads are offered for the bus leads, and it keeps reading (read-only) until the pack answers, then names the chip and saves the pinout. See [docs/PINOUT-FINDER.md](docs/PINOUT-FINDER.md).

**Cell replacement service** (unseal → full access → PF Data Reset → Device Reset → reseal → test) runs on real packs for the TI chips in the table below, and **Clear errors** runs on Makita LXT. Every step is read back; the run stops at the first step that does not confirm. See [docs/CELL-SERVICE.md](docs/CELL-SERVICE.md). In the app it is one step-by-step page, **Service (writes) → Cell replacement**, for every supported TI gauge and Makita LXT: 1 Identify (the exact gauge and where its procedure comes from), 2 Pre-checks (read-only: cells within 50 mV, none under 3.0 V, 0–45 °C, pack at rest; anything the adapter cannot read must be measured and confirmed), 3 Keys (shows whether each key is the TI published default, your saved key or typed), 4 Confirm (lists every write, needs the Authorised tick and the pack serial number typed in), 5 Run, 6 Verify & report (BEFORE checks + full log, Save report, Seal now if a run stopped while unsealed). The "Authorised for this pack" tick clears on Disconnect, on a controller change and when a pack with a different serial answers. Simulate buttons appear only with the simulated pack.
Run `python -I tests/test_diagnostics.py` alongside the existing suite.


**Authorised battery-pack servicing for Windows and Linux.** Read a pack's gauge, check cell balance, unseal / seal /
full-access / reset / clear permanent-failure flags (documented sequences only), recover a damaged gauge firmware dump
by multi-read voting, and run **controlled** charge / discharge tests with a bench power supply and electronic load —
with logging and hard limits. It can also flash its own SMBus-bridge firmware onto an Arduino Uno / ESP32-C3 adapter.

> **Policy — read this first.**
> * **No scraped or harvested keys.** The tool ships with **no key database**. The only built-in default keys are the
>   chip maker's *published* factory defaults for the **TI bq40z50 family**, taken from TI's own documents. For any other
>   pack, **you** enter the pack's own key.
> * **Nothing from cracked tools.** No command value comes from a cracked/pirated utility or from another tool's key
>   database. Every sequence is cited to the maker's public documentation, and none is guessed.
> * **Authorised servicing only** — packs you own or are authorised to service, typically after replacing the cells.
>   Clearing a flag is **not** proof the pack is safe; a blown chemical fuse cannot be restored in software. Always
>   hardware-test a serviced pack before use.
> * **Writes go only to ManufacturerAccess** (SMBus command `0x00`). The adapter firmware enforces this too.
> * **Charge/discharge never forces current and never overrides the pack's protection.** It drives *your bench
>   equipment* within ceilings you set and switches the output off on any limit breach.
> * **Your keys stay yours.** The optional key store is local, starts empty, can be encrypted with a master password,
>   and is never uploaded or shipped.

## What it does

The pages below are named by their old tab paths; they now sit in the left menu as listed under Layout above (layout idea only; no vendor logic is copied).

| Tab | Function |
|---|---|
| **Battery Info** | *Summary*: read-only snapshot (voltage, current, temperature, SOC, capacities, cycles, flags). *Registers*: **every standard SBS register** (ManufacturerAccess … ManufacturerData, strings, ManufactureDate, Cell1–4 voltage), decoded **BatteryMode / BatteryStatus** flag grids (red = set, green = clear), **Read all once** or **continuous**, CSV / text export, a capacity **health estimate** (Very good / Good / Fair / Poor, labelled an estimate), a **cell-imbalance warning** (default 50 mV), the chip name from your local database next to the live SMBus DeviceName, optional TI DeviceType/FirmwareVersion (asks first), and raw PackStatus/PackConfig hex. |
| **Bench tests → Charge / Discharge** | Controlled charge (programmable PSU) or discharge (electronic load) over **SCPI**, with current/voltage ceilings, stop limits and logging. A **live strip chart** shows battery voltage, current and Cell 1–4 together with min / now / max per curve, Pause, Clear graph and Reset min/max, and extra **stop conditions** (target SoC, max temperature, max time, min/max cell voltage, max current) that can only switch the output OFF. Includes **Wake a sleeping pack**: a low, current-limited supply that can step up from ~1.5 V below the target and refuses a set voltage more than 0.5 V above the pack on PACK+/PACK− until the gauge answers. Never forces current. |
| **Bench tests → Calibrate** | A learning-cycle assistant: step-by-step recipe plus **before / after snapshots** of FullChargeCapacity, MaxError, cycles and so on, and an **Autocycle** (experimental: charge, rest, discharge, rest, charge, N times, with your PSU and load, measured discharge capacity, FCC before/after). It writes no calibration data; any limit breach switches both instruments off. |
| **Battery Info → Cells** | Per-cell voltages, min / max / **delta**, verdict, cell-sum vs pack-voltage check, an **internal-resistance estimate** (two load points, pack and per cell), and a note on the pack's own passive bleed balancing (reported, never forced). |
| **Device Control** | *Service*: Unseal · Full access · Seal · lock status, manual key entry, confirmation prompt, **read-back** of the security mode. *Keys*: your editable `keys.ini` and optional encrypted store. |
| **Bench tests** | *Bus self-test*, *Custom script* (your own Python read/log sequences against a tiny `pack` API: reads, log, sleep, and the guarded actions that ask you to confirm; no raw writes, files or network; a guard rail for your own scripts, not a sandbox against hostile code) and *Battery Info → Monitor / Log* (passive monitor with stop limits and a CSV log). |
| **Device Control → Reset** | R4 fault snapshots and comparisons, device reset, simulated PF reset and simulated full service. |
| **Tools** | *Recover* (3–9 reads, byte-wise majority vote, "Flash-ready" only with 3+ agreeing reads), *Data flash files* (analyse / compare saved files), *Hardware firmware* (flash/verify/update the Uno or ESP32-C3 bridge), *Pinout* (laptop-connector lookup + your own database), *Chips* (what runs here vs hand-off). |
| **Help** | The authorised-servicing notice you must accept, a **laptop battery connector** guide (multimeter first), and **unseal troubleshooting**. |

**Pinout database.** The shipped rows are transcribed (facts only) from [PackProbe](https://powercartel.com/projects/packprobe/battery-connection/)
[pinouts.ru](https://pinouts.ru/Power/thinkpad_battery.shtml) and a [laptopu.ro community thread](https://www.laptopu.ro/community/other-laptop-battery-brand/more-battery-pinouts-including-corrections-please-update/), are marked **unverified**, and must be checked with a multimeter on the
disconnected connector. Add your own in the app (stored in `pinouts.user.txt` next to the app, never uploaded); a pull request with a named
source or measurement is welcome.

**Data flash.** Tools → Bench supports limited design-field reads on BQ4050 and BQ78350-R1. Editing creates an offline draft. Full programming stays with the manufacturer tool.

Priority path: **laptop packs (TI bq30 / bq40 family) over a CP2112**.

## Supported chips — documented vs hand-off

Check the [bench guide](docs/PROFILES.md) for model-specific limits and adapter requirements.

| Family | Key kind | Status here |
|---|---|---|
| TI bq40z50 / bq40z50-R1..R5 | factory default printed in TI SLUUBC1 / SLUUCH2 | **Cell replacement service** (unseal, PF clear, reset, reseal, test) |
| TI bq4050 | factory default printed in TI SLUUAQ3A | **Cell replacement service** |
| TI bq40z80 | factory default printed in TI SLUUBT5C | **Cell replacement service** |
| TI bq78350-R1 | sequence in TI SLUUBD3E; default keys from TI staff (TI E2E 1086215) | **Cell replacement service** |
| TI bq40z60 | factory default printed in TI SLUUA04D | **Cell replacement service** |
| TI bq30z554-R1 | SHA-1/HMAC handshake (TI SLUUA79); you enter the pack's 128-bit keys | **Cell replacement service** (DIY bridge v4 or CP2112) |
| TI bq28z610, bq78z100 (I2C 0x55) | two-word keys via 0x3E (TI SLUUA65E, SLUUB63A); you enter the pack's keys | **Cell replacement service** (DIY bridge v4 or CP2112) |
| Other TI bq40z50-family gauge (technician key) | you enter the pack's own key | **Cell replacement service** |
| BQ20Z45, BQ20Z65-R1, BQ20Z75, BQ20Z90-V110 | OEM | Diagnostic reads where accessible |
| BQ28Z620-R1, BQ3060 | TRM unclear (security bits) / no PF Data Reset | Reference only |
| BQ8030/8055/9000, RAJ240, PIC and other OEM firmware | OEM | Standard SBS only where confirmed: no documented reset |
| Makita LXT | ArduinoOBI | Diagnostics + **Clear errors** after a cell swap (open-battery-information, MIT). F0513 type: read only |
| Dyson V11 / V15 | 3.3 V USB-serial, RX only | Listen-only data-line read: charge, runtime, charger, trigger. See [docs/DYSON.md](docs/DYSON.md) |
| Dyson V6 / V7 / V8 | PICkit 3/4 read of the PIC EEPROM | Decodes the read, hex editor, **Clear fault log** (FU-Dyson-BMS) / restore backup as a PICkit file with backup first and read-back check, LED codes, wiring, firmware list |
| Custom 4S–23S | CSV | Offline cell analysis |

TI sequences (bq40z50 family, written to ManufacturerAccess `0x00`, low byte first, back-to-back within 4 s):
unseal `0x0414` then `0x3672` (default keys), full access `0xFFFF` `0xFFFF`, **seal `0x0030`**, PF data reset
`0x0029`, device reset `0x0041`; status reads SafetyStatus `0x0051`, PFStatus `0x0053`, OperationStatus `0x0054`.
The OperationStatus security bits (9:8) read 1,1 Sealed / 1,0 Unsealed / 0,1 Full Access on bq40z50, bq4050, bq40z80
and bq78350-R1; bq30z554-R1 swaps Unsealed and Full Access (TI SLUUA79 10.40). The tool decodes each chip its own way.

## Install

### Windows

**Portable application** — Get `battery-BMS-Analyzer.exe` from [Releases](../../releases) when available. Run the executable directly. Python and pip are unnecessary for the packaged app.

**Source checkout** — Extract the entire ZIP. Open PowerShell in the folder containing `src` and `Start-Windows.cmd`. Install Python with Tcl/Tk and the Python launcher. Use these commands for the simulator, CP2112 and serial adapters.

```powershell
py -m pip install pyserial hidapi
py .\src\bms_app.py
```

After setup you can also double-click **Start-Windows.cmd**. The launcher changes to its own folder automatically.

**Windows 7** — Use the separate `battery-BMS-Analyzer-v<version>-win7-x86.exe` package (32-bit, also runs on 64-bit Windows 7 SP1). The normal package needs Windows 8.1 or later. See [docs/WINDOWS7.md](docs/WINDOWS7.md).

**Optional TI EV2300 / EV2400** — Install the TI BQ80xRW control and use matching 32-bit Python with pywin32. A 64-bit Python process cannot load that 32-bit control. If you installed Python 3.12 x86 alongside your normal Python, run the following from the same folder.

```powershell
py -3.12-32 -m pip install pywin32
py -3.12-32 .\src\bms_app.py
```

If PowerShell shows `>>`, press Ctrl+C to cancel the incomplete command, then paste one line at a time. Use `Test-Path .\src\bms_app.py` to check the folder. It should print `True`.

### Linux
```
sudo apt install python3 python3-tk avrdude          # avrdude only if you flash an Uno/Nano
python3 -m pip install pyserial hidapi
python3 src/bms_app.py
```
Serial adapters need your user in the `dialout` group (`sudo usermod -aG dialout $USER`, then log out/in); CP2112
needs a udev rule — see [docs/HARDWARE.md](docs/HARDWARE.md). The TI EV2300/EV2400 adapter is **Windows-only**; on
Linux the app reports it as unavailable.

## Quick start (no hardware)

```
python3 src/bms_app.py
```
Pick the adapter in the top bar, click **Connect** and accept the notice on **About**.

1. Wire your adapter (see below) and connect the pack's SDA / SCL / GND.
2. **Read / Health** → read the pack. Read it twice and compare.
3. **Balance** → check the cell delta.
4. **Service** → for a bq40z50-family pack the factory-default keys are used; otherwise type the pack's key
   (`0414 3672` style, two 16-bit hex words). Run *Unseal*, then whichever action you need. The app reads the
   security mode back and tells you whether it took.

## Hardware: adapters, wiring and firmware

Full instructions and wiring diagrams: **[docs/HARDWARE.md](docs/HARDWARE.md)**.

| Adapter | OS | Flash? | Logic | Diagram |
|---|---|---|---|---|
| CP2112 | Win + Linux | no | 3.3 V | ![](docs/img/wiring_cp2112.svg) |
| ESP32-C3 bridge | Win + Linux | yes (ours) | 3.3 V | ![](docs/img/wiring_esp32c3.svg) |
| Arduino Uno / Nano bridge | Win + Linux | yes (ours) | **5 V → level shifter** | ![](docs/img/wiring_uno.svg) |
| TI EV2400 / EV2300 | Windows | no | 3.3 V | ![](docs/img/wiring_ev2400.svg) |

**For SMBus only, connect only SDA, SCL and GND to the pack** — never the adapter's power pins. A pack with flat/replaced cells or a sleeping gauge may need its own **wake supply** (OEM charger or a current-limited bench PSU on PACK+/PACK−, common ground) — see *Power / wake* in [docs/HARDWARE.md](docs/HARDWARE.md); the diagrams show it. **An Arduino Uno needs our bridge
firmware flashed first**; use the app's **Hardware firmware** tab (detect → confirm board/port → flash → the app reads
the version back with the `V` command and only reports *VERIFIED* if it matches), and it tells you when a newer
bundled version exists. Use vendor tools for CP2112 and EV2300/EV2400.

The independent SMBus bridge and the Makita OBI images use separate protocols. Use the [adapter instructions](docs/PROFILES.md) before switching firmware.

## Your keys: `keys.ini` and the optional encrypted store

Both start **empty**, are **local to your computer**, and are **never uploaded, never bundled with the app and never
committed** (`keys.ini` is in `.gitignore`). They hold only keys **you** already have or enter yourself — there is no
shipped or harvested list.

**`keys.ini` — a text file you can edit by hand.** It lives **next to the app** (the exe's folder; the project folder
when run from source; `BMS_KEYS_FILE` overrides the location; if that folder is not writable it falls back to
`%APPDATA%\battery-BMS-Analyzer` / `~/.config/battery-BMS-Analyzer`). The app loads it at start-up, fills the Service
tab's key boxes when the chip / pack id matches a row, and writes to it when you press **Save** (or when auto-save
fires). Open it from the **Keys** tab (*Open keys file*), edit it in any editor, then press **Reload**.

One row per line — `<chip>[:<pack id or serial>] = <unseal key> [, <full-access key>]`:

```
# comments start with # or ;
bq40z50:PACK-SN12345 = 0414 3672 , FFFF FFFF      # chip : pack serial = unseal key , full-access key
tibqcustom:LAPTOP-A  = 1234 5678                  # no full-access key
tibqcustom           = 9ABC DEF0                  # no pack id = the default for that chip
```
* `chip` is a profile id from the *Chips* tab (`bq40z50`, `tibqcustom`). The exact `chip:pack` row wins; otherwise the
  chip-only row is used.
* A key is **two 16-bit hex words** (`1234 5678` or `12345678`). A comma separates the unseal key from the full-access key.
* A bad line is reported with its line number and skipped; it never stops the app. Your comments survive saves.
* The file is **plain text** — keep it out of shared folders. A template with no keys is in `keys.ini.example`.

**Encrypted store (optional).** Set a **master password** on the *Keys* tab to keep keys in an encrypted file instead
(PBKDF2-HMAC-SHA256, 200 000 iterations, encrypt-then-MAC, standard library only; `%APPDATA%\ShubietahBMS\keys.json` or
`~/.config/shubietah-bms/keys.json`). Choose where **Save** writes with *Save keys to*.

**Auto-save (opt-in, off by default).** On the Service tab tick *Auto-save a key after it successfully unseals a pack*; a
confirmed unseal key is saved with its pack id to whichever place *Save keys to* selects. Only keys of packs you are
authorised to service belong in either place.

## Charge / discharge testing (SCPI)

`src/bms_scpi.py` speaks standard SCPI (`VOLT`, `CURR`, `OUTP`, `MEAS:VOLT?`, `MEAS:CURR?`, `FUNC`, `INP`) over a raw TCP
socket (LXI, default port 5025) or serial. Set the current/voltage **ceilings** and **stop limits**; the test
logs instrument and pack readings and turns the output/input **off** the moment any limit is hit. It controls
*bench instruments only*. Instruments differ — verify the command strings for yours (a built-in simulated
instrument lets you rehearse).

**Low-cost option (experimental, untested on hardware): ESP32 power board.** Choose *Transport = esp32* to drive a
second ESP32-C3 that switches a current-limited CC/CV charger through a relay and a discharge load (power resistor
or optional constant-current stage), with an INA226 for voltage and current and NTCs on the pack and load. It trips
on its own (over-current also in hardware, voltage, temperature, lost link) and never raises a charge current. Parts
list, wiring and safe first tests: [docs/ESP32-POWER.md](docs/ESP32-POWER.md).

## Build installers

```
Windows:  py -m pip install pyinstaller pyserial hidapi pywin32 --only-binary=cryptography esptool==4.8.1
          build\build_windows.bat          -> dist\battery-BMS-Analyzer.exe
          iscc build\installer.iss         -> battery-BMS-Analyzer-Setup.exe  (Inno Setup)
Linux:    python3 -m pip install pyinstaller pyserial hidapi
          build/build_linux.sh             -> dist/battery-BMS-Analyzer
Firmware: firmware/build_firmware.sh       -> firmware/dist/bridge_uno.hex (+ ESP32-C3 image with arduino-cli)
Windows 7: build\build_windows7.bat        -> dist\win7\battery-BMS-Analyzer-v<version>-win7-x86.exe  (Python 3.8.10 32-bit)
```
`.github/workflows/build.yml` runs the tests on every push and builds the Windows and Linux binaries when a `v*` tag
is pushed. Every release also builds and attaches the Windows 7 package (`build.yml` job `windows7`); `.github/workflows/windows7.yml` still builds it by hand (Actions → Windows 7 build).

## Project layout

```
src/        bms_app.py (Tkinter GUI) · bms_core.py (chip table, sequences, balance, vote) · bms_service.py
            bms_sbs.py (all SBS registers, flags, estimates) · bms_tools.py (calibrate, cells, self-test, file analysis) · bms_pinout.py · pinout_finder.py (+ _ui, live read-only pinout finder)
            bms_adapters.py + hw_adapters.py (SMBus adapters) · bms_scpi.py (PSU/load) · bms_keystore.py
            hw_firmware.py (detect/flash/verify/update the bridge firmware)
data/       pinouts.txt (community-sourced, unverified) · chips.txt
firmware/   common/ (protocol core) · uno/ (bare-metal AVR C + Makefile) · esp32c3/ (sketch) · tests/ · dist/ + manifest.json
docs/       HARDWARE.md · img/wiring_*.svg · make_diagrams.py
build/      build_windows.bat · build_linux.sh · installer.iss · *.desktop
tests/      test_bms.py · test_diagnostics.py · test_profiles.py · test_bench.py · test_service.py · test_dyson.py · test_pack_links.py
```

## Implemented vs needs hardware

* **Implemented and tested here (logic layer, simulated pack / instruments / serial):** health read, balance maths,
  documented service sequences with security-mode read-back, monitor + limits + CSV, SCPI ceilings and
  stop-on-limit, Recover vote + report, key store (encryption, opt-in auto-save), firmware manifest/integrity,
  flash command construction, flash-then-verify logic, and the bridge protocol (host test). The Uno bridge firmware
  **compiles** for the ATmega328P with `avr-gcc` (2.9 kB). The GUI starts and every tab builds under a virtual display.
* **Needs real hardware to bench-verify (not verified in this environment):** CP2112 / USB-ISS / DIY / EV2400 drivers
  on a real pack; running the Uno image on a real Uno; the OperationStatus security-bit layout on your gauge; per-cell
  reads (cells at `0x3C–0x3F` are manufacturer-specific; DIY v3+ and experimental EV2400 support general block reads. CP2112 supports fixed status blocks only); exact SCPI strings for your PSU/load.
* Release CI builds the native USB ESP32-C3 SMBus image using Arduino-ESP32 3.2.1. Both portable apps include it. Local source builds must compile it separately. Releases are unsigned.

## Tests

```
FWSTUDIO_BMS_FAKE=1 python3 -I tests/test_bms.py     # 300+ checks; also compiles + runs the firmware host test if gcc exists
python3 tests/test_bench.py                          # bench view and dashboard (needs Tkinter)
python3 tests/test_diagnostics.py                    # fault reports (needs Tkinter)
python3 tests/test_profiles.py                       # controller profiles
python3 -I tests/test_dyson.py                       # Dyson data line, PIC EEPROM decode and the read-until rule
xvfb-run -a python3 -I tests/test_pack_links.py       # vacuum, scooter, tool and smart BMS decoders, links and page
python3 tests/portable_check.py                      # only after a portable build exists in dist/
firmware/build_firmware.sh                           # rebuilds the Uno image and manifest
```

On a headless Linux machine run the Tkinter tests under `xvfb-run -a`.

## Licence

MIT — see [LICENSE](LICENSE). Third-party notes: TI documents are cited for the documented sequences; the DIY bridge is
our own code. The included ArduinoOBI firmware has a [separate notice](firmware/dist/OBI-LICENSE.txt).
