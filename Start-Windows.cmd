@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0battery-BMS-Analyzer.exe" (
  start "" "%~dp0battery-BMS-Analyzer.exe"
  exit /b
)
if not exist "src\bms_app.py" (
  echo Extract the entire repository before starting.
  pause
  exit /b 1
)
where py >nul 2>&1
if errorlevel 1 (
  echo Install Python with Tcl/Tk and the Windows Python launcher.
  pause
  exit /b 1
)
py -c "import tkinter, serial, hid" >nul 2>&1
if errorlevel 1 echo For serial and HID support, run py -m pip install pyserial hidapi
py "src\bms_app.py"
if errorlevel 1 pause
