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

### Documented, not built yet

* **bq30z554-R1**: TI SLUUA79 9.3–9.5 and 10.1.26/27 document the SHA-1/HMAC unseal: write 0x0031 (unseal) or
  0x0032 (full access) to ManufacturerAccess, read the 160-bit message M from ManufacturerInput 0x2F (first byte is
  the least significant), write H[KD || H(KD || M)] back to 0x2F, wait 250 ms, read OperationStatus. The TRM prints
  no default key, so the technician supplies the pack's 128-bit key. The HMAC math is in `bms_core.hmac_bq30z`; the
  bridge firmware and drivers only write ManufacturerAccess 0x00 today, so a 0x2F block write must be added and
  bench-tested first. Its OperationStatus security bits are swapped compared with bq40z50 (0,1 Unsealed, 1,0 Full Access).
* **bq28z610**: same two-word key scheme, but through AltManufacturerAccess 0x3E on I2C (TI SLUUA65E 9.5), with no
  default keys printed. Needs an adapter path that can write 0x3E.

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

## Reference only (no documented procedure)

Milwaukee M18 (the public protocol research has no licence and only reads), DeWalt, Bosch, Ryobi, Sanyo bq8030/8055,
Renesas RAJ240, legacy bq20z. The tool does not guess keys or commands for them.
