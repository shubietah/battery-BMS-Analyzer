# Interfaces and measurement contract

[Workshop](README.md) · [Sources](SOURCES.md)

## Select the electrical interface first

| Interface | Transport used by this build | Requirements |
|---|---|---|
| RS-485 | OS serial port | Correct isolated transceiver, manufacturer wiring, polarity, termination and automatic direction control. No software RTS switching. |
| RS-232 | OS serial port | Correct isolated RS-232 device and cable. RS-232, RS-485 and TTL UART have different electrical levels. |
| USB serial | COM port or Linux tty | Driver and manufacturer-approved level conversion. A USB J2534 box is not necessarily a serial port. |
| Bluetooth Classic | Paired SPP virtual serial port | Pair in the OS first. BLE GATT needs a separate decoder or compatible gateway. |
| Wi-Fi / Ethernet | TCP client | Trusted transparent serial bridge for binary reads, or a gateway that sends a complete paired CSV. No discovery, TLS or authentication in this client. Keep it on a controlled network. |
| J2534 inventory | Windows registry | Lists names and paths under PassThruSupport.04.04 and 05.00 in both registry views. An installed DLL does not confirm the adapter is attached or vehicle-compatible. |

Only use a verified external diagnostic interface. Never connect a PC serial port directly to unknown battery pins. Opening a serial device may transiently affect DTR/RTS. Confirm suitability before connection. Do not connect a serial reader to a vehicle CAN bus. Use the correct isolator and rated adapter. Never guess voltages or pinouts.

1. Record pack and BMS identifiers, communication specification, signal levels and adapter model. Confirm access is permitted.
2. Select the interface. Enter the actual COM name or Linux device path, and the specified baud rate. Current framing is 8 data bits, no parity, one stop bit. For network inputs enter the host and TCP port instead. Do not use a URL.
3. Select a protocol only after confirming it in the pack documentation. Use the actual number of monitored series groups. Confirm a binary request only if all details match. The app does not try multiple protocols automatically.
4. Use **Read snapshot** once. **Cancel** discards a pending result. Allow the read timeout to expire before switching interfaces. Check errors in Identify. A failed follow-up preserves the previous capture.
5. Start another baseline with **New job**. The application keeps interface preferences during the session. Use the same channel order when comparing captures.

## Protocols implemented

| Choice | Read operation | Validation and limits |
|---|---|---|
| JBD / Xiaoxiang | Cell voltage command 04; standard DD framing | Status, exact length, terminator, checksum, unsigned big-endian mV, 2–125 channels subject to device limits. |
| Daly | A5 serial voltage request 95, host 0x40 | Reply address 01, eight data bytes, sequential frames from 1, three readings per frame, checksum and zero padding. 2–48 channels. Other host addresses, echo and padding variants are unsupported. |
| Modbus RTU | Read input registers FC04 only | Supply unit 1–247, decimal zero-based start and 2–125 contiguous registers. One unsigned big-endian mV value per register. CRC and unit checked. Does not use Modbus TCP headers, FC03, custom scaling or writes. |
| Workshop CSV | Receive only | The gateway must emit the header and complete snapshot followed by a blank line. No request sent. Local CSV files need no blank line. |

These are software-tested readers. The exact hardware revision still requires validation. Neither protocol name nor connector alone establishes compatibility. Fixed read requests can have unintended effects on an unrelated device. Transparent bridges must forward bytes unchanged. Direct replies are voltage-only. Compare with a trusted instrument or vendor tool before relying on a channel map.

## Paired data file

Use UTF-8 comma-separated text, decimal point, one header, one row for every monitored group. A minimal synthetic example follows.

```csv
pack,module,group,rest_mv,load_mv,step_a,temp_c,soc_pct
LAB01,M01,G01,3701,3641,50,24,62
LAB01,M01,G02,3700,3620,50,25,62
```

- `pack` is a stable job/pack identifier. Use a pseudonym instead of personal details. Reserve DEMO- for synthetic captures. Module and group are measured identifiers, never guessed physical positions. Use up to 40 ASCII letters, digits, periods, underscores or hyphens starting with a letter or digit.
- `rest_mv` and `load_mv` are comparable pre-step and discharge samples in millivolts from an existing controlled capture. `step_a` is the positive change in discharge current, in amperes. Use consistent timing across channels. Do not feed charging steps or asynchronous extrema.
- `temp_c` is a measured associated sensor temperature, not a default. `soc_pct` is baseline pack SOC. Do not fabricate unavailable values. Block voltages above 6 V, including some NiMH hybrid readings, need a dedicated block profile and are rejected. Never divide by an assumed cell count.
- 2–512 unique module/group pairs, 128 KiB maximum. Each capture requires the same pack, step and SOC within it. Parser bounds (0–6,000 mV excluding zero, 0.01–5,000 A, −100–250 °C, 0–100%) are format checks, **never operating limits**.
- Before/after matching requires identical pack, exact group keys, SOC and current step. Row order can change. Review temperature difference, rest time, sampling delay, calibration and load conditions separately. If the pack or topology changed, use separate jobs.
- The gateway must send promptly. A closed or silent link, wrong header, nonfinite value, duplicate group or partial packet is an error. Recheck source units, protocol, direction control and job ID. Do not force the read by changing protection settings.
