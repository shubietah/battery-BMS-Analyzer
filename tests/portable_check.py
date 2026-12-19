"""Launch the single artifact in an otherwise empty directory, outside the checkout."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
win = sys.platform == "win32"
source=Path("dist")/("battery-BMS-Analyzer.exe" if win else "battery-BMS-Analyzer")
with tempfile.TemporaryDirectory(prefix="Shubietah smoke ") as folder:
    exe=Path(shutil.copy2(source,folder))
    env=dict(os.environ,FWSTUDIO_BMS_FAKE="1")
    for k in ("PYTHONPATH","PYTHONHOME","VIRTUAL_ENV"):
        env.pop(k,None)
    if win:
        env["PATH"]=os.environ["SystemRoot"]+"\\System32"
    result=subprocess.run([str(exe),"--self-test"],env=env,cwd=folder,timeout=100)
    if result.returncode:
        trace=Path(folder)/"startup-error.log"
        if trace.exists():
            print(trace.read_text(encoding="utf-8"))
        result.check_returncode()
    print("Single file startup passed",source,source.stat().st_size)
