# Replacement firmware for Dyson packs

`manifest.json` lists the open-source replacement firmware that matches each Dyson pack, with its upstream release,
source commit, licence, programming tool and, once a file is added here, its SHA-256. The app's
**Firmware** and **Check firmware file…** buttons (BMS profiles, Dyson entries) read this list. The app never
flashes firmware.

| Packs | Firmware | Upstream | Licence |
|---|---|---|---|
| V6 SV04/SV09 PCB 61462, V6 SV04 PCB 188002, V7 SV11 PCB 279857 (tested upstream); V7 PCB 228499 (reported working); V8 SV10 PCB 180207 (not listed upstream) | tinfever FU-Dyson-BMS release-v1 | https://github.com/tinfever/FW-Dyson-BMS/releases/tag/release-v1 | GPL-3.0 with an addendum: hardware using its code or information must publish schematics and a bill of materials |
| V10 SV12 | davidmpye V10_Dyson_BMS v1.2 | https://codeberg.org/davidmpye/V10_Dyson_BMS | GPL-3.0-or-later |
| V11, V15 | vladislav1983 V11_Dyson_BMS v1.0.1 | https://github.com/vladislav1983/V11_Dyson_BMS/releases/tag/v1.0.1 | GPL-3.0-or-later |

## What is in this folder

* `tinfever-FU-Dyson-BMS/FW-Dyson-BMS_V1.hex` with its `COPYING` (GPL-3 plus the hardware addendum). Taken from the
  owner's Drive folder "Dyson repair"; SHA-256 `8560a5b1…80e3` in `manifest.json`. Source: tinfever FW-Dyson-BMS
  release-v1, commit 2896c54. Compare with the upstream release before relying on it.

## Recognised but not bundled

`manifest.json` also lists, by SHA-256 only, files the owner keeps privately: five known-good stock Dyson EEPROM
images (DC59 61462, SV03 188002, SV04 188002, SV10 180207, HH11 SV11 228499), one full V7 228499 read, and two V10
S-record images of undocumented origin. They are Dyson's data or of unknown origin, and this repository is public,
so they stay out of it. **Check firmware file…** and **Restore backup…** still recognise them by checksum.

**Firmware → Import my stock file…** adds such a file once to the app's private firmware library on the
technician's computer (the same store as **Firmware library**, see docs/FIRMWARE_LIBRARY.md). The firmware picker
then offers, per pack family, the bundled open firmware, the stock files from that library, or another file chosen
at the time; choosing a library file copies it to `Documents/Shubietah BMS firmware/Dyson` for the PICkit or
OpenOCD. Files whose checksum changed are dropped from the list. Nothing in the library is uploaded or shipped.

V10 v1.2 and V11/V15 v1.0.1 release assets are indexed in the manifest. Open **Firmware → Upstream releases…**, select the matching pack and asset, download from the original publisher, then import the downloaded file into the private library. The app checks the release size and verifies publisher SHA-256 when published. The V10 assets have no publisher digest and are explicitly unverified. The V12 toggle image is not offered for V11/V15. No new binaries are redistributed. The same dialog links to PCB reference photographs; board variants must be independently identified.

Flashing is one-way: Dyson's stock firmware is read-protected and cannot be saved or restored.

V12 has a separate SHA-256-pinned toggle-trigger release reference (ATSAMD20E15 + BQ7693003, 7S); no binary is newly bundled. See [Dyson help](../../docs/DYSON.md) for private archive import and other research references.
