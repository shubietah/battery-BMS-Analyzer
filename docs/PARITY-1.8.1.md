# 1.8.1 feature parity with 1.8.0

Baseline: release v1.8.0, commit `0e5eccee7a138d603be3010bbc179cb41e01c3ad`. Recorded in `tests/data/baseline_180.json`
and checked by `tests/test_181.py` (class `Parity` and `Gui.test_every_180_page_reachable`).

## Pages: every 1.8.0 page and where it is now

Each page keeps its own builder, buttons, interlocks and data formats; only its place in the menu changed.

| 1.8.0 location | Page | 1.8.1 location | Regression test |
|---|---|---|---|
| Overview › Summary | `summary_page` | Overview › Summary | test_181 `test_every_180_page_reachable` |
| Overview › Home | `home_page` | Overview › Home | test_181 `test_every_180_page_reachable` |
| Connection › Adapter & wiring › Hardware drivers | `driver_page` | Connection › Adapter & wiring › Hardware drivers | test_181 `test_every_180_page_reachable` |
| Connection › Adapter & wiring › Wiring | `wire_page` | Connection › Adapter & wiring › Wiring | test_181 `test_every_180_page_reachable` |
| Connection › Adapter & wiring › Bus self-test | `selftest_page` | Connection › Adapter & wiring › Bus self-test | test_181 `test_every_180_page_reachable` |
| Connection › Connectors & pinouts › Laptop connectors | `laptop_page` | Connection › Connectors & pinouts › Laptop connectors | test_181 `test_every_180_page_reachable` |
| Connection › Connectors & pinouts › Pinout | `pinout_page` | Connection › Connectors & pinouts › Pinout | test_181 `test_every_180_page_reachable` |
| Diagnostics › Diagnosis | `diagnosis_page` | Diagnostics › Diagnosis | test_181 `test_every_180_page_reachable` |
| Diagnostics › Cells | `balance_page` | Diagnostics › Cells | test_181 `test_every_180_page_reachable` |
| Diagnostics › Registers | `register_page` | Diagnostics › Registers | test_181 `test_every_180_page_reachable` |
| Diagnostics › BMS profiles | `profile_frame` | Diagnostics › BMS profiles | test_181 `test_every_180_page_reachable` |
| Diagnostics › Vacuum & other packs | `pack_links` | Diagnostics › Vacuum & other packs | test_181 `test_every_180_page_reachable` |
| Battery service › Cell replacement | `wizard_page` | Battery service › Cell replacement | test_181 `test_every_180_page_reachable`, test_wizard `test_full_service_on_simulator` |
| Battery service › Service tools | `svc_tools` | Battery service › Reset & recovery › Service tools | test_181 `test_every_180_page_reachable`, test_wizard `test_pf_clear_refused_without_backup_record_and_resistance` |
| Battery service › Lock & keys › Service | `service_page` | Battery service › Lock & security › Service | test_181 `test_every_180_page_reachable` |
| Battery service › Lock & keys › Keys | `keys_page` | Battery service › Lock & security › Keys | test_181 `test_every_180_page_reachable` |
| Battery service › Reset | `reset_page` | Battery service › Reset & recovery › Reset | test_181 `test_every_180_page_reachable`, test_wizard `test_catalog_routing_and_simulations` |
| Firmware › Firmware library | `fw_library` | Firmware › Firmware library | test_181 `test_every_180_page_reachable` |
| Firmware › EEPROM & recover › EEPROM | `eeprom_page` | Battery service › Advanced › EEPROM | test_181 `test_every_180_page_reachable` |
| Firmware › EEPROM & recover › Recover | `recover_page` | Battery service › Advanced › Recover | test_181 `test_every_180_page_reachable` |
| Firmware › Protocol Studio | `studio` | Firmware › Protocol Studio | test_181 `test_every_180_page_reachable`, test_wizard `test_studio_is_separate` |
| Bench testing › Charge / discharge › Charge / Discharge | `scpi_page` | Bench testing › Charge / discharge › Charge / Discharge | test_181 `test_every_180_page_reachable` |
| Bench testing › Charge / discharge › Monitor / Log | `monitor_page` | Bench testing › Charge / discharge › Monitor / Log | test_181 `test_every_180_page_reachable` |
| Bench testing › Pack bench tools | `pack_bench` | Bench testing › Pack bench tools | test_181 `test_every_180_page_reachable` |
| Settings › Hardware firmware | `hwfw_page` | Firmware › Hardware firmware | test_181 `test_every_180_page_reachable` |
| Settings › Help & about › Workshop guide | `help_page` | Settings › Help & about › Workshop guide | test_181 `test_every_180_page_reachable` |
The two 1.8.0 container entries that are gone are only groupings: **Battery service › Lock & keys** is now
**Lock & security** (same two pages) and **Firmware › EEPROM & recover** moved its two pages into
**Battery service › Advanced**, as approved in issue #71.

## New in 1.8.1 (nothing replaced)

| New | Where | Backend | Test |
|---|---|---|---|
| Overview dashboard (value cards, status, identification, cells) | Overview › Battery overview | existing SBS reader (`bms_sbs.read_all`), `pack_state`, `chip_identify`, `cell_monitor` | `Gui.test_simulated_read_and_states` |
| Independent lock / security / PF / charge path / communication | Overview, Battery service header, Connection results | `pack_state.PackState` fed by the existing TI status reads | `States.*` |
| Read-only controller identification with evidence and export | Overview › Controller identification | `chip_identify.identify` (no writes) | `Identification.*` |
| Dynamic 1S-32S cell monitor | Overview, Settings › Preferences (simulation preview) | `cell_monitor` | `Cells.*`, `Gui.test_manual_series_and_preview` |
| Connection setup with grouped adapter registry and saved setups | Connection › Connection setup | existing adapter registry and routes | `Gui.test_adapter_order_and_registry`, `Gui.test_saved_setup_and_capabilities` |
| Step 2 "Read & save original data" in cell replacement (7 steps) | Battery service › Cell replacement | `bms_sbs.read_all`, TI status reads, `service_tools.backup` | `test_wizard.test_full_service_on_simulator`, `Gui.test_wizard_has_seven_steps` |
| Controller capability line in Battery service | Battery service header | `bms_core.SVC`, `connection_catalog.capabilities` | `Gui.test_saved_setup_and_capabilities` |
| Firmware Studio landing page | Firmware › Firmware Studio | existing firmware catalogue | screenshots |
| Library updates (check, preview, install, rollback, files, export, import) | Firmware › Library updates | `fw_updates` | `LibraryUpdates.*` |
| Persistent Help button and F1, picture guide links | header, Settings › Help & about | existing workshop guide and chip guide | `Gui.test_saved_setup_and_capabilities` |
| Dark workshop theme (light theme kept as an option) | Settings › Preferences | `theme` | all GUI tests |

## Adapters, profiles, firmware

* Adapter registry (`bms_adapters.ADAPTERS`), every controller profile (75) and every per-controller connection
  route on Windows and Linux are unchanged (`Parity.test_adapters_profiles_routes_and_chips_kept`).
* Standard CP2112 `10C4:EA90`, the non-standard IDs `89C4:001D` and `45EB:1451`, and an exact custom VID:PID are
  unchanged (`Parity.test_cp2112_standard_and_non_standard_ids`).
* All 23 bundled firmware files keep their exact bytes and the 20 catalogue records keep their order and hashes
  (`Parity.test_firmware_files_and_catalog_kept`).
* Listed but not implemented (shown as "Not implemented" and not selectable): J2534 adapters (Tactrix OpenPort 2.0,
  Scanmatik, VXDIAG, Mini VCI), SEGGER J-Link and Atmel-ICE.

## Not verified

No physical adapter, battery or Windows 7 PC was used for 1.8.1. Everything above was checked with the built-in
simulator, unit tests on Python 3.12 (Linux) and a Python 3.8 run of the non-GUI tests.
