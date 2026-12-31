"""Read-only controller identification for Find battery / Read all.

Evidence is gathered only from reads that already happened (SBS strings and words) and from an explicit,
user-confirmed TI ID read done elsewhere (Identify chip). This module never writes, unseals, resets or probes.

Rules (issue #71):
  * The SBS ManufacturerName is the pack maker; it is never taken as the chip maker.
  * A profile is selected automatically only for a verified raw-ID match (a mapping with a documented source).
  * Otherwise the result lists candidate models, or Unknown, and keeps the raw evidence for export.
"""
import json
import os

import bms_profiles as profiles

HERE = os.path.dirname(os.path.abspath(__file__))
ID_FILE = os.path.join(os.path.dirname(HERE), "data", "chip_ids.json")

CONF_VERIFIED, CONF_LIKELY, CONF_HINT, CONF_NONE = "verified", "likely", "hint", "unknown"
CONF_RANK = {CONF_VERIFIED: 3, CONF_LIKELY: 2, CONF_HINT: 1, CONF_NONE: 0}


def load_reported(path=ID_FILE):
    """Publicly reported IDs (not maker documentation): candidates only, never an automatic profile."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {f: {k.lower(): v for k, v in rows.items() if isinstance(v, dict) and v.get("model")}
            for f, rows in (data.get("reported") or {}).items()}


def load_id_map(path=ID_FILE):
    """Documented raw-ID mappings: {"ti_device_type": {"0x4500": {"model": ..., "profile": ..., "source": ...}}}.
    Rows without a source are ignored, so an unverified guess cannot select a profile."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for family, rows in (data.get("mappings") or {}).items():
        out[family] = {k.lower(): v for k, v in rows.items() if isinstance(v, dict) and v.get("source") and v.get("model")}
    return out


def _good(rows):
    return {r["name"]: r for r in rows or () if r.get("ok") and r.get("raw") not in (None, 65535)}


def identify(rows=None, ti_ids=None, adapter_name="", address=0x0B, selected_profile=None, id_map=None,
             chip_db_hint=None, reported=None):
    """Combine evidence into one identification record (a dict, safe to export as JSON)."""
    good = _good(rows)
    text = lambda n: str(good.get(n, {}).get("value") or "").strip()  # noqa: E731
    id_map = load_id_map() if id_map is None else id_map
    reported = load_reported() if reported is None else reported
    device, maker, chem = text("DeviceName"), text("ManufacturerName"), text("DeviceChemistry")
    spec = good.get("SpecificationInfo", {}).get("raw")
    evidence, candidates = [], []
    rec = {"chip_manufacturer": "Unknown", "device_type": "", "model": "Unknown", "revision": "", "firmware": "",
           "hardware": "", "protocol": "", "bus_address": "", "pack_maker": maker, "device_name": device,
           "chemistry": chem, "confidence": CONF_NONE, "candidates": candidates, "evidence": evidence,
           "profile": None, "auto_select": False, "adapter": adapter_name}
    if good:
        rec["protocol"] = "SMBus / SBS"
        if spec is not None:
            ver = (spec >> 4) & 0x0F
            rec["protocol"] = "SMBus / SBS " + {1: "1.0", 2: "1.1", 3: "1.1 + PEC"}.get(ver, "version %d" % ver)
            evidence.append("SpecificationInfo 0x%04X" % spec)
        rec["bus_address"] = "0x%02X" % address
        evidence.append("%d SBS registers answered at 0x%02X" % (len(good), address))
    if maker:
        evidence.append("ManufacturerName '%s' (pack maker, not chip maker)" % maker)
    if device:
        evidence.append("DeviceName '%s'" % device)
    # 1) explicit TI raw ID read (user-confirmed read-type subcommands)
    if ti_ids and ti_ids.get("DeviceType"):
        raw = "0x" + str(ti_ids["DeviceType"]).upper().replace("0X", "")
        rec["device_type"] = raw
        if ti_ids.get("FirmwareVersion"):
            rec["firmware"] = "0x" + str(ti_ids["FirmwareVersion"]).upper().replace("0X", "")
        evidence.append("TI DeviceType %s (ManufacturerAccess 0x0001, confirmed read)" % raw)
        hit = id_map.get("ti_device_type", {}).get(raw.lower())
        if hit:
            rec.update(chip_manufacturer="Texas Instruments", model=hit["model"], revision=hit.get("revision", ""),
                       confidence=CONF_VERIFIED, profile=hit.get("profile"))
            rec["auto_select"] = bool(hit.get("profile") in profiles.CHOICES)
            evidence.append("documented mapping: " + hit["source"])
        else:
            rec["chip_manufacturer"] = "Texas Instruments (answered TI subcommand)"
            seen = reported.get("ti_device_type", {}).get(raw.lower())
            if seen:
                rec["confidence"] = CONF_LIKELY
                candidates.append(seen["model"])
                evidence.append("reported, not documented: " + seen.get("source", ""))
            else:
                rec["confidence"] = CONF_HINT
                evidence.append("raw DeviceType not in the verified mapping table")
    # 2) DeviceName patterns and local chip database: hints only
    if device:
        name = profiles.suggest(device)
        if name and name not in profiles.GENERIC and name not in candidates:
            candidates.append(name)
        if chip_db_hint and chip_db_hint not in candidates:
            candidates.append(chip_db_hint)
            evidence.append("local chip database row for '%s' (user data)" % device)
        if candidates and CONF_RANK[rec["confidence"]] < CONF_RANK[CONF_HINT]:
            rec["confidence"] = CONF_HINT
    if rec["model"] == "Unknown" and len(candidates) == 1 and rec["confidence"] in (CONF_HINT, CONF_LIKELY):
        rec["model"] = candidates[0] + " (candidate)"
    if selected_profile and selected_profile not in (profiles.DEFAULT,):
        evidence.append("manual selection: " + selected_profile)
    return rec


def summary_line(rec):
    if rec["confidence"] == CONF_VERIFIED:
        return "%s %s • verified ID" % (rec["chip_manufacturer"], rec["model"])
    if rec["candidates"]:
        return "Candidates: " + ", ".join(rec["candidates"]) + " • not verified"
    if rec["evidence"]:
        return "Controller not identified • manual selection needed"
    return "Not read yet"


def export_text(rec):
    return json.dumps(rec, indent=2, sort_keys=True)
