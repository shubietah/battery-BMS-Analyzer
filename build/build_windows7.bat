@echo off
setlocal
cd /d "%~dp0\.."
REM Windows 7 build. Needs Python 3.8.10 32-bit from python.org (the last Python for Windows 7).
REM Runs on Windows 7 SP1 or newer. Set WIN7_PYTHON to that python.exe if the "py" launcher cannot find it.
set "PY=%WIN7_PYTHON%"
if "%PY%"=="" set "PY=py -3.8-32"
%PY% -c "import sys,struct; assert sys.version_info[:2]==(3,8) and struct.calcsize('P')==4, sys.version"
if errorlevel 1 (
  echo Needs Python 3.8 32-bit. Install python-3.8.10.exe from python.org or set WIN7_PYTHON.
  exit /b 1
)
if not exist ".venv-win7\Scripts\python.exe" %PY% -m venv .venv-win7
set "VPY=%CD%\.venv-win7\Scripts\python.exe"
"%VPY%" -m pip install "pip==24.3.1" || exit /b 1
"%VPY%" -m pip install --only-binary=cryptography -r build\requirements-win7.txt || exit /b 1
"%VPY%" -m pip check || exit /b 1
if not exist "firmware\dist\bridge_esp32c3.bin" (
  "%VPY%" build\win7_firmware.py || exit /b 1
)
"%VPY%" firmware\make_manifest.py || exit /b 1
set "FWSTUDIO_BMS_FAKE=1"
"%VPY%" -m unittest discover -s tests || exit /b 1
set "FWSTUDIO_BMS_FAKE="
"%VPY%" build\portable.py || exit /b 1
"%VPY%" tests\portable_check.py || exit /b 1
"%VPY%" build\win7_package.py || exit /b 1
echo Built and tested dist\win7
