"""Dyson view of the app's private firmware library (firmware_library.py) on the technician's own computer.

The public app bundles only open firmware it may redistribute (tinfever FU-Dyson-BMS, GPL-3). Dyson's own
firmware and EEPROM images are Dyson's code and data, so they are never bundled: the owner imports their own
copies once into the private firmware library (the same store as Firmware library in the app), where they are
kept by SHA-256 and offered next to the open firmware in the Dyson picker. The app never flashes; choosing a
file copies it out to a working folder and shows the PICkit or OpenOCD step.
"""
import hashlib
import os
import re

import bms_dyson as dyson

MODELS = ("V6 / V7 / V8 (PIC16LF1847)", "V10 (SAMD20)", "V11 / V15 (SAMD20)", "V12 toggle (SAMD20)")
KINDS = ("stock firmware", "stock EEPROM image", "open firmware", "other")


def default_dir():
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return os.path.join(docs if os.path.isdir(docs) else home, "Shubietah BMS firmware", "Dyson")


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def model_of(section, entry):
    """Which pack family a manifest entry belongs to."""
    text = " ".join(entry.get("packs", [])) + " " + entry.get("model", "") + " " + entry.get("chip", "") + \
        " " + entry.get("name", "") + " " + entry.get("note", "")
    if "PIC" in text or section == "stock_eeprom" or "V6" in text or "V7" in text or "V8" in text:
        return MODELS[0]
    if re.search(r"\bV12\b", text):
        return MODELS[3]
    if "V10" in text:
        return MODELS[1]
    return MODELS[2]


FL_KIND = {"stock firmware": "Controller image", "stock EEPROM image": "Data flash / EEPROM",
           "open firmware": "Community image", "other": "Donor"}
CHIP = {MODELS[0]: "PIC16LF1847", MODELS[1]: "SAMD20", MODELS[2]: "SAMD20", MODELS[3]: "ATSAMD20E15"}
SOURCE = "Imported in the Dyson firmware picker"


def _kind_of(row):
    back = {v: k for k, v in FL_KIND.items()}
    return back.get(row.get("kind"), "other")


def _model_of_row(row):
    text = " ".join(str(row.get(k, "")) for k in ("model", "chip", "board"))
    if row.get("model") in ("Dyson " + m for m in MODELS):
        return row["model"][len("Dyson "):]
    if "dyson" not in text.lower():
        return None
    return model_of("library", {"model": text})


class Library:
    def __init__(self, store=None, manifest=None, folder=None):
        if store is None:
            import firmware_library
            store = firmware_library.Library()
        self.store = store
        self.folder = folder or default_dir()      # where a chosen file is copied out for the PICkit / OpenOCD
        self.manifest = dyson.manifest() if manifest is None else manifest

    def import_file(self, path, model=None, kind=None, label="", expected=""):
        """Add a file to the private firmware library. Known files are labelled from the manifest; unknown ones
        need the model and kind the technician chose. Returns the library entry."""
        if os.path.getsize(path) > 1024 * 1024:
            raise ValueError("Too large for a Dyson BMS firmware or EEPROM file")
        digest = _sha(path)
        if expected and digest != expected:
            raise ValueError("Source changed; no record imported")
        section, entry = dyson.known(digest, None, self.manifest)
        if section is None:
            try:
                with open(path, encoding="ascii", errors="ignore") as f:
                    text = f.read()
                if text.lstrip().startswith(":"):
                    eeprom = dyson.eeprom_from_hex(text)
                    section, entry = dyson.known(None, hashlib.sha256(eeprom).hexdigest(), self.manifest)
            except ValueError:
                pass
        if section:
            model = model_of(section, entry)
            kind = {"firmware": "open firmware", "stock_eeprom": "stock EEPROM image"}.get(section, kind or "stock firmware")
            label = label or entry.get("name") or entry.get("project", "")
        if model not in MODELS or kind not in KINDS:
            raise ValueError("Choose the pack family and what the file is")
        label = label or os.path.basename(path)
        for row in self.store.rows():
            if row["sha256"] == digest and _model_of_row(row) == model:
                return self._entry(row)
        self.store.add(path, {"model": "Dyson " + model, "chip": CHIP[model], "version": label,
                              "kind": FL_KIND[kind], "source": SOURCE + (" • recognised" if section else "")}, observed=digest)
        row = next(r for r in self.store.rows() if r["sha256"] == digest)
        return self._entry(row)

    def _entry(self, row):
        return {"label": row.get("version") or row.get("file", ""), "model": _model_of_row(row),
                "kind": _kind_of(row), "sha256": row["sha256"], "record": row["id"],
                "known": "recognised" in row.get("source", ""), "file": row.get("file", ""),
                "path": None, "bundled": False}

    def releases(self, model):
        """Published release assets, not locally installed files."""
        return [dict(asset, project=entry["project"], release=entry["release"],
                     source=entry["source"], model=model)
                for entry in self.manifest.get("firmware", [])
                if model_of("firmware", entry) == model
                for asset in entry.get("assets", [])]

    def references(self, model):
        """Research links only; never return these as firmware choices."""
        return [entry for entry in self.manifest.get("research", [])
                if any(pack in model.split(" (")[0].split(" / ") for pack in entry["packs"])]

    def import_release(self, path, asset):
        """Import a selected upstream download; reject unexpected length or publisher digest."""
        if asset not in self.releases(asset.get("model")):
            raise ValueError("Unknown release asset")
        if os.path.getsize(path) != asset["size"]:
            raise ValueError("File length does not match published release metadata")
        digest = _sha(path)
        if asset.get("sha256") and digest != asset["sha256"]:
            raise ValueError("Publisher SHA-256 mismatch; no file imported")
        label = "%s %s / %s (%s)" % (asset["project"], asset["release"], asset["name"],
                     "publisher SHA-256 matched" if asset.get("sha256") else "publisher SHA-256 unavailable")
        return self.import_file(path, asset["model"], "open firmware", label, expected=digest)

    def choices(self, model):
        """Everything the picker offers for one pack family: bundled open firmware first, then the private
        library. A stored file whose bytes no longer match its checksum is dropped."""
        out = []
        for entry in self.manifest.get("firmware", []):
            if entry.get("bundled") and model_of("firmware", entry) == model:
                import hw_firmware
                path = os.path.join(hw_firmware.DEFAULT_FW_DIR, "dyson", entry["file"])
                if os.path.exists(path) and _sha(path) == entry["sha256"]:
                    out.append({"label": "%s %s (bundled, %s)" % (entry["project"], entry["release"], entry["licence"].split(";")[0]),
                                "kind": "open firmware", "path": path, "sha256": entry["sha256"], "bundled": True})
        seen = set()
        for row in sorted(self.store.rows(), key=lambda r: (r.get("version") or r.get("file", "")).lower()):
            if _model_of_row(row) != model or row["sha256"] in seen:
                continue
            try:
                self.store.fetch(row["sha256"])
            except ValueError:
                continue
            seen.add(row["sha256"])
            item = self._entry(row)
            item["label"] = "%s (%s, your library%s)" % (item["label"], item["kind"], ", recognised" if item["known"] else "")
            out.append(item)
        return out

    def ready(self, choice):
        """Copy a library file out to the working folder so the PICkit or OpenOCD can open it."""
        if "publisher SHA-256 unavailable" in choice.get("label", ""):
            raise ValueError("Unverified upstream file is for reference only; independently validate it before any programmer use.")
        if choice.get("path"):
            return choice
        os.makedirs(self.folder, exist_ok=True)
        target = os.path.join(self.folder, choice["sha256"][:12] + "-" + os.path.basename(choice["file"] or "image.bin"))
        if not (os.path.exists(target) and _sha(target) == choice["sha256"]):
            if os.path.exists(target):
                os.remove(target)
            self.store.export(choice["sha256"], target)
        return dict(choice, path=target)


def steps_for(choice, model):
    """What to do with the chosen file. The app itself never flashes."""
    lines = ["Selected: " + choice["label"], "File: " + choice["path"], "SHA-256: " + choice["sha256"], ""]
    if model == MODELS[3]:
        lines += ["V12 toggle build: require an exact ATSAMD20E15, BQ7693003 at 0x08 and 7S board.",
                  "Not a V11/V15 momentary-trigger image. LPC804 and V10 boards are excluded.",
                  "Experimental firmware, physical verification pending. Review the upstream board and SWD documentation; preserve the original where readable. Nothing was written."]
        return "\n".join(lines)
    if choice["kind"] == "stock EEPROM image":
        lines.append("This is EEPROM data, not program code. Use it with Restore backup… (EEPROM only), then Verify "
                     "read-back… Same PCB number only.")
    elif model == MODELS[0]:
        lines += ["PICkit 3 Programmer App v3.10, PIC16LF1847, target not powered by the PICkit, board awake:",
                  "Import this file → Write. Keep your EEPROM backup first. Writing program memory replaces Dyson's "
                  "firmware for good unless this file is itself a stock image you trust."]
    else:
        lines += ["SWD probe + OpenOCD. The SAMD20's security bit forces a chip-erase first, which removes the current "
                  "firmware for good:",
                  '  openocd -f <openocd_samd20 .cfg for your probe> -c "init; reset halt; at91samd chip-erase"',
                  '  openocd -f <same .cfg> -c "program \\"%s\\" verify reset exit"' % choice["path"],
                  "An S-record (.mot/.s19) or ELF carries its addresses; a .bin needs the address 0x0.",
                  "If the image also holds data at 0x804000 (the SAMD20 user row), OpenOCD writes that separately "
                  "(at91samd userrow); check before writing it."]
    lines.append("The app does not flash. Nothing was written.")
    return "\n".join(lines)
