"""Known SWD probe setup. This module only handles programmer firmware; never accesses a battery."""
import hashlib
import json
import os
import urllib.request

from hw_firmware import DEFAULT_FW_DIR


def manifest():
    with open(os.path.join(DEFAULT_FW_DIR, "swd", "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def device(key, data=None):
    data = manifest() if data is None else data
    for row in data["devices"]:
        if row["id"] == key:
            return row
    raise ValueError("Unknown programmer")


def verify(data, key, catalog=None):
    """Only accept the pinned release image and exact board variant."""
    fw = device(key, catalog)["firmware"]
    if fw is None:
        raise ValueError("No universal firmware exists for unidentified DAPLink clones")
    if len(data) != fw["size"] or hashlib.sha256(data).hexdigest() != fw["sha256"]:
        raise ValueError("Image does not match the official image for the selected board")
    return fw["name"]


def verify_file(path, key):
    fw = device(key)["firmware"]
    if fw is None:
        raise ValueError("No generic firmware for this programmer")
    with open(path, "rb") as f:
        data = f.read(fw["size"] + 1)
    return verify(data, key)


def download(key, opener=None):
    """Fetch exactly the pinned UF2, with a bounded read and hash validation."""
    fw = device(key)["firmware"]
    if fw is None:
        raise ValueError("No generic firmware for this programmer")
    opener = urllib.request.urlopen if opener is None else opener
    with opener(fw["url"], timeout=15) as response:
        data = response.read(fw["size"] + 1)
    verify(data, key)
    return data


def save_verified(path, key, data):
    """Export to the user's ordinary file folder. Never overwrite an existing file."""
    verify(data, key)
    with open(path, "xb") as f:
        f.write(data)
    return path


def guide(key):
    row = device(key)
    if key == "cmsis-dap":
        return ("USB CMSIS-DAP / DAPLink: use the existing factory firmware. Confirm SWD, 3.3 V "
                "logic and documented header pinout. Generic clones have different MCUs and bootloaders; "
                "do not install a Pico UF2 or a random DAPLink image. For Windows 7 prefer CMSIS-DAP v1 "
                "(USB HID) if available. Use OpenOCD with a compatible SAMD20 target configuration.")
    return (row["name"] + "\nOfficial Raspberry Pi Debug Probe UF2: " + row["firmware"]["name"] +
            "\nDisconnect all target wires before installing probe firmware. Hold BOOTSEL while plugging in "
            "the Pico, check the correct board and copy the verified UF2 file using File Explorer "
            "(the app does not write to the programmer or battery).\n"
            "Pico debugprobe output: GP2 SWCLK, GP3 SWDIO, GP1 optional reset, GND reference. "
            "Verify the exact target board and its logic voltage before connecting; do not feed power "
            "from the Pico to a battery. OpenOCD handles the external probe; Windows 7 driver "
            "compatibility and physical hardware are not yet validated.")
