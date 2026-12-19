# EV Workshop implementation handover — 2026-12-19

## Branch and scope
- Base default branch: `f058ed9576f6f226ca474d29539e4bf476c8ffce`.
- Branch: `feature/ev-live-simulator-diagnostics`. Legacy `src/bms_core.py`, adapters, service functions and `src/bms_app.py` are untouched.
- The existing 22 numbered EV pages are retained. This milestone extends pages 03, 11 and 20; other pages remain at their existing maturity.
- GitHub repository tree, EV files, source register, tests and CI were inspected via GitHub connector. The sandbox cannot clone from github.com (DNS unavailable). Baseline tests were therefore NOT executed locally before modifications; CI validation is requested on the PR. Initial CI surfaced a simulator checksum error; commit 8052752 adjusts it to the existing JBD decoder checksum scope, pending verification. Do not interpret CI green as hardware validation.

## Implemented (software only)
- `src/ev_diagnostics.py`: immutable timestamped samples with provenance, group min/max/median/spread and per-group deviations; known flags with an explicit unknown/unsupported state; before/after job, profile, group topology, provenance, SOC/current checks; raw-evidence CSV export; deterministic simulator and read-only worker loop with bounded history/events, stop, stale state, error propagation and explicit new-session reconnect.
- `src/ev_workshop.py`: simulator controls on tool 03, weakness/fault evidence on 11 and simulated before/after report data on 20. Legacy adapter is never invoked by these controls.
- `tests/test_ev_diagnostics.py`: synthetic normal/weak group variation, flag interpretations, invalid voltages, mismatched jobs, disconnection, stale state, reconnect and export.
- GitHub Actions test job includes both EV test files.

## Simulated only
- Four monitored synthetic series groups (no physical module-position mapping), group 3 undervoltage, synthetic active cell-undervoltage flag, changing current and temperatures; synthetic post-service state. Results must never be treated as a real repair verdict.
- All analog values, counters and faults in this simulator are generated locally, not obtained from manufacturer hardware or diagnostic buses.

## Existing capability, not revalidated
- JBD 04 voltage-only, Daly 95 voltage-only and Modbus RTU FC04 voltage-only readers and associated test suite. See `docs/EV-Workshop/INTERFACES.md`. Vendor-specific hardware compatibility is not established.
- Original CSV analysis, repair form records, model catalog and 22-page layout.
- J2534: Windows registered-driver inventory only.

## Pending / limitations
1. Obtain CI logs and fix any regressions; run `python -I tests/test_ev_workshop.py`, `python -I tests/test_ev_diagnostics.py`, `python -m unittest discover -s tests`, `python src/bms_app.py --self-test` on a local machine with Tk where needed.
2. Live device polling is not yet connected: existing real protocol paths remain single-snapshot. Do not claim successful device polling.
3. Simulator now emits a synthetic JBD 04 voltage response and passes it through the existing decoder; it is not a device capture. Documented JBD 03 basic-info decoding and transport packet simulation with fragmented replies are next steps.
4. UI now binds workspace hide/destroy to stop the worker; this needs a headless/display smoke test on Windows and Linux.
5. Background live worker currently relies on the source's own timeout behavior; vendor transport-specific hard deadlines, partial-frame retries and exclusive port lock are pending.
6. Temperature distribution/graphs, calibration-specific time alignment, actual resistance estimation with synchronized current steps, persistent job history, PDF export, read-only OEM scan, J2534 bridge, CAN/UDS/ISO-TP, BLE and module-specific support are pending.
7. Physically test with qualified isolated hardware and an exact documented BMS variant; never send speculative commands or execute HV operations.

## Next test
Open EV BMS Analyzer -> 03 BMS Live Data -> Start simulated live session. Confirm group 3 weak and active fault shown; Stop confirms stale. Reconnect explicitly, collect changing data, Stop, then Capture simulated post-repair state. Review 11 and 20; export CSV log and technician text report. Switch to legacy via top navigation and confirm original function unaffected. Capture screenshots of this entire flow with a local Tk display.

## Hardware information needed (once)
J2534 adapter make/model, driver version and 32/64-bit architecture; first target vehicle year, market, trim; pack and BMS label/part number/firmware; approved electrical interface and OEM access. Hardware testing must await this information and qualified setup.

## Evidence and verification state
No hardware-tested or manufacturer-approved EV service operation has been added. The existing `docs/EV-Workshop/SOURCES.md` contains protocol research leads; do not upgrade them to verified variant profiles without original reference documentation and packet traces.
