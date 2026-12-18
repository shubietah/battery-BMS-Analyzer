#!/usr/bin/env python3
"""Regenerate RELEASE_NOTES.md (the release body) from README.md: same content, absolute links/images so it renders
on the Releases page. Run after editing README.md:  python3 docs/make_release_notes.py [tag]"""
import os, sys
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
tag = sys.argv[1] if len(sys.argv) > 1 else "v0.1.0"
base = "https://github.com/shubietah/battery-BMS-Analyzer"
r = open(os.path.join(root, "README.md"), encoding="utf-8").read()
r = r.replace("](docs/img/", "](%s/raw/main/docs/img/" % base)
r = r.replace("](docs/HARDWARE.md)", "](%s/blob/main/docs/HARDWARE.md)" % base)
r = r.replace("](LICENSE)", "](%s/blob/main/LICENSE)" % base)
r = r.replace("(../../releases)", "(%s/releases)" % base)
head = ("**%s.** Downloads below (attached by the release workflow): `battery-BMS-Analyzer.exe` (Windows), "
        "`battery-BMS-Analyzer-linux-x86_64.tar.gz` (Linux) and the Arduino Uno bridge firmware `bridge_uno.hex`. "
        "*What could not be built by hand:* the ESP32-C3 firmware image (source included, needs the ESP32 toolchain) "
        "and any signed installer. Nothing has been bench-tested on real adapters or packs yet — see \"Implemented vs "
        "needs hardware\" below.\n\n---\n\n" % tag)
open(os.path.join(root, "RELEASE_NOTES.md"), "w", encoding="utf-8").write(head + r)
print("RELEASE_NOTES.md written for", tag)
