# Shubietah Battery BMS Analyzer • Bench guide

© 2026 Shubietah

Open **Battery Info → BMS profiles**. Choose the exact part and revision. Use **Demo** or **Decode hex** before attaching a pack. Values are hexadecimal integers in SafetyStatus, PFStatus, OperationStatus order, most significant digit first. Use four digits each for legacy gauges and eight for the others. For example, an offline BQ4050 capture of `00000000 02000000 00000300` shows an open cell connection flag. This is a synthetic example.

**Identify SBS device** reads a user-programmable DeviceName. Confirm the chip marking separately. A missing response or denied read is inconclusive. No automatic profile selection is performed. Stop polling and scripts before manual reads. Save each report before changing profiles. No live tests were performed during development.

| Exact profile | Data path and scope | Reference |
|---|---|---|
| BQ40Z80 | Four-byte manufacturer blocks, fault decode, conditional device restart | [SLUUBT5C](https://www.ti.com/lit/ug/sluubt5c/sluubt5c.pdf) |
| BQ4050 | Four-byte manufacturer blocks, fault decode, conditional device restart | [SLUUAQ3A](https://www.ti.com/lit/ug/sluuaq3a/sluuaq3a.pdf) |
| BQ28Z610 | Offline register capture only. Use a compatible TI I²C interface for acquisition. | [SLUUA65E](https://www.ti.com/lit/ug/sluua65e/sluua65e.pdf) |
| BQ20Z45 | Direct SBS words, primary PF decoder, raw safety and security bits | [SLUU313A](https://www.ti.com/lit/er/sluu313a/sluu313a.pdf) |
| BQ20Z65-R1 | Same read path, revision-specific primary PF table | [SLUU386](https://www.ti.com/lit/ug/sluu386/sluu386.pdf) |
| BQ20Z75 | Same read path, primary PF table | [SLUU310](https://www.ti.com/lit/ug/sluu310/sluu310.pdf) |
| BQ20Z90-V110 | Same read path, primary PF table | [SLUU264A](https://www.ti.com/lit/er/sluu264a/sluu264a.pdf) |
| BQ30Z554-R1 | Direct four-byte SBS blocks if accessible, raw SEC field | [SLUUA79](https://www.ti.com/lit/ug/sluua79/sluua79.pdf) |
| BQ78350-R1 | Four-byte manufacturer blocks, fault decode, conditional device restart | [SLUUBD3E](https://www.ti.com/lit/ug/sluubd3e/sluubd3e.pdf) |
| BQ30Z55, BQ78350, BQ20Z65, BQ20Z90 without the specified revisions | Basic SBS only | Verify exact firmware |
| BQ8030, BQ8055, BQ9000, RAJ240090/100, other RAJ240 and PIC boards | Basic status, voltage, temperature and cycles only when pack documentation confirms standard SBS at 0x0B | [Renesas hardware reference](https://www.renesas.com/en/document/dst/raj240090-raj240100-datasheet) and pack manual |

CP2112 supports the word and fixed manufacturer-block paths. Variable-length DeviceName and direct blocks require the DIY v3 bridge or experimental Windows TI control. EV2400 requires the 32-bit TI control and a matching Python host. Check results against manufacturer software before relying on them. No live authentication has been added to these profiles. Existing BQ40Z50 credentials and scripts remain under Device Control and Test. Never send a BQ40Z50 command to an unrelated controller.

**Device restart** is experimental and requires an existing authorized session, matching DeviceName, no reported primary safety or PF fault, zero measured current and confirmation. Use an isolated fixture with charger and loads disconnected. The controller may change its output state. A sent request does not confirm completion. Validate fresh readings separately. No automatic retries, history changes or live PF clearing. Use the pack maker’s service procedure for latched faults.

## Makita LXT and adapter updates

1. Disconnect all batteries, close serial tools and disconnect the top adapter in the application. Use a dedicated [OBI-compatible fixture](https://github.com/mnh-jansson/open-battery-information/tree/main/ArduinoOBI) with the correct level and enable circuitry. Never connect pack power to a computer interface.
2. In **Tools → Hardware firmware**, choose **Makita OBI** or **SMBus bridge**. These replace one another. Press **Detect**, then check the exact board, bootloader and port. USB IDs are hints only. Uno means a 16 MHz ATmega328P Uno or compatible Nano, never Uno R4. Legacy Nano selects 57600 baud. Use only the supported ESP32-C3 target for the merged ESP image.
3. Ensure avrdude for AVR or esptool for ESP32-C3 is installed on PATH. The firmware images are bundled. The external flashing utilities are separate. Flashing replaces the adapter firmware. The app checks the pinned SHA-256, runs the flasher and probes for a response. For OBI this reports protocol availability and the responding version. The web release tag is independent of that firmware version. A failure requires inspection before any pack is connected.
4. For OBI use **Battery Info → BMS profiles → Makita LXT** and select the OBI serial port. Read standard LXT telemetry at 9600 baud. The charge count is an estimate. F0513, XGT, lock changes, LED control and error reset are outside this reader. For SMBus choose **diy** at the top and connect at the prompted port. The bundled SMBus image is for Uno/Nano only. CP2112 and TI adapters are outside this updater.

OBI images are byte-identical copies of [web v1.1.0](https://github.com/OpenBatteryInformation/openbatteryinformation.github.io/tree/v1.1.0/firmware) uno.hex and esp32.bin. See [firmware notice](../firmware/dist/OBI-LICENSE.txt). No web application code is included.

## Custom 4S–23S packs

Import UTF-8 CSV with header `cell,mV` and one integer group voltage per row. For example

```csv
cell,mV
1,3650
2,3652
3,3640
4,3654
```

The result shows the sum, lowest and highest groups, and 14 mV spread. Verify series count, chemistry and measurement accuracy separately. Live scooter and general BMS configuration require a documented protocol and model.

## Offline checks

Run each from the repository root.

```
python -I tests/test_bms.py
python -I tests/test_diagnostics.py
python -I tests/test_profiles.py
```
