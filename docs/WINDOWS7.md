# Windows 7 build

Battery BMS Analyzer has a separate Windows 7 package built from the same code as the normal release.
The normal package uses Python 3.12, which needs Windows 8.1 or later, so it does not start on Windows 7.

## What is different

| | Normal Windows package | Windows 7 package |
|---|---|---|
| File | `battery-BMS-Analyzer.exe` | `battery-BMS-Analyzer-v<version>-win7-x86.exe` |
| Runs on | Windows 8.1, 10, 11 (32 and 64-bit) | Windows 7 SP1 (32 and 64-bit) and newer |
| Python inside | 3.12, 32-bit | 3.8.10, 32-bit (the last Python for Windows 7) |
| Packager | latest PyInstaller | PyInstaller 5.13.2 |
| Libraries | latest | pinned in `build/requirements-win7.txt` |

The features are the same. On Windows 7:

* **Laptop battery** reads the battery driver directly, as on newer Windows. Where it falls back to WMI, it uses `Get-WmiObject`, because Windows 7 ships PowerShell 2.0, which has no `Get-CimInstance` or `ConvertTo-Json`. The same WMI classes are read. The Windows *battery report* (powercfg) needs Windows 8 or later, so that button shows powercfg's error on Windows 7.
* **Workshop → Bluetooth inventory** lists BLE devices through WMI, because `Get-PnpDevice` needs Windows 8. Windows 7 has no built-in Bluetooth LE support, so the list is normally empty.
* **USB adapters**: Windows 7 has no built-in driver for USB serial (CDC) devices. The ESP32-C3 native USB bridge and some Arduino clones need the maker's Windows 7 driver. CP2112 uses Windows' own HID driver. TI EV2300/EV2400 need TI's driver and control, as on newer Windows.
* The PC needs Windows 7 SP1 with the Universal C Runtime update (KB2999226). Windows Update normally has it.

Windows 7 and Python 3.8 no longer get security updates. Use the Windows 7 package offline where you can.

## Building it

**On GitHub:** Actions → *Windows 7 build* → Run workflow. It compiles the bridge firmware, runs the test suite on Python 3.8, builds the single file and starts it in an empty folder. The files are in the run's *battery-BMS-Analyzer-win7-x86* artifact. To attach them to a release that already exists, type its tag (for example `v1.5.4`) in *release_tag*. It never creates a release by itself.

**On a Windows PC (Windows 7 SP1 or newer):**

1. Install Python 3.8.10 32-bit from python.org (`python-3.8.10.exe`, with the py launcher).
2. Put `bridge_esp32c3.bin` from the matching release in `firmware\dist`, or set `GH_TOKEN` to a GitHub token with read access so the build fetches and checks it.
3. Run `build\build_windows7.bat`. It makes `.venv-win7`, installs the pinned libraries, runs the tests, builds and checks the program, and writes `dist\win7\`.

## Keeping it working

`tests/test_win7.py` fails if code uses Python grammar or library calls newer than 3.8 (for example `zip(strict=)` or `str.removeprefix`). It runs with the normal tests, so a change that would break the Windows 7 package shows up there first.
