"""Fetch the published ESP32-C3 bridge image for a local Windows 7 build and check it against SHA256SUMS.txt.
The bridge firmware is built from source on Linux; a Windows 7 PC cannot run that toolchain.
The repository is private, so this needs a GitHub token in GH_TOKEN (read access is enough).
Without one, download bridge_esp32c3.bin from the release page into firmware\\dist yourself.
Usage: python build/win7_firmware.py [tag]   (default: v + VERSION)"""
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/shubietah/battery-BMS-Analyzer/releases/tags/"
NAME = "bridge_esp32c3.bin"


def get(url, token, accept):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": accept,
                                               "User-Agent": "battery-BMS-Analyzer-win7-build"})
    with urllib.request.urlopen(req, timeout=60) as stream:
        return stream.read()


def main(argv):
    tag = argv[1] if len(argv) > 1 else "v" + (ROOT/"VERSION").read_text().strip()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Set GH_TOKEN, or download %s from the %s release page into firmware\\dist and run the build again." % (NAME, tag))
    try:
        assets = {a["name"]: a["url"] for a in json.loads(get(API + tag, token, "application/vnd.github+json"))["assets"]}
        sums = get(assets["SHA256SUMS.txt"], token, "application/octet-stream").decode("ascii")
        image = get(assets[NAME], token, "application/octet-stream")
    except (OSError, KeyError, ValueError) as exc:
        sys.exit("Could not download %s from release %s (%s). Give an existing release tag, e.g. v1.5.3." % (NAME, tag, exc))
    expected = next((line.split()[0] for line in sums.splitlines() if line.strip().endswith(NAME)), None)
    if expected is None or hashlib.sha256(image).hexdigest() != expected.lower():
        sys.exit("Checksum mismatch for %s in release %s" % (NAME, tag))
    (ROOT/"firmware"/"dist"/NAME).write_bytes(image)
    print("Bridge image from", tag, "verified:", expected)


if __name__ == "__main__":
    main(sys.argv)
