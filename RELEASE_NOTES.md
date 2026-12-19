# Shubietah Battery BMS Analyzer 1.1.3

Experimental desktop release. Physical adapters and battery packs have not been validated.

## Choose one download

* **Windows x86 (also runs on x64 Windows)** — Run `battery-BMS-Analyzer.exe` directly. The portable build includes the Python runtime, desktop UI, serial and HID modules, device data, adapter firmware and flashing utilities. No source tree or Python installation is needed. Windows may still require hardware drivers. TI EV2300/EV2400 requires the separate legacy TI control. See Help → Hardware drivers.
* **Linux x86-64** — Extract `battery-BMS-Analyzer-linux-x86_64.tar.gz` and run `./battery-BMS-Analyzer` in a graphical desktop. USB permissions and system libraries apply. Adapter updates on Linux need avrdude or esptool.
* **SHA256SUMS.txt** — Compare with the SHA-256 of the downloaded file.
* **bridge_uno.hex** — Optional standalone SMBus adapter firmware. It is already inside both applications.

* **bridge_esp32c3.bin** — Optional standalone merged SMBus image for ESP32-C3 with native USB and 4 MB flash. Already included in both portable packages.

## What changed

* In Battery Info → Summary, choose Find battery after connecting a verified SBS fixture. Two consistent replies start live readings with a single optional beep. A lost response clears readings and resumes searching. This feature cannot identify safe connector pins.
* Bench view adds vertical SOC and estimated SOH bars and a cell voltage comparison. Five main tabs group related tools. Find Reset under Device Control.
* Filter 81 community laptop connector records, including 60 additions. Review the source notes before use. See docs/PROFILES.md for references.

## Validation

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
