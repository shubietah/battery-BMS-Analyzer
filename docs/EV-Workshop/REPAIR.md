# Cell, module and BMS service decision guide

[Workshop](README.md) · [Reference documents](SOURCES.md)

## Can I replace a cell or module?

Only the exact manufacturer's service procedure establishes the permitted replaceable unit. It may be a cell, welded assembly, module, controller or entire sealed pack. An indicated group may contain multiple parallel cells. A voltage channel alone cannot identify an individual failed parallel cell. The workshop never assumes one group is one replaceable part.

**Stop conditions.** Heat, rapid temperature change, smoke, hissing, swelling, leakage, impact, flooding, isolation, interlock or crash faults require the applicable emergency or qualified service process. Do not charge, load, open or reset a suspect pack to obtain more data. Vehicle shutdown does not de-energize the cells inside a pack. An HV-qualified technician must follow OEM isolation, prevention of reconnection, verification and work-area requirements. Small mobility packs also pose serious short-circuit and fire risks.

## 1. Preserve evidence before repair

Record vehicle, market, year, pack label, service part number, chemistry, topology, BMS hardware, firmware and current configuration reference. Capture the original diagnostic scan, freeze frame, measured blocks and module IDs with an approved tool. Keep the original files. Record the application, conditions, time, channel order, instrumentation and measurement uncertainty. Document missing data explicitly. Do not clear faults before the evidence is preserved.

## 2. Diagnose the observation

| Observation | Alternative explanations | Evidence to compare |
|---|---|---|
| One group low at rest | Charge imbalance, sensing bias, self-discharge, capacity loss | Repeated rested captures under the same conditions, sensing DTCs and mapped channel identity |
| One channel drops farther under load | Cell impedance, joint or busbar resistance, sample skew | Same current step and delay, neighbor behavior, temperature and manufacturer test results |
| Adjacent groups move in opposite directions | Shared sense connection or mapping error | Monitor IC diagnostics and approved wiring diagram before suspecting both modules |
| Several consecutive unavailable groups | Missing monitor board, communication failure or incomplete frame | Module counts, status flags, communication DTCs, source completeness |
| One hot region | Sensor error, local resistance, airflow or coolant problem | Compare nearby probes and cooling system feedback. Escalate active overheating immediately. |
| All groups sag together | Operating temperature, SOC, high load, widespread aging | Logged current, timing, pack history and approved capacity test |
| SOC jumps after service | Wrong capacity model, sensor offset, calibration or interrupted learning | Part numbers, BMS version, current-sensor diagnostics and OEM commissioning report |
| No charge or no drive | Charger, DC/DC, 12 V supply, HV interlock, isolation, contactor or thermal inhibition | Cross-module fault timeline and OEM test plan. Do not force an enable. |
| Hybrid poor assist or fan running | Restricted cooling, NiMH block variation, inverter or engine-related limits | Hybrid ECU and battery controller data, fan command and response, block definitions |
| E-bike or scooter cuts out | Connector, controller, charger compatibility, overcurrent or protection event | Pack specification, original charger and controller codes. Do not alter cutoff limits. |

In paired mode the screen uses sag = rest mV − loaded mV. Apparent resistance in mΩ equals sag divided by current change in A. Negative sag produces no resistance estimate. Temperature and SOC affect comparisons. Neither this estimate nor the highest-ranked group proves loss of capacity. The display compares each group with the median of all supplied groups. Do not compare dissimilar parallel counts or chemistries in one job.

## 3. Decide whether the pack can be serviced

- Retrieve the current OEM procedure by exact vehicle and pack revision. Check campaigns and warranty terms. If the assembly is sealed or no procedure permits internal service, refer for the approved complete assembly remedy.
- If module replacement is authorized, record old/new part numbers, revisions, serials, location, chemistry, matching evidence, capacity and impedance evidence and manufacturer's required balance result. Use the specified equipment and service process. The PC interface cannot physically balance cells.
- If a sensor, harness, coolant circuit or controller failed, document that finding separately. Replacing cells cannot correct a broken measurement circuit.
- For NiMH and lithium variants verify controller and block mapping independently. Never apply lithium cell criteria to a hybrid block. For micromobility use an approved compatible pack/charger combination and manufacturer repair program.

## 4. Does the BMS require a reset to accept the replacement?

There is no universal reset. Choose the branch described in the applicable service manual.

| OEM outcome | Technician record |
|---|---|
| No programming required | Cite the procedure and record the post-repair scan. |
| Registration or replacement pairing required | Use the authorized manufacturer workflow. Record the service tool, result, serials and evidence of correct recognition after restart. |
| Configuration transfer required | Confirm exactly which fields the manufacturer permits. Preserve original data before removal. Record the new identification and verified configuration. |
| Capacity learning or calibration required | Record the prescribed conditions and verified completion state. Do not assign an arbitrary SOH or zero aging counters. |
| Protection or fault persists | Record the code and test result, stop and investigate the cause. Do not override safety interlocks or assume a permanent failure is a software-only lock. |

Examples illustrate why profiles differ. VW bulletin 93-23-01 discusses measured values, module matching and ODIS guided controller workflows. The Nissan LEAF replacement bulletin linked in Sources instead warns against transferring old controller data into the replacement assembly in its covered case. Neither procedure is a universal command or a profile supplied here.

## 5. Verify and release through the authorized process

Record the technician's electrical and insulation checks, interlock verification, leak/seal and cooling checks, communications, fault rescan, matched operating data and applicable controlled OEM test results. Record exceptions, remaining faults, service date and technician sign-off in notes. Export a separate report for each repair attempt. A missing result remains open. A smaller spread, a cleared code, a completed checklist or a report alone is insufficient for return to service.
