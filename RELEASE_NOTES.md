# Shubietah Battery BMS Analyzer 1.3.0

Experimental desktop release. Physical adapters and battery packs have not been validated.

## Choose one download

* **Windows x86 (also runs on x64 Windows)** — Run `battery-BMS-Analyzer.exe` directly. The portable build includes the Python runtime, desktop UI, serial and HID modules, device data, adapter firmware and flashing utilities. No source tree or Python installation is needed. Windows may still require hardware drivers. TI EV2300/EV2400 requires the separate legacy TI control. See Help → Hardware drivers.
* **Linux x86-64** — Extract `battery-BMS-Analyzer-linux-x86_64.tar.gz` and run `./battery-BMS-Analyzer` in a graphical desktop. USB permissions and system libraries apply. Adapter updates on Linux need avrdude or esptool.
* **SHA256SUMS.txt** — Compare with the SHA-256 of the downloaded file.
* **bridge_uno.hex** — Optional standalone SMBus adapter firmware. It is already inside both applications.

* **bridge_esp32c3.bin** — Optional standalone merged SMBus image for ESP32-C3 with native USB and 4 MB flash. Already included in both portable packages.

## What changed in 1.3.0

* **Final release of this round.** Same features as 1.2.0 (new left-menu layout, cell replacement wizard for TI bq40z50 / bq4050 / bq40z80 / bq78350 / bq40z60 / bq30z554 / bq28z610 / bq78z100, Makita clear errors, Dyson V6/V7/V8 lockout clear, live pinout finder), plus:
* Dyson step in the wizard says plainly that Dyson packs use a PICkit and files, not the app's adapter.
* shubietah.com stays in step with each release: the website's members-only Battery BMS Analyzer page gets this version's chip support table automatically.
* The EV Workshop is **on hold** (not enough data yet for advanced EV diagnostics) and is not shown in this release.

Nothing has been tested on a real adapter or pack yet. Authorised servicing only; bench-test every serviced pack.

## What changed in 1.2.0

* **New layout.** A menu on the left replaces the two rows of tabs: Home, Connect, Diagnose (read-only), Service (writes), Charge & test, Files and Reference. Home has three shortcuts (Diagnose a pack, Service after cell swap, Charge / capacity test), status chips show cell spread, lock state and PF state, and Diagnosis gives a plain verdict with the next step. Reports are saved to a job folder per pack (Documents/Shubietah BMS jobs).
* **Cell replacement wizard** (Service → Cell replacement), one six-step flow for every supported pack: identify, pre-checks (cells ≥ 3.0 V and within 50 mV, 0–45 °C), confirm (Authorised tick and typed serial), run, reseal, test. Each step is read back before the next.
* **TI gauges: unseal → full access → clear PF → reset → reseal → test** for bq40z50-R1/R4, bq4050, bq40z80 and bq78350-R1 (default or your own key), bq30z554-R1 (HMAC with your own key; TI prints no default), bq28z610 and bq78z100 (I²C AltManufacturerAccess, your own key). Sources per chip are in docs/CELL-SERVICE.md. bq28z620, bq3060, bq20z, Sanyo, Renesas, Milwaukee, DeWalt, Bosch and Ryobi stay reference only.
* **Makita LXT clear errors** after a cell swap through an ArduinoOBI adapter (test mode, reset error, lock state read back).
* **Dyson V6 / V7 / V8 lockout clear** (stock PIC16LF1847 firmware): the app checks a PICkit 3/4 EEPROM read and makes a backup plus a patched EEPROM-only HEX; you write it with the PICkit and open the verify read. Wiring and a per-programmer guide are in docs/HARDWARE.md.
* **Live pinout finder** (Summary → Pinout finder): read-only, you type the pad voltages, it offers only plausible SDA/SCL pairs, refuses writes and locks after two matching SBS reads.
* **Bridge firmware v4** (Uno hex and ESP32-C3 image) adds the write paths the service needs: SMBus word to 0x0B/0x00, 20-byte block to 0x0B/0x2F and I²C word to 0x55/0x3E.

Authorised servicing only: a pack you own or are authorised to repair, after the faulty cells were replaced. Clearing a flag does not fix a blown fuse, FET or AFE. Bench-test every serviced pack.

## Validation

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
