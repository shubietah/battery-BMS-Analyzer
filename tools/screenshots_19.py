"""Screenshots of the 1.9 screens for review. Linux + X display + ImageMagick `import`.

    python3 tools/screenshots_19.py OUTDIR [WIDTHxHEIGHT]

The CP2112 page is driven by the mock HID transport from tests/test_cp2112_recovery.py (no real adapter), and the
global catalogue by the signed test fixture (no network). Both are labelled as such in the file names.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("BMS_THEME", "dark")
os.environ["APPDATA"] = tempfile.mkdtemp()          # clean settings: sharing not set up yet
os.environ["FWSTUDIO_BMS_FAKE"] = ""
import bms_app  # noqa: E402
import fw_contrib as fc  # noqa: E402
from test_cp2112_recovery import FakeHid  # noqa: E402
from test_fw_contrib import Resp, FIX, DYSON  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else "screens-1.9"
size = sys.argv[2] if len(sys.argv) > 2 else "1280x860"
os.makedirs(out, exist_ok=True)
root = tk.Tk()
root.geometry(size + "+0+0")
app = bms_app.App(root)


def settle(sec=0.6):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def shot(name, window=None):
    settle()
    path = os.path.join(out, name + ".png")
    if window is not None:
        subprocess.run(["import", "-window", str(window.winfo_id()), path], check=True)
    else:
        subprocess.run(["import", "-window", "root", "-crop", size + "+0+0", path], check=True)
    print(path)


settle(1.0)
values = list(app._adapter_cb.cget("values"))
app.go(app.connection_setup_page if hasattr(app, "connection_setup_page") else app.adapter_recovery)
shot("01-connection-adapter-list-no-simulator")
page = app.adapter_recovery
app.go(page)
page._hid = FakeHid()
page.scan()
page.devices.selection_set("0")
settle(0.3)
page.inspect()
settle(1.0)
page.voltage()
settle(1.0)
page.c_action.set("out")
page.c_id.set("20")
page.c_payload.set("00")
page.console()
settle(1.0)
shot("02-cp2112-recovery-center-MOCK-transport")
app.global_lookup({"manufacturer": "SANYO", "battery_model": "AS16B5J", "firmware_version": "2.2"})
app.go(app.preferences_page)
app.refresh_share_status()
shot("03-preferences-global-library-card")
import contrib_ui  # noqa: E402
d = contrib_ui.ConsentDialog(root)
d.geometry("+80+60")
shot("04-consent-dialog-unticked", d)
d.agree.set(True)
d._toggle()
shot("05-consent-dialog-ticked", d)
d.destroy()
ctl = app.contrib
with mock.patch.object(ctl, "ask_consent"):
    ctl.on_library_add(DYSON, {"kind": "Community image", "model": "Dyson V6 (PCB 61462)", "file": "FW-Dyson-BMS_V1.hex"})
    ctl.on_library_add(bytes(range(256)) * 32, {"kind": "Data flash / EEPROM", "model": "bq40z50 pack", "file": "pack-df.bin"})
fc.set_consent(True)
with mock.patch.object(ctl, "kick"):
    ctl.queue_existing()
w = ctl.open_status()
w.geometry("+40+40")
shot("06-sharing-and-uploads-status", w)
w.destroy()
cache = Path(tempfile.mkdtemp()) / "c.json"
cat = fc.Catalog(opener=lambda url, timeout=None: Resp(200, FIX["signed"]), cache=cache,
                 keys={FIX["key_id"]: FIX["public_key"]})
cw = contrib_ui.CatalogWindow(root, "dyson", catalog=cat)
cw.geometry("+40+40")
settle(1.0)
shot("07-global-catalogue-signed-TEST-fixture", cw)
cw.destroy()
app.go(app.fw_library)
shot("08-firmware-library-page")
root.geometry("900x860+0+0")
settle(0.8)
app.go(page)
subprocess.run(["import", "-window", "root", "-crop", "900x860+0+0", os.path.join(out, "09-narrow-cp2112.png")], check=True)
print("done")
root.destroy()
