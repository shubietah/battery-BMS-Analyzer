# Supplementary engineering requirements

[Workshop manual](README.md) · [Sources and profile evidence](SOURCES.md)

## Current architecture

- The two top buttons in `src/bms_app.py` switch between the original workbench and an independent `Workshop` frame. Preserve the legacy seven navigation groups and twenty entries. No legacy write controls or controller selection in EV mode. Do not share the active pack adapter.
- `src/ev_workshop.py` owns the 22 numbered tools and main menu, job record, locally exported report, serial/TCP worker and queue. Keep Tk changes on its main thread. The menu order and offline file analysis live in `src/ev_menu.py`. The app starts in the original workspace. The EV page loads on demand.
- `src/ev_data.py` parses paired snapshots, inventories Windows pass-through registrations and computes ranks and comparisons. `src/ev_links.py` implements fixed voltage queries. `data/ev_models.csv` is included through the existing portable data directory.
- No OEM programming, remote telemetry, live vehicle scan, raw command editor or high-voltage control is implemented. Keep support badges specific to operation, hardware revision and evidence.

## Development sequence and acceptance criteria

| Order | Deliverable | Evidence required before enabling |
|---|---|---|
| 1 | Profile registry and identifier | Match manufacturer, pack part, market, year, ECU variant and firmware. Unknown, conflicting or incomplete identification stays in manual/offline mode. |
| 2 | Physical adapter qualification | Test with isolated equipment, known-good captures, vendor tool and simulator. Include unplug, permission denied, timeout, incorrect address, truncated reply, echo, reordered packets and stale data. |
| 3 | USB J2534 Windows service | Establish adapter model and driver bitness first. Use a separate matching-bitness process, trusted signed DLL, documented API version, read-only signal allowlist, exclusive channel ownership, bounded reads and clean disconnect. Never load an arbitrary registry DLL in the GUI. Test a real device before showing a connected badge. |
| 4 | Vehicle transports | Implement Classic CAN and ISO-TP separately from CAN FD, DoIP and vendor APIs. Add Linux SocketCAN, documented BLE GATT and authorized OEM interfaces per hardware. Negotiate capabilities rather than assuming that J2534 implies CAN FD. |
| 5 | OEM read profiles | Decode documented identification, DTCs, freeze frames, SOC/SOH provenance, pack V/A, group voltages, block units, temperature map, charging and cooling feedback, isolation and contactor status where exposed. Validate against the OEM tool. Never infer unsupported readings as zero. |
| 6 | Advanced diagnostics | Add synchronized time series, confidence and quality flags, signal dropout detection, peer sets, thermal trends, self-discharge history, repeatable pulse resistance and measured energy integration. Distinguish measured energy, BMS SOH and estimates. No automated component condemnation. |
| 7 | Service workflows | Use a model-specific OEM procedure reference, qualified role, preconditions, evidence capture, technician confirmation, authenticated authorized tool, post-scan and audit record. Show “External OEM procedure” until end-to-end validated. Never reuse laptop unlock/PF scripts or generic resets. |
| 8 | Reporting | Job folders, redacted PDF/CSV, explicit session timestamps, signed technician record and audit history. Distinguish input files from physical reads and synthetic examples. No cloud upload by default. |

## Coverage backlog

- **Vehicles:** prioritize BYD, MG, Geely, Zeekr, Changan, GAC, Chery, XPeng, VW ID, Hyundai/Kia, Tesla and Nissan. For HEV/PHEV include Toyota/Lexus, Honda, Mitsubishi, Ford, Hyundai/Kia and BYD DM-i. Treat regional variants and model-year updates separately.
- **Small traction packs:** qualify JBD, Daly and documented Modbus devices first. Investigate JK, ANT, Seplos, Pylontech, Victron, Orion and other documented systems. Separate CANopen, vendor CAN, RS-485, RS-232, TTL and BLE profiles. Brand-level support must not be inferred from transport.
- **Bicycles and scooters:** track Bosch eBike, Shimano STEPS, Bafang, Xiaomi, Segway-Ninebot and other packs by controller and firmware. Where proprietary service access is required, support authorized report import and external-tool handoff. No pinout guessed from a connector shape.
- **Bench and module work:** add documented fixture IDs, isolated interface selection, measurement imports and independent calibration evidence. No direct PC connection to traction voltage. Dedicated NiMH block and multi-cell voltage ranges need new units, tests and user labels.

## Profile submission card

Copy the following into a new profile review. Leave unknown values blank and state what evidence is missing.

```text
Application / market / make / model / year / trim
Battery manufacturer / part / revision / chemistry / replaceable unit
BMS hardware / software / identification evidence
Channel count / group, block or cell / mapping / temperature probe locations
Interface / adapter revision / driver / pinout source / isolation
Protocol specification revision / read operation / unit / scaling / invalid markers
Sanitized capture / reference instrument / expected values / tolerance
Service document and revision / applicability / OEM dependencies
Supported operations / unsupported operations / open hazards
Reviewer / hardware validation date / regression tests
```

Use progressive labels: catalog only → offline decoded → simulated protocol → physical read verified → OEM workflow verified. Validate each capability independently. Never promote an entire model family based on one pack.

## Test and release checklist

Run from repository root with Python, Tk and the packages specified in the main README.

```sh
python -I tests/test_ev_workshop.py
python -m unittest discover -s tests
python src/bms_app.py --self-test
```

The first command needs no battery. The second and third need a display for full coverage. Desktop self-test also imports hidapi and pyserial. Existing packaged self-test opens the EV demo, checks the comparison and switches back. Use a clean Windows and Linux build to retest portable paths. Verify the screenshots at 1090×770 and check small screens and display scaling. Confirm only the EV workspace hides legacy tools, repeated switching preserves state, serial readings never appear as paired data, invalid files cannot overwrite a valid capture, and reconnecting does not silently mix jobs.

Before a production release collect real adapter traces, compare all channels with an approved meter or reader, test loss of communication, verify source licensing and review local safety requirements. Keep customer identifiers out of public issues, examples and commits.
