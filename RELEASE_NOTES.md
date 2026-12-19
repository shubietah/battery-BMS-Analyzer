# Shubietah Battery BMS Analyzer 1.3.0

Experimental desktop release. Physical adapters and battery packs have not been validated.

## Choose one download

* **Windows x86 (also runs on x64 Windows)** — Run `battery-BMS-Analyzer.exe` directly. The portable build includes the Python runtime, desktop UI, serial and HID modules, device data, adapter firmware and flashing utilities. No source tree or Python installation is needed. Windows may still require hardware drivers. TI EV2300/EV2400 requires the separate legacy TI control. See Help → Hardware drivers.
* **Linux x86-64** — Extract `battery-BMS-Analyzer-linux-x86_64.tar.gz` and run `./battery-BMS-Analyzer` in a graphical desktop. USB permissions and system libraries apply. Adapter updates on Linux need avrdude or esptool.
* **SHA256SUMS.txt** — Compare with the SHA-256 of the downloaded file.
* **bridge_uno.hex** — Optional standalone SMBus adapter firmware. It is already inside both applications.

* **bridge_esp32c3.bin** — Optional standalone merged SMBus image for ESP32-C3 with native USB and 4 MB flash. Already included in both portable packages.

## What changed in 1.3.0

* **This laptop's battery** (Diagnose → This laptop): reads the battery of the computer the app runs on, with no adapter, through the Windows battery driver (WMI as a fallback) or Linux `/sys/class/power_supply` (plus tp_smapi on older ThinkPads). Shows design and full-charge capacity, health and wear, cycles, voltage, current, temperature, chemistry, maker, model, serial and date where the laptop passes them on. Nothing is written to the battery.
* **Extract firmware data** (same page, read-only): saves the reading, the laptop's ACPI battery tables, a scan of them for the battery and SMBus path and, on Linux as root, an optional EC RAM snapshot. The gauge's own firmware can't be read from inside a laptop: take the pack out and use an external adapter. See docs/LAPTOP-BATTERY.md.
* **Dyson packs**: two new Controller choices. V11/V15 data-line read (listen-only, never transmits) with state of charge, runtime, charger and trigger. V6/V7/V8 PICkit EEPROM decoder (Intel HEX, hex text, MPLAB X table, raw .bin) with name, runtime, fault log and LED codes.
* **Dyson V6/V7/V8 service**: Clear fault log on FU-Dyson-BMS packs and Restore backup (pre-lockout read or a known-good stock image for the same PCB, recognised by checksum). Both make a backup first, ask before writing and compare every byte on the verify read.
* **Dyson firmware picker**: per pack family, the bundled open firmware (tinfever FU-Dyson-BMS V1, GPL-3, with its licence), your own stock files imported once into Documents/Shubietah BMS firmware/Dyson (checksum-checked, never shipped), or another file. The app shows the PICkit or OpenOCD step; it does not flash.
* **Hex editor** for the Dyson EEPROM and Tools → EEPROM: offset, 16 bytes and ASCII per row, changed bytes marked and listed, nothing applied until Apply.
* **Wiring guides** for USB-serial (V11/V15 read), PICkit (V6/V7/V8) and SWD (V10/V11/V15).
* **One read rule for every battery**: keep trying until the pack answers, beep once, stop and show the reading. SBS Find battery now stops after one full read (Registers → Continuous still polls live), and Makita Read LXT retries until the pack is seated.
* **ESP32 power board** (Charge & test → Charge / discharge, Transport = esp32, experimental): a low-cost alternative to SCPI instruments. A second ESP32-C3 with its own image switches a current-limited CC/CV charger and a discharge load. It never raises charge current and never touches the gauge, and trips everything off on over-current (also in hardware), over- and under-voltage, reverse current, temperature, sensor faults or a lost link. Parts, wiring and first tests in docs/ESP32-POWER.md.
* **EV Workshop** mode with pack analysis, read-only interfaces and repair verification guides (docs/EV-Workshop).
* **Releases** are now published as the latest release rather than a pre-release.

## Validation (1.3.0)

All test suites pass in CI. None of the 1.3.0 hardware paths has been tested on a real laptop, Dyson pack, PICkit or ESP32 power board yet. Bench-check each before relying on it.

## Changes in 1.2.0

* **New layout.** A menu on the left replaces the two rows of tabs: Home, Connect, Diagnose (read-only), Service (writes), Charge & test, Files and Reference. Home has three shortcuts (Diagnose a pack, Service after cell swap, Charge / capacity test), status chips show cell spread, lock state and PF state, and Diagnosis gives a plain verdict with the next step. Reports are saved to a job folder per pack (Documents/Shubietah BMS jobs).
* **Cell replacement wizard** (Service → Cell replacement), one six-step flow for every supported pack: identify, pre-checks (cells ≥ 3.0 V and within 50 mV, 0–45 °C), confirm (Authorised tick and typed serial), run, reseal, test. Each step is read back before the next.
* **TI gauges: unseal → full access → clear PF → reset → reseal → test** for bq40z50-R1/R4, bq4050, bq40z80 and bq78350-R1 (default or your own key), bq30z554-R1 (HMAC with your own key; TI prints no default), bq28z610 and bq78z100 (I²C AltManufacturerAccess, your own key). Sources per chip are in docs/CELL-SERVICE.md. bq28z620, bq3060, bq20z, Sanyo, Renesas, Milwaukee, DeWalt, Bosch and Ryobi stay reference only.
* **Makita LXT clear errors** after a cell swap through an ArduinoOBI adapter (test mode, reset error, lock state read back).
* **Dyson V6 / V7 / V8 lockout clear** (stock PIC16LF1847 firmware): the app checks a PICkit 3/4 EEPROM read and makes a backup plus a patched EEPROM-only HEX; you write it with the PICkit and open the verify read. Wiring and a per-programmer guide are in docs/HARDWARE.md.
* **Live pinout finder** (Summary → Pinout finder): read-only, you type the pad voltages, it offers only plausible SDA/SCL pairs, refuses writes and locks after two matching SBS reads.
* **Bridge firmware v4** (Uno hex and ESP32-C3 image) adds the write paths the service needs: SMBus word to 0x0B/0x00, 20-byte block to 0x0B/0x2F and I²C word to 0x55/0x3E.

Authorised servicing only: a pack you own or are authorised to repair, after the faulty cells were replaced. Clearing a flag does not fix a blown fuse, FET or AFE. Bench-test every serviced pack.

## Validation (1.2.0)

All 8 test suites pass (simulator, service, wizard, pinout finder, Dyson, diagnostics, profiles, bench). None of the 1.2.0 write paths has been tested on a real adapter or pack yet.

## Changes in 1.1.3


* In Battery Info → Summary, choose Find battery after connecting a verified SBS fixture. Two consistent replies start live readings with a single optional beep. A lost response clears readings and resumes searching. This feature cannot identify safe connector pins.
* Bench view adds vertical SOC and estimated SOH bars and a cell voltage comparison. Five main tabs group related tools. Find Reset under Device Control.
* Filter 81 community laptop connector records, including 60 additions. Review the source notes before use. See docs/PROFILES.md for references.

### Validation (1.1.3)

The simulator test covered a missing response, initial detection, loss of contact and recovery. The alert fired once per acquisition. Physical USB adapters, battery connectors and speaker output still require bench verification.

## Earlier features

* Versioned desktop with a new SBS dashboard, single or continuous reads, pack identity, cell spread and health estimate.
* USB setup for Windows and Linux with inventory, vendor links, platform instructions and an optional Linux CP2112 access rule. Vendor driver installation is separate.
* Nine wiring diagrams and a laptop connector viewer. Community pinouts are unverified. Confirm the part and viewing direction independently.
* ESP32-C3 SMBus bridge included alongside Makita OBI. Select Makita to preselect OBI firmware. Always check the exact board and disconnect the pack before flashing.

## Existing features

* The shared Controller menu updates Battery Info, Device Control and Reset for 34 choices. Confirm any SBS name suggestion against the board. Compare consecutive captures from the same source and save the report before switching. Hardware capabilities vary by profile.
* Tools → Hardware firmware includes both SMBus and Makita OBI images for the ATmega328P Uno R3. Disconnect the pack first. Uno R4 is unsupported.

* New BMS profiles, standard Makita LXT telemetry via ArduinoOBI, 4S–23S CSV review, adapter updates and a simulator.
* Tools → EEPROM supports CP2112 reads with two matching passes and backup-first programming for selected isolated I²C memory chips. Never program a connected pack. External-programmer images are supported for other listed parts.
* Tools → Bench adds calibration comparisons, chemistry lookup, USB inventory, a restricted text SMB reader, selected design-field reads and offline DFI/BIN copies.
* Diagnostic access and verified resealing on supported profiles. New profiles use manufacturer authentication. PF clearing remains simulated.

Start with the simulated adapter. No hardware operation or software report establishes that a battery is safe. The Windows executable is unsigned.

© 2026 Shubietah. Third-party notices and source references are included in the repository.
