"""Name the Windows 7 build distinctly and add its checksum and notes (output: dist/win7)."""
import hashlib
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
version = (ROOT/"VERSION").read_text().strip()
name = "battery-BMS-Analyzer-v%s-win7-x86.exe" % version
out = ROOT/"dist"/"win7"
out.mkdir(parents=True, exist_ok=True)
exe = out/name
shutil.copy2(ROOT/"dist"/"battery-BMS-Analyzer.exe", exe)
digest = hashlib.sha256(exe.read_bytes()).hexdigest()
(out/"SHA256SUMS-win7.txt").write_text("%s  %s\n" % (digest, name), encoding="ascii")
with open(out/"README-win7.txt", "w", encoding="ascii", newline="\r\n") as notes:
    notes.write("""Battery BMS Analyzer v%s - Windows 7 build (32-bit, also runs on 64-bit Windows 7).
Run %s directly. No Python installation needed.
Needs Windows 7 SP1 with the Universal C Runtime update (KB2999226); Windows Update normally has it.
Install drivers and updates only from Microsoft or the adapter maker; do not download single DLL files.
Windows 7 and Python 3.8 no longer get security updates: use this build offline where you can.
Laptop battery reading uses the PowerShell 2.0 that Windows 7 ships with.
Bluetooth LE adapters are not supported by Windows 7 itself.
ESP32-C3 and other USB serial adapters may need the maker's Windows 7 driver.
This build was tested on newer Windows and in a simulator, not yet on a Windows 7 PC with a real pack.
First start it with no battery connected.
""" % (version, name))
print("Windows 7 package:", exe, digest)
