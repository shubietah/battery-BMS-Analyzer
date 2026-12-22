# EV Workshop

**Desktop guide • Windows and Linux • EV BMS Analyzer**

Use this workspace to investigate a weak group, compare a pack before and after professional service, and document what was actually verified. The original laptop and tool workbench remains under **BMS Analyzer**. Its chip selection, PF commands, scripts, wiring and reset procedures do not apply to vehicles.

[Interfaces & CSV](INTERFACES.md) · [Diagnostics & repair](REPAIR.md) · [Engineering requirements](REQUIREMENTS.md) · [Vehicle index & sources](SOURCES.md)

## Main menu

![EV Workshop main menu](menu.png)

Use **Main menu** to return from any tool. **Back** and **Next** follow the numbered order. The right side of each entry describes the capability available in this build.

| No. | Tool | Current mode |
|---|---|---|
| 01 | Vehicle Identification | Setup |
| 02 | Full Vehicle Scan | Import |
| 03 | BMS Live Data | Snapshot |
| 04 | Battery Pack Visualizer | Chart |
| 05 | Cell Health Analyzer | Analysis |
| 06 | Battery Capacity Test | Log analysis |
| 07 | Cell & Module Replacement | Verify |
| 08 | Balancing Assessment | Analysis |
| 09 | BMS Configuration | OEM record |
| 10 | Calibration & Relearning | OEM record |
| 11 | Fault Diagnosis & Repair | Guided |
| 12 | High-Voltage System | OEM record |
| 13 | Charging System | OEM record |
| 14 | Thermal Management | Analysis |
| 15 | BMS Board Repair | Worksheet |
| 16 | EEPROM & Firmware Analyzer | File analysis |
| 17 | CAN Analyzer | Log analysis |
| 18 | Bench Diagnostics | Worksheet |
| 19 | AI Troubleshooting Assistant | Rules only |
| 20 | Battery Health Certificate | Draft only |
| 21 | Repair History | Reports |
| 22 | Vehicle & BMS Database | Catalog |

## Import formats and operating limits

Use UTF-8 comma-separated files with the headers below, up to 8 MiB and 100,000 rows. A new file replaces the summary for that tool. Export before starting another job. Load the baseline in 01 before importing additional evidence.

- **02** reads an external scan with `ecu,dtc,status`. The first 250 entries appear in the summary and report. It sends no scan requests.
- **03** displays the last snapshot. Obtain it in 01. There is no continuous vehicle connection.
- **06** integrates `seconds,volts,amps` using trapezoidal integration. Use positive discharge current and strictly increasing times no more than 60 seconds apart. Ah and Wh cover only the captured interval.
- **08** compares measured minimum and maximum group voltages. **14** ranks temperatures from paired data. Neither controls the battery.
- **09, 10, 12, 13, 15 and 18** record external work and findings for the current report. They do not issue hardware commands.
- **16** reads a binary file up to 8 MiB and reports its size, SHA-256 fingerprint and 00/FF counts. No image modification.
- **17** counts hexadecimal CAN IDs and validates payload lengths from `id,data`, e.g. `7E8,03 41 0D 00`. It lists the top 100 numeric identifiers without decoding signals or distinguishing bus channels.
- **11 and 19** provide a local rule-based review of measurements and external codes. No AI service is connected.
- **20** previews and exports the current technician report. It cannot issue a certified health assessment. **21** opens a previously exported text report up to 1 MiB without modifying the current job.
- **22** searches the complete identification catalog. Return to 01 to select the model and interface.

## Try the complete workflow without a battery

1. From a checkout containing this change run `python src/bms_app.py` on Windows or `python3 src/bms_app.py` on Linux with Tk installed. Serial hardware additionally needs `python -m pip install pyserial`. Older packaged binaries do not acquire features from a repository update.
2. Stop the current reader, scripts and bench activity. Disconnect the legacy adapter in the app. Choose **EV BMS Analyzer** in the top bar. The entire workspace changes. Switching back retains the EV job in memory. Export before closing.
3. Choose **01 Vehicle Identification → Demo**. The simulated 96-group pack opens on **04 Battery Pack Visualizer**. The loaded minimum is 3,440 mV and the spread is 223 mV. Select a chart bar or table row for details.
4. Open **05 Cell Health Analyzer**. M06 / G042 ranks first. Its 250 mV drop over a 50 A change gives 5.00 mΩ apparent resistance. Inspect comparable measurements and sensing faults before proposing replacement. Open **Troubleshooting guide** for alternative explanations.
5. Open **07 Cell & Module Replacement**. Enter a training part number and procedure reference. Select **Demo comparison**. The same group's sag changes from 250 to 57 mV. The app reports the largest absolute change, which may represent deterioration in another case.
6. **Export report** creates a local plain-text record, including unchecked items and measurement values. The record cannot certify a pack. **New job** discards in-memory results. Verify port settings again before each new connection.
7. To test file import separately use [before.csv](before.csv), then **Import after CSV** with [after.csv](after.csv). Both files contain synthetic readings. Never submit training data as a customer's test.

## 01  Vehicle Identification

![EV identification and independent adapter selection](screen-0.png)

Choose the actual application. The workspace accepts BEVs, HEVs, plug-in hybrids, e-bikes, scooters, electric motorcycles, utility vehicles, storage and other smart packs. Search by make, model and year, then double-click or press Enter. The list shows the first 150 matches. For unlisted packs type the exact product name, BMS marking and revision. Confirm the application manually, especially for hybrids. A model search does not identify an installed ECU.

For a vehicle scanner use validated exports in [Workshop format](INTERFACES.md). For a compatible small pack choose the actual electrical interface and documented protocol separately. A serial read produces one voltage snapshot. The optional TCP client expects a compatible gateway. J2534 inventory lists installed Windows drivers only.

## 04  Battery Pack Visualizer

![Voltage chart and selected group](screen-1.png)

The graph shows group voltage relative to the pack median. Amber marks the minimum, including ties. This is a relative comparison. The chart rescales per capture. Use the numeric table to compare jobs. Voltage-only interfaces do not invent temperature, SOC, load or module mapping. Group numbers refer to channel order.

## 05  Cell Health Analyzer

![Ranked comparison and troubleshooting guide](screen-2.png)

A paired capture ranks absolute sag deviation. A single voltage capture ranks absolute voltage deviation. The signed peer column shows the direction of the difference. A near-zero spread does not rule out uniform degradation. A high rank does not establish electrical failure. Consult the [decision guide](REPAIR.md).

## 07  Cell & Module Replacement

![Replacement parts, technician checklist and before-after comparison](screen-3.png)

Record the actual old and replacement parts, BMS version, OEM procedure reference and DTC evidence. Check only work supported by a technician's evidence. For a direct voltage read choose **Read after snapshot** with the original interface settings and same pack. For a CSV baseline use **Import after CSV**. Review all group values in the report. A successful comparison only confirms matched input structure.

**Limitations:** no native J2534 vehicle requests, automatic VIN scan, CAN decoding, DTC retrieval, configuration changes, contactor actuation, balancing commands, PF clear or reset. OEM activity is recorded manually. The vehicle index includes multiple years, variants and source overlaps. Do not use its count as the number of hardware-tested vehicles.
