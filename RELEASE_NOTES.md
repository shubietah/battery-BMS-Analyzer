# Shubietah Battery BMS Analyzer 1.9.0

CP2112 Recovery Center, a shared global firmware library with consent-based contributions, automatic firmware
identity checks that fail closed, and fuller laptop ACPI extraction. Everything in 1.8.2 is kept. The simulated pack
is no longer offered anywhere in the interface.

## New in 1.9.0

* **CP2112 Recovery Center** (Connection › Adapter recovery): pick the adapter yourself, validate it as a CP2112,
  read its configuration, lock byte, USB configuration and strings, save a backup, cancel a stuck transfer or reset
  it with confirmation, run the historical 100 kHz voltage test, save it as a verified adapter, export diagnostics.
  One-time-programmable settings are read only and never written there.
* **Advanced OTP hardware lock** (separate, for new CP2112 adapters): permanently locks chosen USB identity
  fields after a backup and typed confirmation. Physical writes are switched off in this build until bench
  validation on a sacrificial adapter.
* **Global firmware library** (live service, signed catalogue): search reviewed entries (Firmware library › Global library), see whether the
  catalogue signature verified, use earlier results offline, download with a SHA-256 check.
* **Sharing** (Settings › Preferences › Global firmware library, or Firmware library › Sharing & uploads): after one
  opt-in, eligible open-licence firmware is uploaded automatically; each file shows its local and cloud state.
  Maker firmware, data flash, EEPROM, original backups and ACPI tables are never uploaded. You can withdraw.
* **Firmware identity**: after a real read, Detailed readings shows the observed identity and whether a global
  lookup is possible. An incomplete identity is never matched.
* **Laptop extraction**: ACPI completeness and checksums, a manifest that marks ACPI and EC data as host data,
  controller hints.
* **Simulated pack removed** from the adapter list, Preferences and help.

What was checked: all 33 Python test files and the 13 library service tests pass; the three packages pass their
own self-test (Linux in a container, both Windows builds under Wine) and a check that every DLL they need is
included; the Windows 10/11 exe started on a real Windows 10/11 PC (the build just before the signing key was
added). The global library service is live with uploads
switched off, and the catalogue it serves verifies against the key built into the app.

Not verified yet: real CP2112 adapters and packs (Recovery Center, voltage test, readings), the OTP lock (it cannot
write in this build), Windows 7 and Linux on real PCs, and uploads (off until a security review). The global
catalogue is empty until entries are reviewed. See docs/v1.9-status.md.

# Shubietah Battery BMS Analyzer 1.8.2

Makita LXT wiring diagram (our own drawing), board pictures in the Battery workshop, and the simulated pack hidden from the adapter list. Everything in 1.8.1 is kept.

## New in 1.8.2

* **Makita LXT wiring:** Connection › Adapter & wiring › Wiring now draws the ArduinoOBI circuit for an Uno/Nano (D8 enable, D6 1-Wire, 5 V pull-ups) and an ESP32-C3 (GPIO0 enable, GPIO1 1-Wire, 3.3 V pull-ups), with 4.7 kΩ pull-ups, 120 Ω series resistors and the optional 1 kΩ wake-up load, plus notes on blown fuses and broken balance tabs.
* **Board pictures in the Battery workshop:** Dyson V11 click-in, V11 screw-in and V15 Detect show the bundled SWD header picture (click to enlarge). Packs without a bundled picture say so.
* **Simulated pack hidden:** it no longer appears in the adapter list. To practise without hardware, turn it on in Settings › Preferences › Training.
* **Detailed readings:** the SOC, SOH and cell charts now follow the dark theme.

Not verified: real Windows 10/11 and Windows 7 PCs, physical adapters and packs. Builds were checked with the app's self-test (Windows under Wine).

## 1.8.1

New dark workshop design with the approved sections (Overview, Connection, Diagnostics, Battery service, Firmware, Bench testing, Database, Settings), a colourful Overview dashboard, independent battery lock / security / permanent-failure status, read-only controller identification, a dynamic 1S-32S cell monitor, a 7-step cell replacement and firmware library updates that do not need a new app release. Every 1.8.0 page, adapter, controller profile and firmware file is kept (see docs/PARITY-1.8.1.md). No 1.8.1 function has been tried on a real pack, a real adapter or a Windows 7 PC yet.

## Choose one download

* **Windows x86 (also runs on x64 Windows)** — Run `battery-BMS-Analyzer.exe` directly. The portable build includes the Python runtime, desktop UI, serial and HID modules, device data, adapter firmware and flashing utilities. No source tree or Python installation is needed. Windows may still require hardware drivers. TI EV2300/EV2400 requires the separate legacy TI control. See Connection → Adapter & wiring or Settings → Help & about.
* **Windows 7 (32-bit, also 64-bit Windows 7 SP1)** — Run `battery-BMS-Analyzer-v1.8.2-win7-x86.exe`. Same features, built with Python 3.8 for Windows 7. Needs the Universal C Runtime update (KB2999226). The normal Windows file needs Windows 8.1 or later. See docs/WINDOWS7.md.
* **Linux x86-64** — Extract `battery-BMS-Analyzer-linux-x86_64.tar.gz` and run `./battery-BMS-Analyzer` in a graphical desktop. USB permissions and system libraries apply. Adapter updates on Linux need avrdude or esptool.
* **SHA256SUMS.txt** — Compare with the SHA-256 of the downloaded file.
* **bridge_uno.hex** — Optional standalone SMBus adapter firmware. It is already inside both applications.

* **bridge_esp32c3.bin** — Optional standalone merged SMBus image for ESP32-C3 with native USB and 4 MB flash. Already included in both portable packages.

## New in 1.8.1

* **Design:** dark workshop theme from the approved mockups (light theme in Settings › Preferences), one sidebar entry per section with tabs inside, icon-only sidebar in narrow windows, Help always in the header (F1).
* **Overview:** Find battery and Read all, adapter and bus speed when the adapter reports it, large pack voltage, cycle count, charge and health cards, current, temperature, capacity, battery identity, security & status and controller identification.
* **Independent status:** battery lock, gauge security mode, permanent failure, charge/discharge path and communication are shown separately with the register that set them. Sealed never means locked; permanent failure is "clear" only after a register that reports it read zero; anything not read stays Unknown.
* **Controller identification:** read-only evidence (SBS strings and words, an explicitly confirmed TI ID read), confidence, candidate models and raw-ID export. The pack maker is never taken as the chip maker. A profile is chosen automatically only for a documented ID mapping; none is shipped yet (`data/chip_ids.json`), so selection stays manual.
* **Cell monitor:** 1S to 32S, two or three columns, outlier and imbalance colours per chemistry, missing cells shown as unknown. The series count comes from the controller or the manual setting in Connection, never from pack voltage.
* **Connection:** Connection setup page (adapter, battery, Find battery / Connect, detection results), every adapter grouped by bus with its real support level, standard and non-standard CP2112, saved setups.
* **Battery service:** controller, adapter, lock, security, PF and cycle strip with the documented service for the selected controller; five tabs: Cell replacement, Lock & security, Reset & recovery, Calibration, Advanced. Cell replacement adds step 2 "Read & save original data" (SBS registers, status words and an optional data-flash backup).
* **Firmware:** Firmware Studio page and **Library updates**: check, preview, install, roll back, download pinned files, export and import (docs/LIBRARY-UPDATES.md).
* Not implemented and shown as such: J2534 adapters, SEGGER J-Link, Atmel-ICE.

## New in 1.8.0

* **iRobot Roomba 500 / 600 and Create 2:** reads the robot's own battery readings (voltage, current, temperature, charge, capacity, charging state) through the documented Open Interface port. Sends only Start (Passive mode), a sensor stream request and Pause stream. Decoder tested with frames built from iRobot's specification; not yet tried on a real robot.
* **Segway-Ninebot Max G30:** cells, temperatures, health, charge and capacity with the Ninebot BMS register map, confirmed by an open-source G30 tool. Pin order of the wired BMS lead not verified.
* **More vacuum packs listed honestly:** Roborock robot pack BRR-2P4S-5200S and Shark RVBAT850 (two-wire packs with analog boards, nothing to read), Dreame V/T, Tineco Pure One / Floor One / iFloor, Roborock H6/H7, Shark sticks (no public protocol: research only), Ecovacs, Eufy, Bissell, Samsung, LG (planned). Xiaomi M365 family and Chinese scooter packs (Kugoo, Dualtron, Inokim, Vsett, Zero) point to the matching decoder. Safe cell-replacement steps for each.
* **Open logic capture…** on Vacuum & other packs: AI-Logic-Analyzer / sigrok `.sr` and LogicAnalyzer `.lac` files, decoded as UART (normal or inverted, speed guess) or I2C / SMBus.
* **Battery service → Service tools:** record a cell replacement, data-flash backup (read twice and checked), pre-checks, clear service errors (temporary faults only, 0x0041 Device Reset), balancing status. PF clear after cell replacement now needs a backup, a recorded replacement, measured cell resistance and a clear SafetyStatus. Data-flash restore, calibration writes and cell-replacement setup are planned until the TI addresses are confirmed.
* **Bench testing → Pack bench tools:** analog protection board check from meter readings (ABLIC S-8254A limits), cell resistance, capacity test from a load log, pack history and PDF repair report.
* Reset stays disabled for every vacuum and scooter pack: none has a documented reset. No protection is bypassed and no private firmware is included.

See [docs/SERVICE-TOOLS.md](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.8.0/docs/SERVICE-TOOLS.md) and [docs/PACK-LINKS.md](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.8.0/docs/PACK-LINKS.md).

## New in 1.7.1

* **Linux download fixed.** The Linux file in 1.7.0 and earlier recent releases needed glibc 2.42 and did not start on Ubuntu 24.04. It is now built on Ubuntu 22.04 and needs glibc 2.35 or later.
* No other changes to the application.

## New in 1.7.0

* **Diagnostics → Vacuum & other packs** reads, listens to or replays packs that do not use the laptop SMBus. It has 13 decoders: Xiaomi G11, Xiaomi M365, Ninebot ES, Metabo CAS, Makita XGT, Bosch PowerPack (CAN), JK UART-TTL, ANT (old and new), Seplos V2, PACE 2.5, JBD and Daly.
* **Reading only.** The page has no reset, unlock or write function, and recovery is disabled for every model on it.
* **Not yet tested on real packs.** Most decoders were checked with public recordings. Ninebot ES, Metabo CAS and Daly were checked with made-up examples only. Every result shows its test status.
* Dreame, Roborock and other Xiaomi vacuum models are listed as research only, because no public protocol was found.
* Existing Makita, Dyson and laptop battery pages are unchanged. No private firmware is included.

[Coverage, sources and recording format](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.7.0/docs/PACK-LINKS.md)

## New in 1.6.1

- Dedicated Dyson V12 Detect Slim firmware profile with a separate SHA-256-pinned v1.0.1 toggle-trigger HEX. Exact ATSAMD20E15 + BQ7693003 (0x08) + 7S matching required. Firmware reference only; no validated V12 live telemetry or automatic flashing.
- Private local import supports 32-bit ARM ELF. V12 and V11/V15 images are separated and checked against publisher digests. Private stock firmware is never distributed.
- Expanded Dyson research links, PCB compatibility and local archive-import help. Unvalidated V6/V7/V8 forks and the incomplete MIT proof of concept remain research references.
- Builds on the previously merged firmware download catalog, visual PCB help, consolidated navigation and e-bike diagnostic matrix. Physical programmer, adapter and battery validation remains pending.

## New in 1.6.0

* Eight expandable menu sections, with Overview as the default. All 22 original pages and service-authorization guards are retained.
* Read All, Find battery, health/capacity/cycle and cell information; explicit unknown status for unverified lock and PF. Non-SBS profiles retain their own workflow. Physical adapter reads yield between commands or use the existing CP2112 worker.
* Offline searchable Workshop Help (F1) covers all 75 controller profiles, 19 adapter/programmer topics, wiring references, firmware, diagnostics, service limits and reports. Help navigates only and starts no hardware operations.
* Dyson V10 / V11 / V15 upstream file references, publisher digest validation when available and private local import. V10 without an independently verified digest is reference-only. Existing V6/V7/V8 PICkit file workflow remains.
* SWD programmer setup: official pinned Raspberry Pi Pico/Pico 2 Debug Probe UF2 downloads with length and SHA-256 checks, CMSIS-DAP factory-firmware guidance and verification. No automatic programmer or battery flashing, erase or protection bypass.

## New in 1.5.6 (hardware validation pending)

* Microchip MCP2221(A) standard 04D8:00DD HID bridge: SBS read-only words and experimental two-pass identity strings; no manufacturer service, reset, flash or EEPROM operations. USB discovery, wiring reference and bounded transfer recovery.
* Detect USB inventories compatible HID adapters without opening them or sending battery commands. Multiple candidates require manual selection.
* EV2300/EV2400 legacy Windows BQ80xRW calls stay in a dedicated COM apartment; timeouts quarantine the session rather than retrying operations. The official 32-bit TI runtime remains required. Linux support is not claimed for EV2400.
* Real hardware and Windows 7 validation are pending. No existing CP2112 IDs or protocols were changed.

## New in 1.5.5

* Find battery and repeated reads use finite volatile CP2112 timeouts, cancel failed transfers and retain the same USB connection; search reports the last communication error. Physical validation is still pending.

* CP2112 discovery and connection now allow the standard `10C4:EA90` and observed `89C4:001D` and `45EB:1451` USB identifiers. No firmware or OTP changes.
* Experimental bounded two-pass SBS reads for manufacturer name, device name and chemistry. Unsupported or inconsistent responses remain unavailable; real hardware validation is pending.

## New in 1.5.4

* **Two Windows files with every release**: the normal Windows build and a separate Windows 7 build (32-bit, Python 3.8). On Windows 7 the laptop battery reader uses the PowerShell 2.0 that ships with it.
* **Dyson packs**: V11/V15 data-line read (listen-only, never transmits) and the V6/V7/V8 PICkit EEPROM decoder, with Clear fault log and Restore backup (backup first, confirm, byte-by-byte verify), a hex editor for EEPROM files, wiring guides and a firmware picker that never flashes.
* **One read rule for every battery**: keep trying until the pack answers, beep once, stop and show the reading.
* **Firmware library**: Lenovo pack matching, Save to library, recognition of known Dyson files by checksum (never bundled) and folder import.
* **Laptop battery window**: reads until found with one beep, shows more fields and saves a read-only firmware data extract.
* **ESP32 power board** (experimental): a low-cost charge and discharge option beside SCPI instruments. It never raises charge current, never touches the gauge and trips everything off on over-current, voltage, temperature, sensor faults or a lost link. Parts, wiring and first tests in docs/ESP32-POWER.md and docs/ESP32-POWER-wiring.html.

Not yet tested on real hardware: Dyson packs, the ESP32 power board and the Windows 7 build on a Windows 7 PC.

## New in 1.5.3

Controller-specific individual service operations, including explicit 128-bit key entry for BQ30Z554-R1 (single attempt, no automatic recovery reset). BQ40Z60 and BQ78Z100 exact profiles. PF clear and reset require repaired isolated pack pre-checks and clear active safety flags. No new undocumented commands or changes to Files menu. Physical hardware remains unvalidated.

## New in 1.5.2

Makita LXT has a single port selector with explicit Connect, firmware-only Test, Disconnect and Read LXT. OBI serial handles are released after each transaction. Cell replacement requires the verified port and shows only the selected controller's procedure. No new reset or write commands. Hardware validation remains pending.

## New in 1.5.1

Controller-first adapter selection. Choose a controller, then a compatible adapter and port, check wiring, and connect. The bar now shows adapter firmware requirements and connection capability; inventory does not probe the pack. A read-only connection test is available after connecting. Changing the controller closes an idle shared session and clears authorization. Reference-only packs have no live Connect; alternate workflows open their existing tools or guides. Milwaukee M18 links to the external m18-protocol project; no native M18/M12 driver or new reset commands.

[Connection manager guide](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.5.1/docs/CONNECTION_MANAGER.md)

## Changes in 1.5.0

**Files → Firmware library** adds an offline private archive, 18 source records, optional retrieval of four specific VESC BMS builds, independent backup comparison, target matching, integrity checks, guided file review and technician history. Use **Fetch starter** or import the separate starter ZIP. The app verifies all four SHA-256 hashes. Firmware sources for TI, Lenovo and Dyson are links only.

**Service limits** — No automatic flashing, internal battery firmware extraction or new reset commands. Hardware compatibility has not been tested. Keep the local database private and back it up.

[Library instructions and source index](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.5.0/docs/FIRMWARE_LIBRARY.md)

## Changes in 1.4.3

**Files → Protocol Studio** adds independent JSON profiles, a decoder editor, serial and Linux SocketCAN reception, imported SMBus and I2C payloads, simulated replay and before/after reports. Existing manual key fields and Scripts (advanced) remain available. No custom write or reset commands.

**Laptop battery → Firmware check** shows system identity, OS path and external power. Look up Lenovo, HP, Dell, ASUS and Acer models. This read-only check cannot release the embedded controller or read or flash installed pack firmware. No physical hardware testing was performed.

[Setup, examples and manufacturer references](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.4.3/docs/PROTOCOL_STUDIO.md)

## Changes in 1.4.2

**Chip and adapter guide** — Open **Reference → Chips → Chip guide** or use the shortcut on Reset, BMS profiles, Workshop or EEPROM. The guide follows the selected device. Search for a chip number, pack, protocol or adapter. Changing the guide selection leaves the working controller untouched. Each entry covers supported operations, firmware, interface, wiring limits, checks, service availability and sources. Community tools and vendor listings are labeled separately. No new reset commands.

**USB-UART (TTL)** — Open EV BMS Analyzer → 01 → Interface. Open Port / host to refresh the available serial ports, or type the confirmed COM or Linux tty name. Match the pack's documented electrical level and 8N1 baud rate, then select the exact protocol and group count. For supported JBD or Daly variants use page 03. A UART interface alone cannot identify the BMS. Never substitute it for RS-232, RS-485, SMBus or XGT TR.

**Coverage** — 71 controller choices, three additional TI service choices, 22 EEPROM entries, 70 vendor-only listings and 10 adapter guides. Hardware capability is shown per record. The reference includes untested and offline workflows. No physical devices were tested for this release.

[Read the full guide](https://github.com/shubietah/battery-BMS-Analyzer/blob/v1.4.2/docs/CHIP_GUIDE.md)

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
