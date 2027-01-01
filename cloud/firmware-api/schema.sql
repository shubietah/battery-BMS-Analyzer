CREATE TABLE IF NOT EXISTS firmware (
 sha256 TEXT PRIMARY KEY CHECK(length(sha256)=64),
 kind TEXT NOT NULL CHECK(kind IN ('gauge_firmware','data_flash','eeprom','acpi_reference','ec_firmware')),
 byte_size INTEGER NOT NULL CHECK(byte_size>0),
 manufacturer TEXT NOT NULL,
 battery_model TEXT NOT NULL,
 controller TEXT NOT NULL DEFAULT '',
 hardware_revision TEXT NOT NULL DEFAULT '',
 firmware_version TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS review_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 sha256 TEXT NOT NULL REFERENCES firmware(sha256),
 status TEXT NOT NULL CHECK(status IN ('validated','verified','bench_tested','quarantined')),
 reason TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS firmware_match ON firmware(battery_model,controller,hardware_revision,kind);
CREATE INDEX IF NOT EXISTS review_lookup ON review_events(sha256,id);
CREATE TRIGGER IF NOT EXISTS firmware_no_delete BEFORE DELETE ON firmware BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS firmware_no_update BEFORE UPDATE ON firmware BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS review_no_delete BEFORE DELETE ON review_events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS review_no_update BEFORE UPDATE ON review_events BEGIN SELECT RAISE(ABORT,'append only'); END;
