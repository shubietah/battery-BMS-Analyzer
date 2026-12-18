@echo off
REM Build battery-BMS-Analyzer into a single Windows .exe with PyInstaller.
REM Run from the build\ folder on a Windows machine with Python 3.8+ on PATH.
REM   py -m pip install pyinstaller pyserial hidapi pywin32
REM The TI EV2400 path also needs TI's 32-bit BQ80xRW control installed (TI SLUC291); it is Windows-only.

setlocal
cd /d "%~dp0\.."

py -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "battery-BMS-Analyzer" ^
  --version-file build/windows_version.txt ^
  --paths src ^
  --add-data "firmware\dist;firmware\dist" --add-data "firmware\manifest.json;firmware" --add-data "data;data" ^
  --hidden-import hw_adapters --hidden-import bms_scpi --hidden-import bms_adapters ^
  --hidden-import bms_core --hidden-import bms_service --hidden-import bms_keystore ^
  src\bms_app.py

echo.
echo Built dist\battery-BMS-Analyzer.exe
endlocal
