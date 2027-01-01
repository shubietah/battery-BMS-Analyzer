import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from firmware_detection import identify, FIELDS
import hashlib

def identity():
    return dict(zip(FIELDS, ("Vendor","Pack","Gauge","Rev A","1.2","eeprom","map A","Li-ion","3")))

def test_exact_metadata_not_repair_permission():
    observed = identity()
    row = identify(observed,[dict(observed,status="verified")])[0]
    assert row["state"] == "metadata_match"
    assert not row["repair_authorized"]

def test_unknown_revision():
    observed = identity()
    row = identify(dict(observed,hardware_revision="unknown"),[dict(observed,status="verified")])[0]
    assert row["state"] == "incomplete"

def test_digest_does_not_override_conflict():
    observed = identity()
    data = b"fixture"
    row = identify(observed,[dict(observed,controller="different",status="verified",sha256=hashlib.sha256(data).hexdigest())],data)[0]
    assert row["content_match"]
    assert row["state"] == "conflict"
    assert not row["repair_authorized"]

def test_unreviewed():
    observed = identity()
    assert identify(observed,[observed])[0]["state"] == "unverified"

def test_acpi_not_repair():
    observed = dict(identity(),kind="acpi_reference")
    assert identify(observed,[dict(observed,status="verified")])[0]["state"] == "conflict"
