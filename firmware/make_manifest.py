#!/usr/bin/env python3
"""Write firmware/manifest.json from the files actually present in firmware/dist (never lists a missing image)."""
import hashlib, json, os, re
here = os.path.dirname(os.path.abspath(__file__))
proto = open(os.path.join(here, "common", "bridge_proto.h")).read()
ver = int(re.search(r"#define\s+BRIDGE_FW_VERSION\s+(\d+)", proto).group(1))
BOARDS = {
    "uno": {"name": "Arduino Uno / Nano (ATmega328P)", "file": "bridge_uno.hex", "tool": "avrdude", "needs_level_shifter": True},
    "esp32c3": {"name": "ESP32-C3", "file": "bridge_esp32c3.bin", "tool": "esptool", "needs_level_shifter": False},
}
out = {"firmware": "fwstudio-diy-bridge", "version": ver, "boards": {}}
for k, b in BOARDS.items():
    p = os.path.join(here, "dist", b["file"])
    if os.path.exists(p):
        d = dict(b); d["sha256"] = hashlib.sha256(open(p, "rb").read()).hexdigest(); d["version"] = ver
        out["boards"][k] = d
json.dump(out, open(os.path.join(here, "manifest.json"), "w"), indent=2)
print("manifest.json:", {k: v["version"] for k, v in out["boards"].items()})
