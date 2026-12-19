# Cell replacement service (unseal, clear PF, reseal, test)

Authorised servicing only: use it on a pack you own or are authorised to repair, after the faulty cells have been
replaced with matched cells. Clearing a fault flag does not repair hardware. A blown chemical fuse, a failed FET or a
damaged AFE will trip again. Bench-test every serviced pack (charge, discharge under load, temperature) before use.

## TI gauges (Device Control → Service, or BMS profiles → *Cell replacement service…*)

| Step | What is sent (ManufacturerAccess 0x00 only) | Read back before the next step |
|---|---|---|
| Check | OperationStatus 0x0054, SafetyStatus 0x0051, PFStatus 0x0053 | security mode is valid |
| Unseal | two unseal key words within 4 s (skipped if already open) | SEC = Unsealed or Full Access |
| Full access | two full-access key words within 4 s | SEC = Full Access |
| PF clear | 0x0029 Permanent Fail Data Reset | PFStatus = 0 |
| Reset | 0x0041 Device Reset, wait 1 s | gauge answers |
| Reseal | 0x0030 Seal Device, only if the gauge did not come back sealed | SEC = Sealed |
| Test | status reads only | PFStatus 0, SafetyStatus 0, OperationStatus PF/XCHG/XDSG clear, Sealed, cell balance |

Key words are never written to the log.

| Chip | Source |
|---|---|
| bq40z50-R1 | TI SLUUBC1 13.5 (security modes, default keys 0x0414 0x3672 / 0xFFFF 0xFFFF), 13.1 (MAC 0x0029, 0x0030, 0x0041) |
| bq40z50-R4 | TI SLUUCH2 13.5, 16.1, 16.x OperationStatus bits |
| bq4050 | TI SLUUAQ3A 13.1 |
| bq40z80 | TI SLUUBT5C 18.1 |
| bq78350-R1 | TI SLUUBD3E 11.5 + 17.2; the TRM prints no default keys, the defaults are from a TI engineer on TI E2E thread 1086215 |


## Makita LXT (BMS profiles → Makita LXT → *Clear errors after cell swap…*)

Makita packs have no unseal or seal step. The app, through an ArduinoOBI adapter:

1. reads the model and cell voltages and refuses if a cell is under 3.0 V or the cells differ by more than 100 mV,
2. reads the lock state (status byte and lock nibble),
3. sends test mode `0x33 D9 96 A5`, then reset error `0x33 DA 04`,
4. reads the lock state again and reports UNLOCKED or still LOCKED.

Source: [open-battery-information](https://github.com/mnh-jansson/open-battery-information) by Martin Jansson,
MIT licence (Python app `modules/makita_lxt.py`, tag v0.2.3, and the ArduinoOBI firmware). The facts were re-expressed
in this code; nothing was copied from the GPL-3 web port at OpenBatteryInformation/openbatteryinformation.github.io.
F0513-type packs are read-only in OBI and stay read-only here.

## Dyson V6 / V7 / V8 (Service → Cell replacement → tick *Dyson V6, V7 or V8 battery*)

For packs on stock Dyson firmware (PIC16LF1847 + ISL94208) that lock out with 31/32 red blinks after a cell swap.
No app adapter is used (leave Simulated/CP2112/DIY/USB-ISS/EV2400 disconnected). The app never drives the chip: a
PICkit 3, 4 or 5, with Microchip's own software, reads and writes the PIC's 256-byte data EEPROM (wiring: the Dyson
section of [HARDWARE.md](HARDWARE.md)). Program memory is never touched; it holds Dyson's firmware and cannot be backed up.

| Step | What happens |
|---|---|
| Pre-checks | You type every cell group voltage from a meter: all ≥ 3.0 V and within 100 mV. You open the PICkit EEPROM read (HEX export, hex text or 256-byte .bin). The app refuses blank (all FF), protected (all 00) and non-stock reads (first bytes not `PS1 V1`, e.g. FU-Dyson-BMS packs), and stops if the lockout bytes are already clear |
| Confirm | Authorised tick and the pack serial (or SERVICE) typed |
| Run | The app saves an unchanged backup HEX of the read and a patched EEPROM-only HEX in which only bytes `0x1E`–`0x21` change, to `00 00 7F 00`. Nothing is sent to the pack |
| Write | You write the patched HEX with the PICkit, EEPROM only, Program Memory unticked |
| Verify | You read the EEPROM again and open it: the app checks the header and the four bytes, and lists any other byte that changed (the pack's own firmware can log in between) |

Source: [PIC16LF1847arduino-programmer](https://github.com/kumdzio/PIC16LF1847arduino-programmer) by kumdzio
(GPL-3), its "original firmware unlocker with EEPROM check": the header check and the four-byte value, tested on stock
packs by its users. Facts only, re-expressed; no code copied, this app stays MIT. Dyson has not published what these
bytes mean, so treat every serviced pack as unproven until it passes a bench test. HEX layout of the data EEPROM (byte
address `0x1E000`, one byte per program word): Microchip DS41439A. V10 and V11 packs use a secured SAMD20 and have no
stock-firmware clear.

## Reference only (no documented procedure)

Milwaukee M18 (the public protocol research has no licence and only reads), DeWalt, Bosch, Ryobi, Sanyo bq8030/8055,
Renesas RAJ240, legacy bq20z (keys not printed by TI). TI bq28z620-R1: its TRM (SLUUCO9B) lists the OperationStatus
security bits at both 14:13 and 9:8, so a read-back could not be trusted. TI bq3060: no PF Data Reset command in its
TRM (SLUU319B). The tool does not guess keys or commands for any of them.
