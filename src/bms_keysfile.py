"""battery-BMS-Analyzer — editable keys file (keys.ini).

A plain-text file the owner can edit by hand AND the app can write to. It is LOCAL ONLY: it is never bundled with
the app, never uploaded, and is in .gitignore. It holds only keys YOU already have / enter yourself — there is no
shipped or harvested list. The template (keys.ini.example) contains no keys.

Format — one row per line:

    <chip>[:<pack id or serial>] = <unseal key> [, <full-access key>]

    # comment            ; comment
    bq40z50:PACK-SN12345 = 0414 3672 , FFFF FFFF
    tibqcustom:LAPTOP-A  = 1234 5678

* <chip> is a profile id from the Chips tab (bq40z50, tibqcustom). <pack id> is optional; a row without one is the
  default for that chip.  Lookup prefers the exact chip:pack row, then the chip-only row.
* A key is two 16-bit hex words written with a space ("0414 3672") or joined ("04143672"). The comma separates the
  unseal key from the full-access key, so do not use commas inside a key.
* Bad lines are reported (with their line number) and skipped; they never stop the app.
The file is plain text: keep it out of shared folders and never commit it.
"""
import os
import sys

import bms_core as core

HEADER = """\
# battery-BMS-Analyzer — YOUR OWN keys. Local file: never uploaded, never shipped, never commit it.
# One row per line:   <chip>[:<pack id or serial>] = <unseal key> [, <full-access key>]
# Example (not a real key):   tibqcustom:MY-PACK-01 = 1234 5678 , 9ABC DEF0
# Keys are two 16-bit hex words. Only put keys here that you are authorised to hold.
# Lines starting with # or ; are comments. You can edit this file in any text editor, then press Reload in the app.
"""


def app_dir():
    """Folder next to the app: the exe's folder when packaged, otherwise the project folder (parent of src/)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def default_path():
    """BMS_KEYS_FILE env var wins; else keys.ini next to the app; if that folder is not writable, the user config dir."""
    env = os.environ.get("BMS_KEYS_FILE")
    if env:
        return env
    p = os.path.join(app_dir(), "keys.ini")
    if os.path.exists(p) or os.access(app_dir(), os.W_OK):
        return p
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "battery-BMS-Analyzer", "keys.ini")


def _split(line):
    left, eq, right = line.partition("=")
    if not eq:
        raise ValueError("expected  chip[:pack id] = unseal key [, full-access key]")
    chip, _, pack = left.strip().partition(":")
    chip, pack = chip.strip().lower(), pack.strip()
    if not chip:
        raise ValueError("missing chip id before '='")
    words = [w.strip() for w in right.split(",")]
    if len(words) > 2:
        raise ValueError("too many commas: write  unseal key , full-access key  (words inside a key use a space)")
    unseal, full = words[0], (words[1] if len(words) == 2 else "")
    if not unseal:
        raise ValueError("missing unseal key")
    core.parse_key(unseal)            # raises ValueError with a clear message
    if full:
        core.parse_key(full)
    return {"chip": chip, "pack_id": pack, "unseal": unseal, "full": full}


def parse(text):
    """-> (entries, errors). errors: [(line number, message, line text)]. Never raises on bad content."""
    entries, errors = [], []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        try:
            entries.append(_split(line))
        except ValueError as e:
            errors.append((n, str(e), raw))
    return entries, errors


def load(path):
    """-> (entries, errors). A missing file is simply empty."""
    if not os.path.exists(path):
        return [], []
    with open(path, "r", encoding="utf-8-sig") as f:
        return parse(f.read())


def find(entries, chip, pack_id=""):
    chip, pack_id = (chip or "").lower(), (pack_id or "").strip()
    if pack_id:
        for e in entries:
            if e["chip"] == chip and e["pack_id"].lower() == pack_id.lower():
                return e
    for e in entries:
        if e["chip"] == chip and not e["pack_id"]:
            return e
    return None


def _row(chip, pack_id, unseal, full):
    left = chip.lower() + (":" + pack_id.strip() if pack_id.strip() else "")
    return "%s = %s%s" % (left, unseal.strip(), (" , " + full.strip()) if full and full.strip() else "")


def upsert(path, chip, unseal, full="", pack_id=""):
    """Add or replace ONE row, leaving every comment and other row exactly as the owner wrote it."""
    core.parse_key(unseal)
    if full and full.strip():
        core.parse_key(full)
    new = _row(chip, pack_id, unseal, full)
    lines = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    else:
        lines = HEADER.splitlines()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    key = (chip.lower(), pack_id.strip().lower())
    replaced = False
    for i, raw in enumerate(lines):
        s = raw.strip()
        if not s or s[0] in "#;":
            continue
        try:
            e = _split(s)
        except ValueError:
            continue
        if (e["chip"], e["pack_id"].lower()) == key:
            lines[i] = new
            replaced = True
            break
    if not replaced:
        lines.append(new)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return "replaced" if replaced else "added"


def remove(path, chip, pack_id=""):
    """Delete ONE row (comments and other rows untouched). Returns True if a row was removed."""
    if not os.path.exists(path):
        return False
    with open(path, "r", encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    key = (chip.lower(), pack_id.strip().lower())
    for i, raw in enumerate(lines):
        s = raw.strip()
        if not s or s[0] in "#;":
            continue
        try:
            e = _split(s)
        except ValueError:
            continue
        if (e["chip"], e["pack_id"].lower()) == key:
            del lines[i]
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(tmp, path)
            return True
    return False
