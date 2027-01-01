# Web BMS migration

Baseline: shubietah/shubietah `kb-ref/studio-bms.js`, blob `9dfd6898fdeba717f5282b2a60661353d102d6ae`. Imported without edits. The website remains the deployment host.

## Release gates
- Inventory all web dependencies, firmware library assets, downloads, routes and membership protections before changing synchronization.
- Preserve all existing features, including firmware library, data flash, EEPROM, diagnostics, adapter support and authorized service workflows. Do not migrate unrelated private website content into this public repository.
- Preserve existing website paths and authentication. No EV BMS restoration.
- Compare desktop and web navigation; add responsive layout and independent verified battery lock/controller access indicators with explanatory notes. Unsupported or unverified states remain UNKNOWN; disconnected readings must clear.
- Run existing web regression suite and desktop tests, browser layout and hardware checks before deployment.
- Extend existing release synchronization only after compatibility checks; retain rollback and do not deploy this draft branch.
