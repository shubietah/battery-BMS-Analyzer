"""battery-BMS-Analyzer — adapter-board firmware: detect, flash, verify, update.

The SMBus and OBI images are independent. Only adapter boards may be flashed.
Disconnect the battery pack first. See bms_obi for OBI image verification.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# packaged app: firmware/ sits next to the modules (PyInstaller --add-data); source checkout: ../firmware
DEFAULT_FW_DIR = next((d for d in (os.path.join(HERE, "firmware"), os.path.join(HERE, "..", "firmware"))
                       if os.path.exists(os.path.join(d, "manifest.json"))), os.path.join(HERE, "..", "firmware"))
BOARD_NAMES = {"uno": "Arduino Uno / Nano (ATmega328P)", "esp32c3": "ESP32-C3",
               "esp32c3_power": "ESP32-C3 power board (charge / discharge)"}
ADAPTER_BOARDS = ("uno", "esp32c3")        # SMBus bridge targets; esp32c3_power is the separate power-board image
FIRMWARE_OF = {"esp32c3_power": "power"}  # which firmware a board key must report; default "bridge"
NO_FLASH_ADAPTERS = ("cp2112", "mcp2221", "ev2400", "ev2300", "usbiss")  # fixed vendor firmware: nothing to flash

# (vid, pid) -> (board guess, note). CH340/FTDI are shared by many boards, so those are only a hint.
USB_IDS = {
    (0x2341, 0x0043): ("uno", "Arduino Uno"), (0x2341, 0x0001): ("uno", "Arduino Uno"),
    (0x2341, 0x0243): ("uno", "Arduino Uno R3"), (0x2A03, 0x0043): ("uno", "Arduino Uno clone"),
    (0x1A86, 0x7523): ("uno", "CH340 USB-serial (Uno/Nano clone — confirm)"),
    (0x0403, 0x6001): ("uno", "FTDI USB-serial (old Nano — confirm)"),
    (0x303A, 0x1001): ("esp32c3", "ESP32-C3 native USB"),
}


# ---- manifest + image integrity ---------------------------------------------------------------
def load_manifest(fw_dir=None):
    fw_dir = fw_dir or DEFAULT_FW_DIR
    with open(os.path.join(fw_dir, "manifest.json"), "r", encoding="utf-8") as f:
        m = json.load(f)
    m["_dir"] = fw_dir
    return m


def image_path(manifest, board):
    b = manifest["boards"].get(board)
    if not b:
        raise ValueError("no firmware image for %s is bundled with this build (build it with firmware/build_firmware.sh)" % board)
    return os.path.join(manifest["_dir"], "dist", b["file"])


def verify_image(manifest, board):
    """Refuse to flash a file whose SHA-256 does not match the manifest."""
    p = image_path(manifest, board)
    if not os.path.exists(p):
        raise ValueError("firmware image missing: %s" % p)
    digest = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if digest != manifest["boards"][board]["sha256"]:
        raise ValueError("firmware image checksum mismatch — refusing to flash %s" % os.path.basename(p))
    return p


# ---- version + update logic -------------------------------------------------------------------
def parse_version(line):
    """'V fwstudio-diy-bridge 2 uno' -> {'version': 2, 'board': 'uno'}.  Old v1 sketch: 'V fwstudio-diy-bridge 1'.
    Power board: 'V fwstudio-diy-power 1 esp32c3_power' -> the same plus 'firmware': 'power' (no key = bridge)."""
    m = re.match(r"^V\s+fwstudio-diy-(bridge|power)\s+(\d+)(?:\s+(\S+))?", (line or "").strip())
    if not m:
        return None
    v = {"version": int(m.group(2)), "board": m.group(3) or ""}
    if m.group(1) == "power":
        v["firmware"] = "power"
    return v


def update_state(installed, bundled):
    """installed: int or None (unknown/foreign firmware); bundled: int. -> 'up_to_date'|'update'|'newer'|'unknown'."""
    if installed is None:
        return "unknown"
    if installed < bundled:
        return "update"
    if installed > bundled:
        return "newer"
    return "up_to_date"


# ---- detect -----------------------------------------------------------------------------------
def list_ports():
    """Serial ports with a board guess. Needs pyserial; returns [] with a reason if it is missing."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return [], "pyserial is not installed (pip install pyserial)"
    out = []
    for p in list_ports.comports():
        guess, note = USB_IDS.get((p.vid, p.pid), (None, ""))
        out.append({"port": p.device, "desc": p.description or "", "vid": p.vid, "pid": p.pid,
                    "board": guess, "note": note})
    return out, ""


# ---- tools (avrdude / esptool) ----------------------------------------------------------------
def find_tool(name, extra_dirs=()):
    """Bundled tools/ dir next to the app first, then PATH. esptool also works as `python -m esptool`."""
    if name == "esptool" and getattr(sys,"frozen",False) and os.name=="nt":
        return [sys.executable, "--internal-esptool"]
    exe = name + (".exe" if os.name == "nt" else "")
    for d in list(extra_dirs) + [os.path.join(HERE, "tools"), os.path.join(HERE, "..", "tools")]:
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            conf=os.path.join(d,"avrdude.conf")
            if name=="avrdude" and os.path.isfile(conf):
                return [p,"-C",conf]
            return [p]
    w = shutil.which(name) or (shutil.which("esptool.py") if name == "esptool" else None)
    if w:
        return [w]
    if name == "esptool" and not getattr(sys, "frozen", False):
        try:
            import esptool  # noqa: F401
            return [sys.executable, "-m", "esptool"]
        except ImportError:
            pass
    return None


def fetch_esptool(runner=subprocess.run):
    """Install esptool from PyPI into the user's Python. ONLY called after the user agrees (network access)."""
    r = runner([sys.executable, "-m", "pip", "install", "--user", "esptool"], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


TOOL_HELP = {
    "avrdude": "avrdude is not installed. Linux `sudo apt install avrdude`; "
               "Windows: download from github.com/avrdudes/avrdude/releases and put avrdude.exe in the app's tools folder.",
    "esptool": "esptool is not installed. Click 'Fetch esptool' (pip install esptool) or run `pip install esptool`.",
}


# ---- flash ------------------------------------------------------------------------------------
def flash_argv(board, port, image, tool, baud=None):
    """Command line for one flash. `tool` is the argv prefix from find_tool()."""
    if board == "uno":
        # optiboot (Uno R3) = 115200; very old Nano bootloader = 57600 (pass baud=57600)
        return tool + ["-p", "atmega328p", "-c", "arduino", "-P", port, "-b", str(baud or 115200),
                       "-D", "-U", "flash:w:%s:i" % image]
    if board in ("esp32c3", "esp32c3_power"):
        # merged image written at 0x0
        return tool + ["--chip", "esp32c3", "--port", port, "--baud", str(baud or 460800), "write_flash", "0x0", image]
    raise ValueError("unsupported board: %s" % board)


def describe(board, port):
    return "Flash OUR bridge firmware to the %s on port %s?\nOnly the adapter board is written — disconnect any battery pack first." % (
        BOARD_NAMES.get(board, board), port)


def flash(manifest, board, port, confirm, tool=None, baud=None, runner=None, on_line=None):
    """Flash the bundled image. Returns {'ok': bool, 'argv': [...], 'log': str}. Never runs without confirm=True."""
    if confirm is not True:
        raise PermissionError("flashing needs explicit confirmation (confirm=True) showing the board and port")
    if not port or board not in BOARD_NAMES:
        raise ValueError("choose a board and a port first")
    image = verify_image(manifest, board)
    tool = tool or find_tool(manifest["boards"][board]["tool"])
    if not tool:
        raise FileNotFoundError(TOOL_HELP[manifest["boards"][board]["tool"]])
    argv = flash_argv(board, port, image, tool, baud)
    runner = runner or _stream
    rc, log = runner(argv, on_line)
    return {"ok": rc == 0, "argv": argv, "log": log, "rc": rc}


def _stream(argv, on_line=None):
    env=os.environ.copy()
    if argv[:2] == [sys.executable, "--internal-esptool"]:
        env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    p = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    log = []
    for line in p.stdout:
        log.append(line)
        if on_line:
            on_line(line.rstrip())
    return p.wait(), "".join(log)


# ---- read back the version (verify) -----------------------------------------------------------
def read_version(port, opener=None, settle=2.0, baud=115200):
    """Send 'V' to the board and parse the reply. Opening the serial port resets Uno-class boards, so wait
    `settle` seconds for the bootloader to hand over before talking. Returns parse_version() or None."""
    if opener is None:
        import serial  # pyserial
        opener = lambda: serial.Serial(port, baud, timeout=1)
    ser = opener()
    try:
        time.sleep(settle)
        try:
            ser.reset_input_buffer()
        except Exception:
            pass
        for _ in range(3):
            ser.write(b"V\n")
            line = ser.readline().decode("ascii", "replace").strip()
            v = parse_version(line)
            if v:
                return v
        return None
    finally:
        try:
            ser.close()
        except Exception:
            pass


def flash_and_verify(manifest, board, port, confirm, **kw):
    """Flash, then read the version back and check it equals the bundled version (never assume success)."""
    opener = kw.pop("opener", None)
    settle = kw.pop("settle", 2.0)
    res = flash(manifest, board, port, confirm, **kw)
    want = manifest["boards"][board]["version"]
    res["want"] = want
    res["got"] = None
    if res["ok"]:
        v = read_version(port, opener=opener, settle=settle)
        res["got"] = v
        res["verified"] = bool(v and v["version"] == want and (not v["board"] or v["board"] == board)
                               and v.get("firmware", "bridge") == FIRMWARE_OF.get(board, "bridge"))
    else:
        res["verified"] = False
    return res
