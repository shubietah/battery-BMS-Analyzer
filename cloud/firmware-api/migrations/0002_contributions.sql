-- v1.9 contribution schema. Additive only: the 0001 tables (firmware, review_events) are left as they are.
-- Physical blob identity (SHA-256, size) is separate from category/compatibility metadata; one blob can have
-- several compatibility records. Every table is append-only: triggers refuse UPDATE and DELETE.

CREATE TABLE IF NOT EXISTS blobs (
  sha256 TEXT PRIMARY KEY CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
  byte_size INTEGER NOT NULL CHECK(byte_size>0),
  r2_key TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS compat (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sha256 TEXT NOT NULL REFERENCES blobs(sha256),
  kind TEXT NOT NULL CHECK(kind IN ('gauge_firmware','data_flash','eeprom','acpi_reference','ec_firmware',
                                    'adapter_firmware','controller_profile','community_image')),
  manufacturer TEXT NOT NULL,
  battery_model TEXT NOT NULL,
  controller TEXT NOT NULL DEFAULT '',
  hardware_revision TEXT NOT NULL DEFAULT '',
  firmware_version TEXT NOT NULL DEFAULT '',
  memory_layout TEXT NOT NULL DEFAULT '',
  chemistry TEXT NOT NULL DEFAULT '',
  series TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  licence TEXT NOT NULL,
  source_url TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS compat_unique ON compat(sha256,kind,manufacturer,battery_model,controller,
  hardware_revision,firmware_version,memory_layout,chemistry,series);
CREATE INDEX IF NOT EXISTS compat_match ON compat(battery_model,controller,hardware_revision,kind);

-- Who sent what, without personal data: a random per-installation client id, never an account or address.
CREATE TABLE IF NOT EXISTS contributions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sha256 TEXT NOT NULL REFERENCES blobs(sha256),
  client_id TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('accepted','duplicate')),
  app_version TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS contributions_client ON contributions(client_id,created_at);

-- New uploads start 'pending' and are not listed or downloadable until the owner records 'verified' or
-- 'bench_tested'. 'quarantined' hides a blob again. Latest row per sha256 wins.
CREATE TABLE IF NOT EXISTS blob_reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sha256 TEXT NOT NULL REFERENCES blobs(sha256),
  status TEXT NOT NULL CHECK(status IN ('pending','validated','verified','bench_tested','quarantined')),
  reason TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS blob_reviews_lookup ON blob_reviews(sha256,id);

CREATE TABLE IF NOT EXISTS clients (
  client_id TEXT PRIMARY KEY CHECK(length(client_id)=32),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Hourly counters for rate limits (client id, or an HMAC of the network address for registration).
-- These rows are the only ones the Worker updates; they hold no firmware data.
CREATE TABLE IF NOT EXISTS rate_counters (
  bucket TEXT NOT NULL,
  hour TEXT NOT NULL,
  n INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(bucket,hour)
);

CREATE TRIGGER IF NOT EXISTS blobs_no_update BEFORE UPDATE ON blobs BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS blobs_no_delete BEFORE DELETE ON blobs BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS compat_no_update BEFORE UPDATE ON compat BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS compat_no_delete BEFORE DELETE ON compat BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS contributions_no_update BEFORE UPDATE ON contributions BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS contributions_no_delete BEFORE DELETE ON contributions BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS blob_reviews_no_update BEFORE UPDATE ON blob_reviews BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS blob_reviews_no_delete BEFORE DELETE ON blob_reviews BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS clients_no_update BEFORE UPDATE ON clients BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS clients_no_delete BEFORE DELETE ON clients BEGIN SELECT RAISE(ABORT,'append only'); END;
