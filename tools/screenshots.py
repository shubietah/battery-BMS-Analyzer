"""Capture real screenshots of the running app (simulated pack) for visual review.

Usage (Linux, X display with ImageMagick `import`):  python3 tools/screenshots.py OUTDIR [WIDTHxHEIGHT]
Every value shown comes from the built-in simulator; nothing is drawn by this script.
"""
import os
import subprocess
import sys
import time
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
os.environ.setdefault("BMS_THEME", "dark")
import bms_app  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else "screenshots"
size = sys.argv[2] if len(sys.argv) > 2 else "1280x860"
os.makedirs(out, exist_ok=True)
root = tk.Tk()
root.geometry(size + "+0+0")
app = bms_app.App(root)
root.geometry(size + "+0+0")


def settle(sec=0.6):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def shot(name):
    settle()
    path = os.path.join(out, name + ".png")
    subprocess.run(["import", "-window", "root", "-crop", size + "+0+0", path], check=True)
    print(path)


settle(1.0)
shot("01-overview-not-connected")
app.connect()
settle(0.5)
app.do_read()
end = time.time() + 6
while time.time() < end and not app.reg_rows:
    settle(0.2)
settle(1.0)
if os.environ.get("SHOT_FAULTS", "1") == "1":
    app.read_faults()          # Battery service > Reset & recovery > Read faults (simulator answers TI status reads)
settle(1.0)
PAGES = (("02-overview-simulated", "dashboard_page"), ("03-connection-setup", "connection_page"),
         ("04-service-cell-replacement", "wizard_page"), ("05-service-lock-security", "service_page"),
         ("06-service-reset-recovery", "reset_page"), ("07-service-calibration", "calibrate_page"),
         ("08-service-advanced", "dflash_page"), ("09-firmware-studio", "studio_page"),
         ("10-firmware-library-updates", "updates_page"), ("11-firmware-library", "fw_library"),
         ("12-help", "help_page"), ("13-diagnostics-registers", "register_page"))
for name, attr in PAGES:
    app.go(getattr(app, attr))
    shot(name)
for extra in sys.argv[3:]:
    app.go(getattr(app, extra))
    shot("x-" + extra)
root.destroy()
