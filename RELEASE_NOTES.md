# Shubietah Battery BMS Analyzer 1.4.1

Stable desktop release. Hardware validation is still required for individual adapters and pack revisions.

## Choose one download

* **Windows x86 (also runs on x64 Windows)** — Run `battery-BMS-Analyzer.exe` directly. The portable build includes the Python runtime, desktop UI, serial and HID modules, device data, adapter firmware and flashing utilities. No source tree or Python installation is needed. Windows may still require hardware drivers. TI EV2300/EV2400 requires the separate legacy TI control. See Help → Hardware drivers.
* **Linux x86-64** — Extract `battery-BMS-Analyzer-linux-x86_64.tar.gz` and run `./battery-BMS-Analyzer` in a graphical desktop. USB permissions and system libraries apply. Adapter updates on Linux need avrdude or esptool.
* **SHA256SUMS.txt** — Compare with the SHA-256 of the downloaded file.
* **bridge_uno.hex** — Optional standalone SMBus adapter firmware. It is already inside both applications.

* **bridge_esp32c3.bin** — Optional standalone merged SMBus image for ESP32-C3 with native USB and 4 MB flash. Already included in both portable packages.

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
