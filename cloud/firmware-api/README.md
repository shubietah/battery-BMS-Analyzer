# bms-firmware-api (Cloudflare Worker)

Global firmware library shared by Battery BMS Analyzer (desktop) and `web/firmware-library.html`.
Existing resources (configured by the owner, Dec 2026): Worker `bms-firmware-api`, D1 `bms-firmware-index`,
private R2 bucket `bms-firmware-library` with the indefinite retention rule `protect-all-firmware`.
Nothing here touches any other Cloudflare project, domain or DNS record.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | `status`, `schema`, `uploads` (true only when enabled with a secret), `signed_catalog`, `repair: false` |
| GET | `/v1/catalog?q=` | Reviewed entries only (latest review `verified` or `bench_tested`), up to 100, Ed25519-signed when a key is set |
| GET | `/v1/match?manufacturer&battery_model&controller&hardware_revision&firmware_version&kind` | Exact identity only; incomplete identity is refused; `repair_authorized: false` |
| GET | `/v1/blobs/<sha256>` | Reviewed files only; `X-Content-SHA256` header; clients re-check size and hash |
| POST | `/v1/clients` | Per-installation id + HMAC token (no account, no personal data); 20/hour per network address, 500/hour total |
| POST | `/v1/contributions` | Body = file bytes; headers `Authorization: Bearer <id>.<token>`, `X-Content-SHA256`, `X-Contribution` (base64url JSON metadata) |

There is no delete, overwrite, review or admin endpoint. Reviews are recorded by the owner with `wrangler d1 execute`.

Upload checks, in order: uploads enabled, valid token, size 1 byte to `MAX_UPLOAD_BYTES` (4 MiB, hard cap 16 MiB),
metadata (kind in community_image / adapter_firmware / controller_profile / gauge_firmware / ec_firmware; data
flash, EEPROM and ACPI are refused; open SPDX licence; https source address; no unknown fields), 60 uploads/hour
per client and 1000/hour total, exact body length and SHA-256, secret scan. Then R2 (`blobs/<sha256>`, stored only
if absent, R2 verifies the SHA-256) and D1 rows with `INSERT OR IGNORE`. New files get review `pending` and are not
listed or downloadable. A retry after a partial failure (R2 stored, D1 failed) completes the D1 rows.

## Deploy (owner, in this folder) — not done yet

1. Apply the additive schema (the 0001 tables stay as they are):
   `npx wrangler d1 execute bms-firmware-index --remote --file migrations/0002_contributions.sql`
2. Deploy with uploads still off: `npx wrangler deploy` (wrangler.toml has `UPLOADS_ENABLED = "false"`).
   Check `https://bms-firmware-api.shubietah.workers.dev/health` shows `"schema":2,"uploads":false`.
3. Catalogue signing key: `node tools/make_catalog_key.mjs > catalog-key.json`, then
   `npx wrangler secret put CATALOG_SIGNING_JWK` (paste `private_jwk`), set `CATALOG_KEY_ID` in wrangler.toml to
   the printed `key_id`, deploy, and add the public key to `data/library_keys.json` as
   `"catalog_ed25519": {"<key_id>": "<public_key>"}` in the app before the release build. Store the key file offline.
4. Upload token secret: `npx wrangler secret put CLIENT_TOKEN_SECRET` (random, at least 32 characters, e.g.
   `openssl rand -hex 32`).
5. Only after reviewing the security test results: set `UPLOADS_ENABLED = "true"` and deploy.
   To stop uploads at any time, set it back to `"false"` and deploy; reads keep working.

## Review (owner)

```sql
-- what is waiting
SELECT c.sha256, c.kind, c.manufacturer, c.battery_model, c.licence, c.source_url, b.byte_size
FROM compat c JOIN blobs b USING(sha256)
WHERE (SELECT status FROM blob_reviews r WHERE r.sha256=c.sha256 ORDER BY id DESC LIMIT 1)='pending';
-- after checking the file against its published source and licence:
INSERT INTO blob_reviews(sha256,status,reason) VALUES('<sha256>','verified','matches upstream release <url>');
-- hide a file again (append-only; nothing is deleted):
INSERT INTO blob_reviews(sha256,status,reason) VALUES('<sha256>','quarantined','<reason>');
```
Run with `npx wrangler d1 execute bms-firmware-index --remote --command "<sql>"`.

Reconciliation check (R2 objects without a D1 row): list `blobs/` in the bucket and compare with
`SELECT sha256 FROM blobs`. A contributor's retry repairs the rows; an orphan object stays unlisted either way.

Retention is not protection against a privileged administrator: keep an independent backup of the bucket and
the D1 export (`wrangler d1 export`).

## Tests

`node --test test/api.test.mjs` runs the Worker against a local SQLite D1 stand-in and an in-memory R2
(13 tests: disabled-by-default, no delete endpoints, content addressing, pending/unlisted, quarantine, append-only
triggers, partial-failure reconciliation, auth/size/digest/metadata, secret refusal, rate limits, signed catalogue,
match rules, no internal error leaks). Not covered: real Cloudflare runtime behaviour (R2 `onlyIf`, D1 batch
atomicity, `Content-Length` handling), which needs a staging deploy.
