"""Read-only firmware identification from observed evidence; never programs hardware."""
import hashlib

FIELDS = ("manufacturer", "battery_model", "controller", "hardware_revision",
          "firmware_version", "kind", "memory_layout", "chemistry", "series")
UNKNOWN = {"", "unknown", "n/a", "?", "-", "—", "unspecified", "stock"}
KINDS = {"gauge_firmware", "data_flash", "eeprom", "ec_firmware", "community_image"}

def normalize(value):
    return str(value).strip().casefold() if value is not None else ""

def identify(observed, candidates, captured=None):
    """Compare trusted observations with candidate metadata, not guessed filenames.
    captured is optional bytes from a read-only extraction. A digest match identifies
    content, not hardware compatibility. No result authorizes programming.
    """
    digest = hashlib.sha256(captured).hexdigest() if captured is not None else None
    results = []
    for candidate in candidates:
        missing, conflicts = [], []
        for field in FIELDS:
            a, b = normalize(observed.get(field)), normalize(candidate.get(field))
            if a in UNKNOWN or b in UNKNOWN:
                missing.append(field)
            elif a != b:
                conflicts.append(field)
        if normalize(observed.get("kind")) not in KINDS:
            conflicts.append("unsupported repair category")
        verified = candidate.get("status") in ("verified", "bench_tested")
        state = ("conflict" if conflicts else "incomplete" if missing else
                 "unverified" if not verified else "metadata_match")
        results.append({"sha256": candidate.get("sha256"), "state": state,
                        "missing": missing, "conflicts": conflicts,
                        "content_match": bool(digest and digest == candidate.get("sha256")),
                        "repair_authorized": False})
    return sorted(results, key=lambda row: (
        {"metadata_match":0,"unverified":1,"incomplete":2,"conflict":3}[row["state"]],
        not row["content_match"]))
