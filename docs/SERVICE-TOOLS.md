# Service tools and pack bench tools (1.8.0)

Two pages added in 1.8.0. Every function shows its status in the app: **implemented**, **physical validation
pending**, **planned** or **disabled**. No function in 1.8.0 has been confirmed on a real pack yet.

## Battery service → Service tools

For TI SBS gauges with a documented service plan (bq40z50 family, bq4050, bq40z80, bq78350-R1, bq40z60; bq30z554,
bq28z610 and bq78z100 where noted).

| Function | Status | What it does | Source |
|---|---|---|---|
| Record cell replacement | Implemented | Stores which cells were replaced, with what, in the pack history. Needed before a PF clear. | - |
| Data-flash backup | Implemented, validation pending | Reads 0x4000-0x5FFF twice through ManufacturerBlockAccess 0x44 (CP2112 or simulator), refuses if the reads differ, saves `.bin` + `.json` with SHA-256 under Documents/BMS Analyzer/backups. The gauge must be unsealed (Lock & keys). | TI TRM SLUUBC1 / SLUUCH2: DataFlashAccess 0x4000-0x5FFF |
| Data-flash restore | Planned | Needs TI's block-write procedure, which could not be read from the TRM in the build environment. | - |
| Run pre-checks | Implemented | Cells within 50 mV and 3.00-4.25 V, temperatures 0-45 °C and within 10 °C of each other, pack at rest (±100 mA), cell resistance within 2x the median, SafetyStatus clear, a fresh backup (under 12 h, checksum OK, same pack), cell replacement recorded. Unknown counts as not passed. | - |
| Clear service errors | Implemented, validation pending | Temporary faults only. Refuses a permanent failure (PFStatus not zero), a sealed gauge and failed pre-checks. Sends 0x0041 Device Reset, then 0x0030 Seal if needed, and reads OperationStatus, PFStatus and SafetyStatus back. Logged in the pack history and the report. | TRM MAC list: 0x0041, 0x0030, 0x0051, 0x0053, 0x0054 |
| PF clear after cell replacement | Implemented, validation pending | The existing Cell replacement sequence (unseal, full access, 0x0029, 0x0041, seal) with documented default or your own keys. Now also refused without a backup this session, a recorded cell replacement, measured cell resistance and a clear SafetyStatus. | as before, per chip in `bms_core.SVC` |
| Capacity relearn | Implemented as a guided cycle | Charge / discharge → Autocycle runs the learning cycle with your PSU and load; Calibrate compares FullChargeCapacity before and after. The Gauging (0x0021) toggle is planned until its flag position is confirmed from the TRM. | TI learning-cycle application notes |
| Calibration | Planned | Bench → calibration error calculation works. Writing coefficients needs the calibration data-flash addresses from the TRM. | - |
| Cell replacement setup | Planned | Needs the design data-flash addresses from the TRM. | - |
| Balancing status | Status only | Shows CBStatus (0x0076) raw. TI documents no manual balancing command for these gauges. | TRM MAC list |

Never offered: raising or disabling protection thresholds, MOSFET overrides, clearing a permanent failure without
the pre-checks, key search or cracking, unseal beyond the maker's documented keys, flashing firmware that is not
the maker's own.

Makita LXT keeps its own clear-errors flow (open-battery-information). Dyson keeps its PICkit EEPROM flow.

## Bench testing → Pack bench tools

For any pack, also packs with no data line. Nothing is sent to the pack.

| Function | Status | What it does |
|---|---|---|
| Analog board check | Implemented, validation pending | From your readings (every cell tap, B+ to B-, P+ to P-): cell sum against B, spread, over-charge and over-discharge state against the chip's published limits, output on or off and the likely cause. ABLIC S-8254A limits from its product page; type the exact rank values when you know them. Unknown boards get consistency checks only. |
| Cell resistance | Implemented | Two-point DC resistance per cell (rest and under load). Flags cells over 1.5x and 2x the pack's median. |
| Capacity test | Implemented | Reads a load log (time in s, current in A), counts mAh and compares with the rated capacity. For SBS packs with a bench PSU and load, Charge / discharge → Autocycle runs the cycle itself. |
| Pack history | Implemented | Every reading and service action per Pack ID under Documents/BMS Analyzer/pack-history, with the change since the last one. |
| PDF repair report | Implemented | First and latest reading, history, every service action (what was written or cleared), validation status and your note. No extra library. |

## Brands and packs in 1.8.0

| Pack | Read | Service | Bench |
|---|---|---|---|
| iRobot Roomba 500/600, Create 2 | Robot's Open Interface (voltage, current, temperature, charge, capacity, charging state). Decoder tested, validation pending | Disabled: no documented reset | All |
| Roborock S/Q/E robots (BRR-2P4S-5200S) | No data line (analog S-8254A in one teardown) | Disabled | All, with the S-8254A limits |
| Shark ION robot RVBAT850 | No data line (two-pin pack) | Disabled | All |
| Dreame V/T sticks, Tineco, Roborock H6/H7, Shark sticks | Research only: record the data line with AI-Logic-Analyzer | Disabled | All |
| Ecovacs, Eufy, Bissell, Samsung, LG | Planned | Disabled | All |
| Ninebot Max G30 | Ninebot BMS registers (cells, temperatures, health). Decoder tested, validation pending | Disabled | All |
| Xiaomi M365 family, Ninebot ES | As in 1.7 | Disabled | All |
| Kugoo, Dualtron, Inokim, Vsett, Zero | Through their JBD / Daly / JK / ANT smart BMS, or the analog check | Disabled | All |
| TI SBS gauges | As before | Backup, pre-checks, error clear, PF clear after cell replacement | All |

Scooter controller firmware, speed or region limits, serial numbers and activation are not touched.
