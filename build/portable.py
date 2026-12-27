"""Build a single-file desktop release. Fetch official AVR tools on the Windows build host only."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import zipfile

os.chdir(Path(__file__).resolve().parents[1])
win = sys.platform == "win32"
options = ["--clean","--noconfirm","--onefile","--name","battery-BMS-Analyzer","--paths","src",
           "--hidden-import","statistics","--hidden-import","hid","--hidden-import","serial.tools.list_ports"]
for source, target in (("VERSION","."),("data","data"),("firmware/dist","firmware/dist"),("firmware/manifest.json","firmware"),
                       ("firmware/dyson","firmware/dyson"),("firmware/swd","firmware/swd"),("docs/visual-help","docs/visual-help")):
    options.extend(["--add-data",source+os.pathsep+target])
if win:
    options.extend(["--windowed","--version-file","build/windows_version.txt","--hidden-import","win32com.client"])
    # Resolve the pinned AVR tool from the Arduino Boards Manager index.
    index = "https://downloads.arduino.cc/packages/package_index.json"
    with urllib.request.urlopen(index,timeout=60) as stream:
        packages=json.load(stream)["packages"]
    package=next(p for p in packages if p["name"]=="arduino")
    tool=next(t for t in package["tools"] if t["name"]=="avrdude" and t["version"]=="6.3.0-arduino17")
    asset=next(a for a in tool["systems"] if "mingw" in a["host"])
    if not asset["url"].startswith("https://downloads.arduino.cc/"):
        raise RuntimeError("Unexpected Arduino archive origin")
    with urllib.request.urlopen(asset["url"], timeout=60) as stream:
        content=stream.read()
    if "SHA-256:"+hashlib.sha256(content).hexdigest()!=asset["checksum"]:
        raise RuntimeError("AVR tool checksum mismatch")
    tools=Path("build/portable-tools")
    tools.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for item in z.namelist():
            name=Path(item).name
            if name.lower() in ("avrdude.exe","avrdude.conf","copying","license") or name.lower().endswith(".dll"):
                (tools/name).write_bytes(z.read(item))
    for name in ("avrdude.exe","avrdude.conf"):
        if not (tools/name).is_file():
            raise RuntimeError("AVR archive incomplete")
    options.extend(["--add-data",str(tools)+os.pathsep+"tools"])
    options.extend(["--collect-all","esptool"])
    options.extend(["--copy-metadata","esptool"])
subprocess.run([sys.executable,"-m","PyInstaller",*options,"src/bms_app.py"],check=True)
