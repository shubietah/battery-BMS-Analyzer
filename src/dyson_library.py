"""Local Dyson firmware library on the technician's own computer.

The public app bundles only open firmware it may redistribute (tinfever FU-Dyson-BMS, GPL-3). Dyson's own
firmware and EEPROM images are Dyson's code and data, so they are never bundled: the owner imports their own
copies once, they are kept in a private folder on this computer, recognised by SHA-256, and offered next to the
open firmware in the picker. The app never flashes; the picker hands the chosen file to the PICkit or OpenOCD step.
"""
import hashlib
import json
import os
import shutil
import time

import bms_dyson as dyson

MODELS = ("V6 / V7 / V8 (PIC16LF1847)", "V10 (SAMD20)", "V11 / V15 (SAMD20)")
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
    if "V10" in text:
        return MODELS[1]
    return MODELS[2]


class Library:
    def __init__(self, folder=None, manifest=None):
        self.folder = folder or default_dir()
        self.manifest = dyson.manifest() if manifest is None else manifest
        self.index_path = os.path.join(self.folder, "library.json")

    def _load(self):
        try:
            with open(self.index_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self, index):
        os.makedirs(self.folder, exist_ok=True)
        tmp = self.index_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(index, f, indent=1)
        os.replace(tmp, self.index_path)

    def import_file(self, path, model=None, kind=None, label=""):
        """Copy a file into the private library. Known files are labelled from the manifest; unknown ones need
        the model and kind the technician chose. Returns the library entry."""
        if os.path.getsize(path) > 1024 * 1024:
            raise ValueError("Too large for a Dyson BMS firmware or EEPROM file")
        digest = _sha(path)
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
        os.makedirs(self.folder, exist_ok=True)
        name = digest[:12] + "-" + os.path.basename(path)
        target = os.path.join(self.folder, name)
        if not os.path.exists(target):
            shutil.copy2(path, target)
        if _sha(target) != digest:
            raise IOError("The copy in the library does not match the original")
        index = self._load()
        index[digest] = {"file": name, "original": os.path.basename(path), "model": model, "kind": kind,
                         "label": label or os.path.basename(path), "known": bool(section),
                         "imported": time.strftime("%Y-%m-%d %H:%M")}
        self._save(index)
        return dict(index[digest], sha256=digest, path=target)

    def remove(self, digest):
        index = self._load()
        item = index.pop(digest, None)
        if item:
            try:
                os.remove(os.path.join(self.folder, item["file"]))
            except OSError:
                pass
            self._save(index)

    def choices(self, model):
        """Everything the picker offers for one pack family: bundled open firmware first, then the library.
        Library files whose checksum no longer matches are dropped."""
        out = []
        for entry in self.manifest.get("firmware", []):
            if entry.get("bundled") and model_of("firmware", entry) == model:
                import hw_firmware
                path = os.path.join(hw_firmware.DEFAULT_FW_DIR, "dyson", entry["file"])
                if os.path.exists(path) and _sha(path) == entry["sha256"]:
                    out.append({"label": "%s %s (bundled, %s)" % (entry["project"], entry["release"], entry["licence"].split(";")[0]),
                                "kind": "open firmware", "path": path, "sha256": entry["sha256"], "bundled": True})
        for digest, item in sorted(self._load().items(), key=lambda kv: kv[1]["label"]):
            if item["model"] != model:
                continue
            path = os.path.join(self.folder, item["file"])
            if os.path.exists(path) and _sha(path) == digest:
                out.append({"label": "%s (%s, your library%s)" % (item["label"], item["kind"],
                                                                   ", recognised" if item["known"] else ""),
                            "kind": item["kind"], "path": path, "sha256": digest, "bundled": False})
        return out


def steps_for(choice, model):
    """What to do with the chosen file. The app itself never flashes."""
    lines = ["Selected: " + choice["label"], "File: " + choice["path"], "SHA-256: " + choice["sha256"], ""]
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
