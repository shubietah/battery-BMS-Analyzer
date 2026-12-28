# Vacuum & other packs

Diagnostics → **Vacuum & other packs** reads battery packs that do not use the laptop SMBus: vacuum cleaners,
scooters, cordless tools, an e-bike pack and common smart BMS boards. It is part of issues #56 and #57.

1. Choose the type and the model. The coloured line says how far that model has been proven.
2. Read **Help & wiring**. It lists the safety notes, the connector, the adapter and the sources.
3. **Example** shows a stored recording. **Open recording** decodes your own file.
4. **Listen only** receives. **Read** sends the fixed read requests of that protocol and nothing else.
5. **Save recording** keeps the raw data, **Save report** the values.

A value that the pack does not send is not shown. Nothing is estimated.

## What the status means

| Status | Meaning |
|---|---|
| Research only | No usable public protocol. All live functions are disabled. |
| Simulated (decoder tested) | The decoder passes tests with a public recording or, where stated, with frames we built from the documentation. We have not connected a real pack. |
| Read-verified | Reading was confirmed on a real pack. **No model has this status yet.** |
| Recovery-verified | Recovery was confirmed on an exact hardware revision. **No model has this status.** |

## Coverage

Sources were read on 27 December 2026 at the commits linked below.

| Model | Type | Status | Evidence | Modes | Line | Sources |
|---|---|---|---|---|---|---|
| Xiaomi G11 | Vacuum cleaner | Decoder tested, not hardware-verified | real capture | listen | 9600 8N1 | [sezgynus/g11-battery-protocol-emulation](https://github.com/sezgynus/g11-battery-protocol-emulation/tree/9576de30b8c4459ff4f387a6ab4f1a49ca02849f) |
| Xiaomi G9 / G10 / K10 | Vacuum cleaner | Research only | none | - | - | none found |
| iRobot Roomba 500 / 600, Create 2 | Vacuum robot | Decoder tested, not hardware-verified | synthetic | read | 115200 8N1, 5 V TTL | [iRobot Create 2 Open Interface spec](https://cdn.hackaday.io/files/1835247851890816/2021-04-13_iRobot_Roomba_600_Open_Interface_Spec-3.pdf) |
| Dreame V9 / V10 / V11 / V12 / V16, T10 / T20 / T30 | Vacuum cleaner | Research only | none | - | - | no protocol found; [V9 lock report](https://www.bilibili.com/video/BV193411k7p2/) |
| Tineco Pure One, Floor One, iFloor | Vacuum / floor washer | Research only | none | - | - | no protocol found; [6S 21700 pack](https://post.smzdm.com/p/a94ek07e/) |
| Roborock H6 / H7 | Vacuum cleaner | Research only | none | - | - | none found |
| Roborock robot pack BRR-2P4S-5200S | Vacuum robot | Research only (analog board) | none | - | - | [S-8254A teardown](https://egirland.blogspot.com/2025/03/an-experience-with-xiaomi-mi-robot.html), [2P4S](https://www.mydigit.cn/thread-417301-1-1.html) |
| Shark ION robot RVBAT850 | Vacuum robot | Research only (two-wire pack) | none | - | - | [part page](https://www.sharkninja.com/shark-ion-robot-replacement-li-ion-battery/RVBAT850.html) |
| Shark IONFlex / Rocket / Stratos sticks | Vacuum cleaner | Research only | none | - | - | none found |
| Ecovacs, Eufy, Bissell, Samsung Jet, LG CordZero | Vacuum cleaner | Planned (research only) | none | - | - | none found |
| Xiaomi M365 | Scooter | Decoder tested, not hardware-verified | real capture | read, listen | 115200 8N1 | [CamiAlfa/M365-BLE-PROTOCOL](https://github.com/CamiAlfa/M365-BLE-PROTOCOL/tree/ade00c311a29bd70342a5f8325c59e67f8457e73), [etransport/ninebot-docs/wiki/M365BMS](https://github.com/etransport/ninebot-docs/wiki/M365BMS), [BotoX/xiaomi-m365-compatible-bms](https://github.com/BotoX/xiaomi-m365-compatible-bms/tree/90cac0a23f2b86faf17975fcdb8ace3a44f31b28) |
| Ninebot ES1 / ES2 / ES4 | Scooter | Decoder tested, not hardware-verified | synthetic | read, listen | 115200 8N1 | [etransport/ninebot-docs/wiki/ES2BMS](https://github.com/etransport/ninebot-docs/wiki/ES2BMS), [etransport/py9b](https://github.com/etransport/py9b/tree/7e454d761823820063b8333db704a3ded25132d2) |
| Segway-Ninebot Max G30 / G30P | Scooter | Decoder tested, not hardware-verified | synthetic | read, listen | 115200 8N1 | [T4YR0/voltworx](https://github.com/T4YR0/voltworx/tree/ef67313030b115499fd34be52bf7e7f459580150), [ES2BMS](https://github.com/etransport/ninebot-docs/wiki/ES2BMS) |
| Xiaomi M365 Pro / 1S / Pro 2 / Mi 3 / Mi 4 | Scooter | Research only (try the M365 model) | none | - | - | no per-model source |
| Kugoo, Dualtron, Inokim, Vsett, Zero | Scooter | Research only (use Smart BMS or the analog check) | none | - | - | none |
| Metabo CAS 18 V | Power tool | Decoder tested, not hardware-verified | synthetic | read, listen | 2400 8N1 | [daKrueml/metabo-cas-battery-diagnostic](https://github.com/daKrueml/metabo-cas-battery-diagnostic/tree/e3f35bbfd90cfb3124c789446c834f79e6b919a6beb2a7230a6c7e990756dfde) |
| Makita XGT 40V max | Power tool | Decoder tested, not hardware-verified | real capture | read, listen | 9600 8E1 | [Malvineous/makita-xgt-serial](https://github.com/Malvineous/makita-xgt-serial/tree/8060bf343193eb2782c6852038d756bb5b4005c7), [Belik1982/esp32-makita-xgt-bms-reader](https://github.com/Belik1982/esp32-makita-xgt-bms-reader/tree/2bc7dfc6fdd92039d6dfd37fbe1384af87cc1f50), [twaymouth/XGT-Tester](https://github.com/twaymouth/XGT-Tester/tree/85557401a2c91526254dff0b3a599dc9ba3f9495) |
| Milwaukee M18 | Power tool | Research only | none | - | - | [mnh-jansson/m18-protocol](https://github.com/mnh-jansson/m18-protocol/tree/94ee62ed87a6bdde49595a9cc6092c3305b5cc6f) |
| Bosch 18 V / DeWalt / Hilti / Ryobi | Power tool | Research only | none | - | - | none found |
| Bosch PowerPack (BES2) | E-bike | Decoder tested, not hardware-verified | real capture | listen | 500000 bit/s CAN | [br-g/bosch-powerpack-diag](https://github.com/br-g/bosch-powerpack-diag/tree/a1e38b72278f1d0322f578f81042ecdef60ee3e2) |
| JK BMS (GPS / UART-TTL port) | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 115200 8N1 | [syssi/esphome-jk-bms](https://github.com/syssi/esphome-jk-bms/tree/aeb83c249c54bd10434fc01a78d9753d385c9d04) |
| ANT BMS, older protocol | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 19200 8N1 | [syssi/esphome-ant-bms](https://github.com/syssi/esphome-ant-bms/tree/f524d91756c7f981d133f6f83763c2fb7f367c2f) |
| ANT BMS, 2021 and newer | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 19200 8N1 | [syssi/esphome-ant-bms](https://github.com/syssi/esphome-ant-bms/tree/f524d91756c7f981d133f6f83763c2fb7f367c2f) |
| Seplos V2 | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 19200 8N1 | [Zektopic/Inverter-BMS-Decoded](https://github.com/Zektopic/Inverter-BMS-Decoded/tree/51d45a23edb37e29140e9fae389a136aa0118df0), [syssi/esphome-seplos-bms](https://github.com/syssi/esphome-seplos-bms/tree/51e0aeddabb0a5d64c7a71f6b934e3baf4550740) |
| PACE BMS, protocol 2.5 | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 9600 8N1 | [syssi/esphome-pace-bms](https://github.com/syssi/esphome-pace-bms/tree/8943d4966a2e8e0ea9819ec3009713121f59f9be), [Zektopic/Inverter-BMS-Decoded](https://github.com/Zektopic/Inverter-BMS-Decoded/tree/51d45a23edb37e29140e9fae389a136aa0118df0) |
| JBD / Xiaoxiang | Smart BMS | Decoder tested, not hardware-verified | real capture | read, listen | 9600 8N1 | [schroeder-robert/re-jbd-bms](https://github.com/schroeder-robert/re-jbd-bms/tree/e68db854b4c74de1101b61c6c140520bb795f79a), [syssi/esphome-jbd-bms](https://github.com/syssi/esphome-jbd-bms/tree/69ff6efa830e0ec1f9acbcb6c8d8e4f2ae31a704) |
| Daly (UART / RS485) | Smart BMS | Decoder tested, not hardware-verified | synthetic | read, listen | 9600 8N1 | [maland16/daly-bms-uart](https://github.com/maland16/daly-bms-uart/tree/a6633609dbd191abfead1d40871feb1576036ac9) |

Makita LXT, Dyson, laptop packs, JK PB and generic Modbus packs stay on their existing pages.

## Findings from the source audit

- **Xiaomi G11:** all 6,555 frames of the public recording pass the checksum with the layout used here. The load frame
  is 11 bytes, although the project's table lists 13. The status byte is 0x43 with the charger and 0x44 without it.
  The constant 0x64 next to the charge value is not labelled, because its meaning is unknown. The protocol has no
  cell voltages, temperature, cycles or error codes.
- **Xiaomi G9, G10, K10, Dreame, Roborock sticks, Shark sticks, Tineco, Ecovacs, Eufy, Bissell, Samsung, LG, DeWalt,
  Hilti, Ryobi, Bosch 18 V:** no public protocol or capture was found in English or Chinese sources (December 2026).
  Record the data line with AI-Logic-Analyzer and open it here (see below).
- **Roborock robot pack and Shark RVBAT850:** two-wire packs with an analog protection board. There is no data line;
  use Bench testing → Pack bench tools → Analog board check.
- **iRobot Roomba:** the robot, not the pack, reports the battery through its documented Open Interface. The app sends
  only Start (Passive mode), a stream request for packets 21-26 and Pause stream.
- **Ninebot Max G30:** same register map as the ES boards (cells 0x40-0x49, live block 0x31-0x35, health 0x3B). The
  wired pin order of the BMS lead is not verified.
- **Milwaukee M18:** a read project exists without a licence, so only the link is kept.
- **Makita XGT:** community projects describe a lockout reset. It is not included, because nobody has validated it for
  this app and a lockout usually has a real cause.
- **Bosch PowerPack:** history and cycle count sit behind manufacturer authentication. The app does not try to pass it.

## Reset and recovery

Disabled for every model on this page. A profile can only offer recovery after a test on the exact board revision, with
readings before and after. The profile loader refuses a file that claims otherwise, and this page contains no reset,
unlock, MOSFET, calibration or firmware command. Simulation is not proof of recovery.

## Logic analyser captures (AI-Logic-Analyzer)

**Open logic capture…** reads a `.sr` file (sigrok session, saved by AI-Logic-Analyzer / Shubietah Logic Studio,
PulseView and its Pico 2 bridge) or a `.lac` file (LogicAnalyzer V6). Pick the channel, then:

- **Serial (UART):** speed (or **Guess**), parity and an inverted-line option for packs whose data line idles low.
  Bytes are grouped where the line goes quiet and fed to the selected model's decoder. Research-only models keep the
  raw bytes so they can be saved as a recording.
- **I2C / SMBus:** clock and data channels. Every transfer is listed, and SMBus reads at 0x0B are named with the SBS
  register list.

Burst `.lac` captures are refused (they have gaps). Nothing is sent to a pack.

## Recording format

Plain text, so other tools (for example a logic analyser app) can write it:

```
# SBMS capture 1
# codec: xiaomi-g11
@0.120 < FC 45 41 44 64 64 00 92 01 FB
```

`>` is data to the pack, `<` is data from the pack, no arrow means unknown. `@` is seconds and optional. CAN lines look
like `< 203#001A3CDA64000000`. Plain hex text, candump logs and CSV files with a `data`, `data_hex`, `hex` or `value`
column also open.

## Adding a model

Useful reports contain the exact model, the PCB number, clear photos of both board sides, the connector pinout measured
by you, the adapter used and a saved recording. Do not post manufacturer firmware or serial numbers.

Code: `pack_frames.py` (frames, values), `pack_decoders.py` (protocols), `pack_transport.py` (recordings and links),
`pack_catalog.py` with `data/pack_profiles.json` (models), `pack_link_ui.py` (page), `tests/test_pack_links.py`.

## Third-party material

The decoders are our own code, written from the documents and recordings above. The files in `data/pack_captures` name
their source and licence in the header. Notices for the MIT material:

- Copyright (c) 2026 Sezgin AÇIKGÖZ (Xiaomi G11 recording and photo)
- Copyright (c) 2024 Manupa Wickramasinghe (Seplos frames)
- Copyright (c) 2026 Robert Schröder (JBD frames)
- Copyright (c) 2026 Bruno Godefroy (Bosch CAN recording)

The MIT text is in [LICENSE-XIAOMI-G11.txt](visual-help/LICENSE-XIAOMI-G11.txt) and applies to each with its own
copyright line. JK, ANT and PACE frames come from the syssi ESPHome projects under the
[Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0); they were converted to the recording format.
Projects without a licence, or under the GPL or LGPL, were used for facts and short protocol excerpts only.
