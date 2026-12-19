@echo off
setlocal
cd /d "%~dp0\.."
REM Install the build dependencies once: py -m pip install pyinstaller pyserial hidapi pywin32 --only-binary=cryptography esptool==4.8.1
py build\portable.py
if errorlevel 1 exit /b 1
py tests\portable_check.py
if errorlevel 1 exit /b 1
echo Built and tested dist\battery-BMS-Analyzer.exe
