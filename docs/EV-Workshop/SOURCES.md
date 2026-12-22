# Evidence and coverage register

[Workshop](README.md) · [Searchable model data](../../data/ev_models.csv)

## What the catalog represents

The initial index contains **2,467 entries**. They are model/year/source combinations, with overlap across sources. It is not a list of 2,467 fully supported vehicles. Catalog selection never loads a command set. The US data does not represent every global market. Select the correct variant manually for imports.

| Source field | Entries | Origin and selection |
|---|---:|---|
| DOE | 957 | [2019 public FuelEconomy data snapshot](https://github.com/rfordatascience/tidytuesday/tree/master/data/2019/2019-10-15) in big_epa_cars.csv. Filter atvType EV, Hybrid and Plug-in Hybrid. [DOE data definitions](https://www.fueleconomy.gov/feg/ws/). |
| EPA | 1,225 | [US EPA Test Car List](https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy), MY 2019–2027. Filter Test Fuel Type Description = Electricity. Electric test can include plug-in hybrid operation. Tests do not imply commercial availability. |
| Trends | 239 | [EPA MY2024 technology CSV](https://www.epa.gov/system/files/other-files/2026-05/model-year-2024-fuel-economy-and-technology-data.csv), HYBRID_YN = Y. Hybrid includes different electrification levels. Confirm HEV/PHEV or mild hybrid separately. |
| Search aid | 46 | Manually entered regional model names and aliases without year or validated BMS information. Confirm market and type against the actual vehicle. |

Normalize make case and whitespace, retain model text, deduplicate identical year/make/model/type/source tuples. Normalize known aliases (including MBX, MTX, Tesla and Polestar labels), correct identifiable Lucid Air make errors and omit ambiguous EPA placeholder rows. Retain model variations in the sources. The index does not contain VIN data, wiring diagrams, repair permissions or authentication material.

### Original EPA test sheets
- https://www.epa.gov/system/files/documents/2026-11/27-testcar-2026-11-24.xlsx
- https://www.epa.gov/system/files/documents/2026-11/26-testcar-2026-11-24.xlsx
- https://www.epa.gov/system/files/documents/2026-01/25-testcar-2026-01-21.xlsx
- https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx
- https://www.epa.gov/system/files/documents/2024-05/23-testcar-2024-05-17_0.xlsx
- https://www.epa.gov/system/files/documents/2023-06/22-testcar-2023-06-13.xlsx
- https://www.epa.gov/system/files/documents/2022-04/21-tstcar-2022-04-15.xlsx
- https://www.epa.gov/sites/default/files/2021-03/20tstcar-2021-03-02.xlsx
- https://www.epa.gov/sites/default/files/2020-10/19tstcar-2020-10-02.xlsx

## Manufacturer and safety material

- [UK HSE • electric and hybrid vehicles](https://www.hse.gov.uk/mvr/topics/electric-hybrid.htm) — competency, stored energy, secure isolation and verification.
- [UK Department for Transport • e-scooter battery safety](https://www.gov.uk/government/publications/battery-safety-for-e-scooter-users/battery-safety-for-e-scooter-users) — damage, warning signs and safe use.
- [Volkswagen bulletin 93-23-01 / 2069601](https://static.nhtsa.gov/odi/tsbs/2023/MC-10232177-0001.pdf) — pp. 3–4, balancing equipment, baseline logs, service configuration and guided fault finding.
- [Nissan LEAF replacement HV battery bulletin](https://static.nhtsa.gov/odi/tsbs/2017/MC-10109241-9999.pdf) — 2011–2015 applicability, registration and controller-data warning. Confirm current supersession before service.
- [Toyota T-SB-0062-20](https://static.nhtsa.gov/odi/tsbs/2020/MC-10183185-9999.pdf) — HV battery cooling intake contamination on specified hybrid models.
- [Tesla Service Mode guide](https://service.tesla.com/docs/Public/ServiceMode/service_mode_user_guide.pdf) — OEM interface reference. Vehicle-specific service access remains external.

## Protocol and integration references

- [JBD implementation reference](https://github.com/syssi/esphome-jbd-bms/blob/main/components/jbd_bms/jbd_bms.cpp) — cell command, framing, checksum and variant context.
- [ESPHome Daly decoder](https://api-docs.esphome.io/daly__bms_8cpp_source) — A5 framing, response address, sequence and data units.
- [Modbus specifications](https://www.modbus.org/modbus-specifications) — application protocol FC04 and serial RTU framing. A vendor register map is still required.
- [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html) — timeouts, port selection and control lines.
- [SAE J2534-1](https://www.sae.org/standards/content/j2534-1_202202/) — pass-through API reference. Check adapter vendor documentation and supported driver version.
- [Bosch secure gateway overview](https://www.boschdiagnostics.com/ads-software/secure-gateway) — example of OEM access requirements.

## Research leads only

[BYD community PID list](https://github.com/loryanstrant/BYD-PID-list), [Hyundai/Kia community definitions](https://github.com/JejuSoul/OBD-PIDs-for-HKMC-EVs) and [OBD2MQTT](https://github.com/EIBHomeControl/obd2mqtt) are candidates for comparison with independent traces. They do not authorize service, demonstrate coverage across years, or supply validated profiles in this build. Check redistribution rights before importing definitions. Use current manufacturer repair information for the exact pack.
