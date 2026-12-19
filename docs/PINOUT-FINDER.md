# Live pinout finder (read-only)

**Diagnose → Overview → Pinout finder.** It helps find the SMBus pads (SDA, SCL) and ground on an unknown pack connector
and keeps reading until the pack answers. It only reads. It never unseals, clears PF, resets or writes anything.

> Not yet tested on a real pack. Try it first on a pack you know the pinout of, and stop at the first odd result.

## Steps

1. **Disconnect the pack** from the laptop/tool and charger.
2. **Measure every pad with a multimeter** against the pack's negative terminal. Type them as `pad=volts`,
   e.g. `1=0, 2=0, 3=3.3, 4=3.3, 5=1.2, 6=12.4`, plus the pack voltage. Brand/part is optional; if the pinout list has a
   match, its SDA/SCL pair is tried first (database rows are **unverified**).
3. **Check pads.** Each pad is sorted:

   | Reads | Meaning | Bus lead allowed? |
   |---|---|---|
   | < 0.3 V | ground / pack− (adapter GND goes here) | GND only |
   | 0.3–2 V | thermistor or sense | no |
   | 2–5.5 V | SMBus clock/data, enable or ID | **yes** |
   | about the pack voltage | pack+ | **never** |
   | other > 5.5 V | cell tap / high | **never** |

   Only 2–5.5 V pads are offered for SDA and SCL. A one-cell pack (≈ 3.7 V) cannot separate pack+ from bus level by
   voltage alone: check pack+ by eye/continuity first.
4. **Start live finder.** Connect adapter GND to the ground pad and SDA/SCL to the pads shown. The app reads
   Voltage, Temperature, RelativeSOC, DesignCapacity and SpecificationInfo at address 0x0B about once a second.
5. After 5 failed tries on one pair, **reads pause**. Keep GND on, move SDA/SCL to the next pair shown, press
   **Leads moved, continue**. **Next pair** does the same by hand. It wraps round and keeps going until you press Stop.
6. **FOUND** = two plausible, matching answers in a row (voltage 2.5–60 V and a sane temperature or SOC, steady between
   reads). The app beeps, shows the pinout in the list notation (e.g. `-1,T2,D3,C4,+6`), the device and maker names, and
   a suggested controller profile (a hint only). **Save to my pinouts** stores it in `pinouts.user.txt` (local, never
   uploaded).

## What each result means

| Result | Likely cause |
|---|---|
| No answer | SDA/SCL swapped, GND not on pack−, or the pack is asleep (many need a charger voltage on PACK+ to wake) |
| Always 0xFFFF | data line floating: wrong pad or no pull-ups / level shifter |
| Always 0x0000 | a line is held low: **stop and move the leads**. The finder does not auto-advance here |
| Values make no sense | not a smart-battery gauge on that pair |
| Answers keep changing | loose contact or long leads |

## Safety design

- The finder talks to the adapter through a read-only wrapper: any write call raises an error (tested).
- Bus leads are only offered for pads that measured 2–5.5 V. An SMBus master pulls lines low; on ground or pack+ that
  would be a short or would back-feed the adapter.
- Use a level shifter / correct pull-ups as in [HARDWARE.md](HARDWARE.md). The Uno's internal 5 V pull-ups stay off.
- Unseal, PF clear and the other service writes stay in the Service tab and are never run from here.
