# Keeping shubietah.com in step with this app

This repository is the source of truth. Every release updates three places:

| Where | What | How |
|---|---|---|
| GitHub Releases | Windows .exe, Linux tar, Uno hex, ESP32-C3 image | `build.yml` job `release` on a `v*` tag or a `[publish desktop]` commit on main |
| shubietah.com download button (#software tool card, Battery BMS card) | link to this repo's Releases page | always the newest release; nothing to change |
| shubietah.com Firmware Studio → Battery BMS (members) | table 8 (every chip: runs in the browser, desktop app, handoff or reference, with sources), the controller list in section 6, the app version line | `build.yml` job `sync-site` runs `tools/sync_site.sh` |

`tools/sync_site.sh`:

1. `tools/export_web.py --js` builds the `/*BMS_APP_BEGIN*/ … /*BMS_APP_END*/` block from `bms_core.SVC`, `bms_core.SVC_UNDOC`,
   the Makita (`bms_obi`) and Dyson (`dyson_service`) facts and `VERSION`. Only the chip maker's published default
   keys that the app already ships are included; no key file, no typed key, nothing from a pack.
2. Sparse-clones the site repo, `tools/site_patch.py` replaces that block in `kb-ref/studio-bms.js`, sets `bms` in
   `tool_versions.js` and bumps the Firmware Studio cache version.
3. Runs the site's own `node tools/tests/bms_test.js`; pushes only if it passes.
4. Opens a pull request on shubietah/shubietah and squash-merges it (the owner's auto-merge rule). Cloudflare then
   deploys main.

Run it without a release: Actions → **sync-site** → Run workflow.

## One-time setup (owner)

Create a fine-grained personal access token: Resource owner **shubietah**, Repository access **Only select
repositories → shubietah/shubietah**, Permissions **Contents: Read and write** and **Pull requests: Read and
write**. Add it to this repository: Settings → Secrets and variables → Actions → New repository secret, name
`SITE_SYNC_TOKEN`. Without it the job only prints a warning and the release still succeeds.

## What the website can and cannot do

The browser part reads and decodes (Windows battery report, SBS registers over USB-ISS / CP2112 through Web Serial /
WebHID or the local helper, CSV logs, BMS .bin files) and runs only the TI bq40z50-family unseal / PF clear sequence.
Everything else that writes to a pack (bq4050, bq40z80, bq78350, bq40z60, bq30z554 HMAC, bq28z610 / bq78z100 over
I²C, Makita clear errors, Dyson EEPROM patch, the cell replacement wizard, the pinout finder) stays in this desktop
app, because it needs the USB adapter or PICkit, the bridge firmware and step-by-step read-back that a web page cannot
safely drive. The site's table says which is which and links here.
