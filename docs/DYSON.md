# Dyson cordless vacuum packs

Two entries in the **Controller** menu. Both work in **Battery Info → BMS profiles**. Neither writes to the pack.

| Controller choice | Packs | Hardware | What you get |
|---|---|---|---|
| Dyson V11/V15 • data line | V11 and V15 (SAMD20 + bq7693x) | 3.3 V USB-serial adapter, RX only | State of charge, runtime estimate, charger and trigger state, from the pack's own replies |
| Dyson V6/V7/V8 • PIC EEPROM | V6, V7 (SV11), V8 (SV10) (PIC16LF1847 + ISL94208) | PICkit 3 or 4 | Decoded EEPROM: firmware name, runtime counter and fault log for FU-Dyson-BMS packs; raw bytes for stock packs. LED code guide |

## V11 / V15: listen-only read

The pack and the vacuum share one half-duplex data wire at 115200 baud, 8N1. The vacuum asks; the pack answers.
The app only listens.

1. Wire a 3.3 V USB-serial adapter (CP2102, CH340, FT232 at 3.3 V): **RX** through a 1 kΩ resistor to the pack's
   data pin, **GND** to pack negative. Leave **TX** unconnected. Never connect the adapter's supply pins.
2. Fit the pack to the vacuum (or tap the wire between them on a fixture).
3. Choose **Dyson V11/V15 • data line**, pick the port and press **Read Dyson**.
4. Pull the trigger or put the vacuum on its dock. The app keeps listening until it hears a pack data reply whose
   CRC-32 checks out, then beeps once, stops and shows the reading. Press **Stop** to cancel.

The report shows state of charge (0.01 % steps), the runtime estimate (the pack fills it in while the motor runs),
charger connected, trigger, two further fields whose meaning is not confirmed yet, the frame counter and the raw
frame. The line carries no cell voltages; measure the cells and use the 4S–23S CSV profile for those.

The app never sends the vacuum's handshake. That frame switches the pack's output on, so a reader that sent it
could power whatever is connected. The serial wrapper in `bms_dyson.ListenOnly` refuses to transmit.

Frame format used (re-expressed facts, checked here against more than 9,000 recorded pack replies):

* Frames start and end with `0x12`. Inside a frame `0x12` is sent as `DB DE` and `0xDB` as `DB DD`.
* Byte 1 is the length (frame size minus 5), byte 3 the type, byte 8 a rolling counter.
* The pack data reply is type `0xC1`, length `0x38`, followed by records of status (1), key (3), length (2, little
  endian) and value. Keys: `10 00 81` trigger, `10 01 21` charger connected, `10 0D 25` state of charge × 100,
  `10 02 22` runtime in seconds, `10 05 81` and `10 06 81` not confirmed.
* The pack reply ends with a reflected CRC-32 (polynomial 0x04C11DB7, start value 0xA92549BD, no final XOR) over
  bytes 1 to the end of the records. The vacuum's data request (type `0x53`) ends with a CRC-16 (polynomial 0xC9A7,
  processed reflected as 0xE593, start value 0xF69C).

## V6 / V7 / V8: PIC EEPROM read

These packs have no data line: the ISL94208 passes cell voltages to the PIC as analog signals, so nothing can be
read from outside without a programmer.

1. Open the pack and connect a PICkit 3 or 4 to the PIC's ICSP pads.
2. Power the board from its own cells. Set the PICkit **not** to power the target: PICkit VDD can damage the ISL94208.
3. Wake the board (press the trigger button; a V7 may need a magnet on its reed switch). The LED lights when awake.
4. Read the device with EEPROM selected:
   * **MPLAB IPE / PICkit 3 app:** Read, then export the HEX file (EEPROM area included), or copy the EEPROM window
     as hex text into a `.txt` file.
   * **MPLAB X:** Read Device Memory, Window → Target Memory Views → EE Data Memory, Export Table (0x00–0xFF).
5. Choose **Dyson V6/V7/V8 • PIC EEPROM** and press **Open PICkit EEPROM read…**.

Accepted files: Intel HEX (EEPROM at byte address `0x1E000`, one byte per program word), copied hex text with or
without an address column, text with a zero byte after each value, and a raw 256-byte `.bin`.

* **FU-Dyson-BMS firmware** (tinfever): firmware name, total runtime since flashing (32 ms ticks) and every logged
  fault with its time and whether the trigger or charger was active.
* **Stock Dyson firmware:** Dyson's layout is not public, so the bytes are shown as read. Keep the read as a backup.
* **All `0x00`:** probably read-protected (CPD) or a failed read. **All `0xFF`:** blank.

**LED codes** lists the stock 32-red-blink lockout and the FU-Dyson-BMS colour and error codes.

**V10 (SV12)** uses the same delimited frames, but its data reply has not been decoded by anyone yet, so the reader
would keep listening without a result. V10 is not offered until a V10 capture can be decoded and checked.

## Not in this app

* Firmware replacement (FU-Dyson-BMS on V6/V7/V8, the open V10/V11 firmware over SWD). It is one-way: the stock
  firmware cannot be restored. It would only be added with the owner's explicit go-ahead.
* Clearing the stock lockout by command. Dyson packs have no such command.

## Safety

These packs can deliver well over 100 A into a short. Work on an isolated fixture, with nothing connected to the
output when the pack is open. A pack that locked itself out usually has a weak or unbalanced cell group: measure
every group before charging.

## Sources and licences

Facts only; no code or data files from these projects are included. This app stays MIT.

* V11_Dyson_BMS (David Pye, Vladislav Gyurov; GPL-3): frame layout, byte stuffing, CRC parameters and field
  meanings (`protocol.c`, `crc.c`), and the published bus captures used to check the decoder. One recorded pack reply
  is used as a test vector in `tests/test_dyson.py`.
* V10_Dyson_BMS wiki (David Pye; GPL-3): the V10 and V11 share the delimited frame format; V10 data not decoded.
* FU-Dyson-BMS (tinfever; GPL-3 with a hardware addendum): EEPROM layout, fault bits and LED codes, and the PICkit
  wiring warning.
