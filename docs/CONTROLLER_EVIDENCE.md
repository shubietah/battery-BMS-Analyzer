# Controller evidence for 1.4.0

The following comparison records the 1.3.0 baseline. The Workshop now displays separate references. A documented recovery function is not evidence of permission or physical support on a particular board.

## All 19 visible dropdown rows

| Row | Current label, abbreviated | Finding and recommended treatment |
|---|---|---|
| 1 | TI BQ40Z50 family including variants | Existing workflow. Preserve it. List exact validated revisions. The desktop service table has a distinct BQ40Z60 definition. BQ40Z55 is not individually defined there. Do not infer compatibility from the family label. |
| 2 | Other TI BQ40Z50 family | Existing technician-key option. A known key does not establish a matching command set. |
| 3 | TI BQ28Z620-R1 | [SLUUCO9B §14.2.20](https://www.ti.com/lit/ug/sluuco9b/sluuco9b.pdf) documents PF data reset. OperationStatus describes security bits in two different positions. Keep writes blocked pending revision-specific confirmation. |
| 4 | TI BQ3060 | Correct the app note. [SLUU319B §A.1.2.10](https://www.ti.com/lit/ug/sluu319b/sluu319b.pdf) documents a dedicated PFKey operation. This is distinct from a generic device restart. Access, exact firmware and technician authorization remain prerequisites. |
| 5 | Legacy TI BQ20Z90/95, 40/45, 6x | [90/95](https://www.ti.com/lit/er/sluu264a/sluu264a.pdf), [40/45](https://www.ti.com/lit/er/sluu313a/sluu313a.pdf) and [60-R1/65-R1](https://www.ti.com/lit/ug/sluu386/sluu386.pdf) have documented PFKey mechanisms. Separate exact versions and preserve existing read-only diagnostics. |
| 6 | Sanyo BQ8030/8055/9000 | Already in standard SBS profiles for confirmed compatible packs. OEM-specific recovery unverified. Record pack part, label, board, firmware and DeviceName separately. Do not conflate BQ8050 and BQ8055. |
| 7 | Renesas RAJ240090/100 | Standard SBS where supported. [Renesas development kit](https://www.renesas.com/en/document/qsg/raj240090100-evaluation-kit-quick-start-guide) does not establish a universal field PF clear. Remove ambiguous flash reset hints from service descriptions. |
| 8 | Daly / JBD / JK | Split into three protocol families. Local prototype status and alarm decoders only. No common TI-style unlock or PF procedure verified. EV Workshop remains hidden by default in 1.3.0. |
| 9 | Milwaukee M18 | [M18 indicators](https://documents.milwaukeetool.com/58-14-0187d2.pdf) and [community health export](https://github.com/mnh-jansson/m18-protocol) support guided diagnosis or report import. No verified manufacturer PF write. |
| 10 | DeWalt / Bosch / Ryobi / other | Separate by charger and pack model. Reference [DeWalt](https://support.dewalt.com/hc/en-us/article_attachments/360012856677), [Bosch](https://www.bosch-professional.com/binary/manualsmedia/o590362v21_160992AC22_202509.pdf) and [Ryobi P118 manual mirror](https://manuals.plus/m/848b3809399503c0cb9808a3139a4b22a661a0e348d2cfe21adeff98cb0f8a6f). LED patterns are model-specific. No universal reset established. |
| 11 | TI BQ4050 | Existing desktop path. Retain. |
| 12 | TI BQ40Z80 | Existing desktop path. Retain. |
| 13 | TI BQ78350-R1 | Existing desktop path. Keep revision explicit. |
| 14 | TI BQ40Z60 | Existing dedicated desktop path. The current source flags status bit assumptions. Verify on hardware before claiming validation. |
| 15 | TI BQ30Z554-R1 | Existing authorized key workflow. Keep separate from BQ30Z55. |
| 16 | TI BQ28Z610 | Existing I²C path. Distinguish R1 in the compatibility matrix. |
| 17 | TI BQ78Z100 | Existing I²C path. Retain its distinct security mapping. |
| 18 | Makita LXT | Existing OBI workflow. Do not count it as new or extend it to XGT by assumption. |
| 19 | Dyson V6/V7/V8 | Existing external programmer and file workflow. Match the board revision. This is not a manufacturer-verified universal repair. |

## Missing named profiles with manufacturer evidence

| Candidate | Evidence | Decision |
|---|---|---|
| BQ20Z70 and BQ20Z75 | [SLUU265A](https://www.ti.com/lit/er/sluu265a/sluu265a.pdf) | PFKey documented. BQ20Z75 already has desktop legacy diagnostics, but neither has a dedicated service option in the screenshot. |
| BQ20Z80 V110 | [SLUU276](https://www.ti.com/lit/er/sluu276/sluu276.pdf) | PFKey documented. Create a distinct revision profile. |
| BQ41Z50 | [SLUUCP8B §17.1.25](https://www.ti.com/lit/ug/sluucp8b/sluucp8b.pdf) | PF data reset documented. Independent controller profile needed. |
| BQ28Z610-R1 | [SLUUC81 §12.2.20](https://www.ti.com/lit/ug/sluuc81/sluuc81.pdf) | Separate revision verification from the existing BQ28Z610 entry. |
| BQ76942 and BQ76952 | [SLUUBY1B](https://www.ti.com/lit/ug/sluuby1b/sluuby1b.pdf), [SLUUBY2B](https://www.ti.com/lit/ug/sluuby2b/sluuby2b.pdf) | Separate monitor/protector category. The old PF_RESET operation is obsolete. Persistent protection configuration matters. No generic reset button. |

| Variant | Measurements decoded in synthetic fixture | Reference |
|---|---|---|
| JBD / Xiaoxiang | 14.790 V, 2.50 A discharge, 62% SOC, 25 °C, 15 cycles, capacity fields, balance and MOS bits, cell-high flag | [JBD protocol mirror](https://wiki.jmehan.com/download/attachments/59114595/JBD%20Protocol%20English%20version.pdf) |
| Daly A5 host 40 | 14.800 V, 2.50 A discharge, 62% SOC, 24–25 °C, cell-high level 1 flag | [Daly reference implementation](https://github.com/dreadnought/python-daly-bms), [ESPHome](https://api-docs.esphome.io/daly__bms_8cpp_source) |
| JK PB Modbus variant | 14.791 V, 2.50 A discharge, 62% SOC, 24–25 °C, balancing state and sense-resistance flag | [JK PB example](https://github.com/syssi/esphome-jk-bms/blob/main/esp32-jk-pb-modbus-example.yaml) |

