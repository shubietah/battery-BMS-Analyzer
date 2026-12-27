# Offline visual help assets

This folder contains offline reference images shown in the Chip & Adapter Guide.

## Assets and attribution

- `dyson-v8-sv25-pcb.jpg` — reference photograph from [ottelo9/Dyson-BMS-V6V7V8](https://github.com/ottelo9/Dyson-BMS-V6V7V8), `hardware-info/images/V8 SV25 - PCB 233725.jpg`.
- `dyson-pickit-wiring.jpg` — PICkit wiring reference from the same project, `hardware-info/images/PICkit Wiring Diagram_crop.jpg`.
- `dyson-v11-swd-header-pinout.png` — V11/V15 SWD header pinout reference from [vladislav1983/V11_Dyson_BMS](https://github.com/vladislav1983/V11_Dyson_BMS), `doc/flashing-header-pinout.png`.
- `xiaomi-g11-battery-connector.png` — labelled Xiaomi G11 battery connector, cropped and resized from `ASSETS/battery_connector_labeled.jpg` in [sezgynus/g11-battery-protocol-emulation](https://github.com/sezgynus/g11-battery-protocol-emulation), MIT (`LICENSE-XIAOMI-G11.txt`).

The Dyson V6/V7/V8 project is distributed under GPL-3.0; the V11/V15 project provides its own open-source license in its repository. Preserve upstream attribution and license terms when redistributing these images. See the source repositories for full notices.

## Safety and compatibility

These are visual references, not universal pinout specifications. The V8 SV25 photo depicts PCB 233725 only. The V11/V15 header image applies only to boards confirmed to match the source project's MCU and BMS frontend. Always verify the exact battery model, PCB number, MCU, board revision, connector orientation, target voltage and programmer documentation. Never infer a pin location from a similar-looking board.

The guide is read-only and sends no hardware commands.