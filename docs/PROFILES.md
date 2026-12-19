# Shubietah Battery BMS Analyzer • Bench guide

© 2026 Shubietah

Choose the exact part and revision in **Controller** above the tabs. Battery Info, Device Control and Reset share this choice. Open **BMS profiles** for details. Compare consecutive successful captures from the same source on the same pack. Switching profiles clears comparisons and session key fields. Use **Demo** or **Decode hex** before attaching a pack. Values are hexadecimal integers in SafetyStatus, PFStatus, OperationStatus order, most significant digit first. Use four digits each for legacy gauges and eight for the others. For example, an offline BQ4050 capture of `00000000 02000000 00000300` shows an open cell connection flag. This is a synthetic example.

**Identify SBS device** reads a user-programmable DeviceName. Confirm the chip marking separately. A missing response or denied read is inconclusive. A matching name can suggest a profile. Switching requires confirmation. Stop polling and scripts before manual reads. Save each report before changing profiles. No live tests were performed during development.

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
3. Ensure avrdude for AVR or esptool for ESP32-C3 is installed on PATH. The firmware images are bundled. The portable Windows release includes both flashing tools. Linux and source builds require them separately. Flashing replaces the adapter firmware. The app checks the pinned SHA-256, runs the flasher and probes for a response. For OBI this reports protocol availability and the responding version. The web release tag is independent of that firmware version. A failure requires inspection before any pack is connected.
4. For OBI choose **Makita LXT** above the tabs, open **BMS profiles** and select the OBI serial port. **Read LXT** keeps asking the pack until it answers, then beeps once, stops and shows standard LXT telemetry at 9600 baud. Press Stop to cancel. The charge count is an estimate. F0513, XGT, lock changes, LED control and error reset are outside this reader. For SMBus choose **diy** at the top and connect at the prompted port. Portable releases include Uno/Nano and native USB ESP32-C3 (4 MB flash) SMBus images. Check the target and disconnect the battery. The merged C3 image replaces the bootloader and partition table. CP2112 and TI adapters are outside this updater.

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

## Desktop 1.1.0 additions

**Connection help** — Help → Hardware drivers includes USB inventory, Windows driver setup shortcuts, Linux permissions and vendor pages. Help → Wiring contains offline maps. Laptop connectors displays unverified community records in numerical or reversed order. Use the exact service reference to confirm orientation. The CP2112 uses standard HID. A Windows TI session requires compatible BQ80xRW components. No vendor driver is installed by this app.

**Access and PF** — BQ40Z80, BQ4050, BQ78350-R1 and the four legacy BQ20Z profiles can query security state. Resealing requires an already open authorized session, a successful exact DeviceName match, and read-back. Only block-capable adapters can check names. Use manufacturer authentication for new profiles. BQ30Z554-R1 displays raw SEC. The added BQ2083/84/85, BQ208X, BQ20869, BQ80201, M37512, MAX1781, R2J240 and SN8030 labels only offer basic SBS reads when documented for the pack. No credentials ship with those labels. A missing or inaccessible register is unknown. Live PF clearing is not available.

**Isolated memory** — Tools → EEPROM opens a dedicated CP2112 after the battery session closes. Follow the exact chip data sheet. Confirm the supply, ground, address pins, logic levels, pull-ups, pointer width and hardware write protection before reads. A wrong pointer width can corrupt unprotected memory. The supported standard 24C layouts are 01 and 02 with one pointer byte, 04/08/16 with bank bits in the slave address, and 32/64/128/256/512 with two pointer bytes. Nonstandard variants are not covered. Each read uses 32-byte chunks and must match across two passes. Blank and mirrored data are flagged. An exact-size file from an external programmer can be opened for the other parts. Only write a detached compatible chip on a dedicated fixture. Programming requires an imported raw BIN, a new backup filename and explicit confirmation. A verified backup precedes any changes. An interrupted write may leave partial data. There is no automatic retry or rollback.

**Data and calibration** — Tools → Bench reads only three documented design fields on BQ4050 and BQ78350-R1 via CP2112 in an existing authorized session. The editor takes the verified file offset of those same six little-endian bytes. It saves a new draft without recalculating proprietary checksums. No data-flash programming. Raw DFI images have no universal chip signature. Verify the export layout and keep the original. Board offset is the measured current with zero external load. Calibration comparisons use signed mA and mV. No coefficients are written.

**SMB text** — UTF-8 files can contain up to 64 lines such as `READ_WORD 0x09` with optional # comments. Only SBS read commands 0x08–0x1C are accepted. The entire list is parsed before any communication. This is a local format. No claim of compatibility with arbitrary proprietary scripts.

**Reference only** — The chemistry lookup contains 20 TI examples. Some model names have multiple IDs. Do not program a match based on the name. USB-to-GPIO enumerates possible HID devices only. For transactions use the vendor tool.

### Technical references

* [Silicon Labs AN495, CP2112 HID specification](https://www.silabs.com/documents/public/application-notes/an495-cp2112-interface-specification.pdf)
* [Microchip 24LC04B example](https://ww1.microchip.com/downloads/en/DeviceDoc/21708c.pdf)
* [TI DFI and ROM formats, SLUA355B](https://www.ti.com/lit/an/slua355b/slua355b.pdf)
* [TI bqStudio chemistry examples](https://www.ti.com/content/dam/videos/external-videos/en-us/7/3816841626001/6203069508001.mp4/subassets/introduction_to_bqstudio_and_ti_tool_chain_for_gauge_evaluation_final.pdf)
* [Arduino AVRDUDE source](https://github.com/arduino/avrdude) and [esptool source](https://github.com/espressif/esptool/tree/v4.8.1)


### Wiring references

* [TI EV2400](https://www.ti.com/lit/ug/sluu446d/sluu446d.pdf) and [EV2300](https://www.ti.com/lit/ug/sluu159e/sluu159e.pdf)
* [USB-ISS](https://www.robot-electronics.co.uk/files/usb-iss-documentation.pdf) and [CP2112](https://www.silabs.com/documents/public/data-sheets/cp2112-datasheet.pdf)
* [OBI hardware and circuit](https://openbatteryinformation.github.io/setup.html) and [ESP32-C3 native USB](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-guides/usb-serial-jtag-console.html)
* Laptop database sources are recorded in data/pinouts.txt. Entries are unverified. Dell 9T119 has conflicting community records.

### Laptop connector sources added in 1.1.3

Use Help → Laptop connectors and filter by brand, part or model. These are partial reference maps. Symbols describe signals in source numbering order. They do not establish viewing direction or compatibility. Unlisted positions remain unknown. Control contacts in the Creeson table were omitted because its notation differs from this app. Conflicting PA3534U mappings were excluded. Review Dell 9T119 and TC030 against the exact pack revision.

* [Creeson connector reference](https://www.laptopu.ro/wp-content/uploads/wpforo/default_attachments/1612006850-laptopS-PINOUT.pdf)
* [PackProbe contributor reports](https://powercartel.com/projects/packprobe/battery-connection/)
* [HP BK03XL correction](https://www.laptopu.ro/community/pinouts-for-hp-batteries/hp-laptop-battery-bk03xl-battery-pack-hstnn-ub7g-916811-855-battery-pinout-correction/)
* [Clevo P650BAT-4](https://www.laptopu.ro/community/laptop-battery-chip-reset-and-repair/clevo-battery-p650bat-4-pinout-needed-to-connect-to-nlba/)
* [Apple A1493](https://www.laptopu.ro/community/pinouts-for-apple-batteries/pinout-request-for-a1493-battery/)
