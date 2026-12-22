# Laptop battery window

The **Laptop battery** window (header button, Controller → laptop record → Read laptop battery, or the OS connection) reads the battery of the computer the app runs on. No adapter, no clips, nothing written to the battery.

## How to use it

1. Open **Laptop battery**. It starts reading at once.
2. It keeps trying until a reading arrives (attempt number and reason on the status line), then beeps once, stops and shows the data. **Stop** cancels the search; **Read again** starts a new one. The beep follows the app's sound setting.
3. **Save readings** writes the table as JSON. **Firmware check** opens the five-brand support precheck.
4. **Extract firmware data…** saves the read-only extraction described below.

Each read combines two OS sources: the window's own CIM (Windows) or power_supply (Linux) read, and the battery-driver read in `src/host_battery.py`. The driver read adds **Manufacturer**, **Chemistry** and **Manufactured** at the end of the table and fills dashes it can answer (cycle count, voltage, temperature). If one source fails, the other still gives a full row.

On Linux, run as a normal user. Only the optional extras below need root.

## What you see, and where it comes from

| Field | Windows | Linux |
|---|---|---|
| Design / full-charge / remaining capacity | battery driver (mWh) | `energy_*` (mWh) or `charge_*` (mAh) |
| Health and wear | full-charge ÷ design, worked out here | same |
| Cycle count | battery driver (0 or n/a when the firmware doesn't report it) | `cycle_count` |
| Voltage, power, current | voltage and rate from the driver; current = power ÷ voltage | `voltage_now`, `current_now` / `power_now` |
| Temperature | only if the firmware answers BatteryTemperature (most don't) | `temp` (rare), tp_smapi |
| Chemistry, manufacturer, model, serial | driver strings | `technology`, `manufacturer`, `model_name`, `serial_number` |
| Manufacture date | driver (often empty) | `manufacture_year/month/day`, tp_smapi |
| Charge thresholds, driver health | n/a | `charge_control_*`, `health` |

Windows: the battery is opened with read access only, and only query calls are used (IOCTL_BATTERY_QUERY_TAG, QUERY_INFORMATION, QUERY_STATUS). If that fails, the `root\wmi` battery classes are read through PowerShell.

Everything the OS returned is listed in the right-hand box, so you can compare with the fields above.

## Why some values are missing

On a laptop the fuel gauge talks only to the embedded controller (EC). The EC reads the gauge over its own SMBus and passes a summary to Windows or Linux through ACPI (`_BIX`/`_BIF` and `_BST`). Fields the EC doesn't pass on (cell voltages, SafetyStatus, PFStatus, lifetime data) can't be read from the OS. For those, take the pack out and read it with an adapter on Diagnose → Registers.

## Extract firmware data (read-only)

**Extract firmware data…** asks for a folder and saves a new `laptop-battery-extract-<time>` folder with:

* `battery-report.txt` / `.json`: the reading.
* `acpi/DSDT.bin`, `acpi/SSDT*.bin`: the laptop's ACPI tables, which hold the BIOS side of the battery (the PNP0C0A device and the EC fields its methods read). Windows reads them through GetSystemFirmwareTable (it returns only the first SSDT). Linux needs root (`sudo`) for `/sys/firmware/acpi/tables`. Disassemble with ACPICA: `iasl -d DSDT.bin`.
* `acpi-battery-scan.txt`: which battery devices and methods the tables contain, and whether the host has any path to the gauge's SMBus.
* `ec-ram.bin` / `.txt` (Linux, tick "Include EC RAM (root)"): 256 bytes of EC RAM, where the EC keeps its copy of the gauge's values. Needs root and the `ec_sys` module already loaded **without** write support (`sudo modprobe ec_sys`). The app opens the file read-only and never loads modules. Some ECs react to reads of their registers, so leave this off unless you need it.
* `README.txt`: what was saved, what wasn't, and why.

### What can't be extracted from inside the laptop

The battery's own firmware, meaning the gauge's instruction flash (its program) and data flash (calibration, protection settings, lifetime and fault records):

* The host never sees the gauge's SMBus. Talking to it through the EC means writing to the EC's SMBus registers, which can hang the EC or send a command to the gauge. The app doesn't do it.
* TI gauges return data flash only when unsealed, and most laptop makers change the unseal keys. Unsealing is a write.
* Reading TI instruction flash also needs full access and ROM mode, which stops the gauge until reset.

To read the gauge itself, take the pack out and connect it to a CP2112, TI EV2300/EV2400 or the DIY bridge: Diagnose → Registers and Diagnosis (read-only SBS), Files → Data flash files (BQ4050, BQ78350-R1 design fields) and Files → EEPROM & recover → Recover (3 to 9 reads with a byte-wise vote).

## Platforms

Windows and Linux. Other systems show a message and keep retrying until you press Stop.
