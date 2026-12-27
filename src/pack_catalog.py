"""Versioned pack profiles from data/pack_profiles.json, checked when loaded."""
import json
import sys
from pathlib import Path

import pack_decoders

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
VERSION = 1

# What the app may claim, from weakest to strongest.
STATUS = {
    "research-only": "Research only: no usable public protocol yet",
    "simulated": "Decoder tested, not yet tried on a real pack by us",
    "read-verified": "Reading confirmed on a real pack",
    "recovery-verified": "Reading and recovery confirmed on real packs",
}
EVIDENCE = {
    "real capture": "Checked against a public recording of a real pack",
    "synthetic": "Checked only against frames we built from the documentation",
    "none": "No recording available",
}
FIELDS = {"id", "category", "name", "models", "revision", "status", "codec", "evidence", "modes", "line", "adapters",
          "connector", "reads", "missing", "steps", "safety", "photo", "sources", "recovery", "note"}


def validate(data):
    if data.get("version") != VERSION:
        raise ValueError("Pack profile file has an unsupported version")
    adapters, seen = data["adapters"], set()
    for p in data["profiles"]:
        name = p.get("id", "?")

        def need(ok, reason):
            if not ok:
                raise ValueError(f"Pack profile {name}: {reason}")

        need(set(p) == FIELDS, "fields missing or unknown")
        need(name not in seen, "duplicate")
        seen.add(name)
        need(p["status"] in STATUS and p["evidence"] in EVIDENCE, "unknown status or evidence")
        need(all(s["url"].startswith("https://") and s["licence"] and s["used_for"] for s in p["sources"]), "incomplete source")
        if p["status"] == "research-only":
            need(not (p["codec"] or p["modes"] or p["line"] or p["adapters"] or p["reads"]), "research entry offers functions")
        else:
            need(p["codec"] in pack_decoders.CODECS and p["sources"] and p["modes"] and p["line"], "no decoder, source or line settings")
            need(p["evidence"] != "none", "decoder without evidence")
            need(set(p["modes"]) <= {"listen", "read"} and set(p["adapters"]) <= set(adapters), "unknown mode or adapter")
            need(("read" in p["modes"]) == bool(pack_decoders.requests(p["codec"])), "read mode does not match the decoder")
        # Recovery needs a hardware-validated status. No code path in this module performs one.
        need(p["recovery"]["state"] == "disabled" or p["status"] == "recovery-verified", "recovery without hardware validation")
        need(bool(p["recovery"]["reason"]), "recovery state without a reason")
    return data


def load(path=None):
    path = Path(path) if path else ROOT / "data" / "pack_profiles.json"
    return validate(json.loads(path.read_text(encoding="utf-8")))


def example(profile):
    """Text of the bundled example recording."""
    return (ROOT / "data" / "pack_captures" / (profile["codec"] + ".txt")).read_text(encoding="utf-8")


def guide(profile, adapter=None):
    """Plain-text help for one profile."""
    p = profile
    out = [p["name"], STATUS[p["status"]] + ".", EVIDENCE[p["evidence"]] + ".", ""]

    def section(title, rows, numbered=False):
        if rows:
            out.extend([title] + [f"  {f'{i}.' if numbered else '-'} {row}" for i, row in enumerate(rows, 1)] + [""])

    section("Models", p["models"] + ([f"Board: {p['revision']}"] if p["revision"] else []))
    if p["note"]:
        out.extend([p["note"], ""])
    section("Safety", p["safety"])
    section("Steps", p["steps"], True)
    if p["connector"]:
        c = p["connector"]
        section("Connector", ["  |  ".join(c["pins"]), c["note"], f"Source: {c['verified_by']}"])
    elif p["codec"]:
        section("Connector", ["No verified pin order. Identify the pins on your board before connecting."])
    if adapter:
        section("Adapter", [adapter["name"], "Levels: " + adapter["levels"], adapter["isolation"], adapter["note"]])
    if p["line"]:
        line = p["line"]
        section("Line settings", [f"{line['rate']} bit/s" + ("" if adapter and not adapter["serial"] else f", 8{line['parity']}1")])
    section("What it can show", p["reads"])
    section("Not available or still needed", p["missing"])
    section("Reset / recovery", ["Disabled. " + p["recovery"]["reason"]])
    section("Sources", [f"{s['url']}  ({s['licence']}): {s['used_for']}" for s in p["sources"]])
    return "\n".join(out).rstrip() + "\n"
