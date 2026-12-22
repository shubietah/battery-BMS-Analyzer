# Keeping shubietah.com in step with this app

This repository is the source of truth. Every release updates three places:

| Where | What | How |
|---|---|---|
| GitHub Releases | Windows .exe, Linux tar, Uno hex, ESP32-C3 image | `build.yml` job `release` on a `v*` tag or a `[publish desktop]` commit on main |
| shubietah.com download button (#software tool card, Battery BMS card) | link to this repo's Releases page | always the newest release; nothing to change |
| shubietah.com Firmware Studio → Battery BMS (members) | table 8 (every chip: runs in the browser, desktop app, handoff or reference, with sources), the controller list in section 6, the app version line | the website repo pulls it: workflow **Battery BMS app sync** in shubietah/shubietah |

The website pulls; this repo pushes nothing. The **Battery BMS app sync** workflow in shubietah/shubietah runs once a
day and by hand (Actions → Battery BMS app sync → Run workflow, optionally with a version such as 1.4.1). It:

1. Finds the newest release here (public API, the site repo's own token) and shallow-clones this repo at that tag.
2. Runs `tools/export_web.py --js` to build the `/*BMS_APP_BEGIN*/ … /*BMS_APP_END*/` block from `bms_core.SVC`,
   `bms_core.SVC_UNDOC`, the Makita (`bms_obi`) and Dyson (`dyson_service`) facts and `VERSION`. Only the chip
   maker's published default keys that the app already ships are included; no key file, no typed key, nothing from a pack.
3. Runs `tools/site_patch.py` on the site checkout: replaces that block in `kb-ref/studio-bms.js`, sets `bms` in
   `tool_versions.js` and the Battery BMS card version in `site_config.js`, and bumps the Firmware Studio cache version.
4. If anything changed, runs the site's own `node tools/tests/bms_test.js` and only then commits to the site's main.
   Cloudflare then deploys main.

Keep `tools/export_web.py` and `tools/site_patch.py` working at every release tag: the website runs them from the tag.
No token or secret is needed in this repo (the old `SITE_SYNC_TOKEN` secret can be deleted).

## What the website can and cannot do

The browser part reads and decodes (Windows battery report, SBS registers over USB-ISS / CP2112 through Web Serial /
WebHID or the local helper, CSV logs, BMS .bin files) and runs only the TI bq40z50-family unseal / PF clear sequence.
Everything else that writes to a pack (bq4050, bq40z80, bq78350, bq40z60, bq30z554 HMAC, bq28z610 / bq78z100 over
I²C, Makita clear errors, Dyson EEPROM patch, the cell replacement wizard, the pinout finder) stays in this desktop
app, because it needs the USB adapter or PICkit, the bridge firmware and step-by-step read-back that a web page cannot
safely drive. The site's table says which is which and links here.
