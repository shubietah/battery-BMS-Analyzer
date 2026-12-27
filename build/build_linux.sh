#!/usr/bin/env bash
# Build battery-BMS-Analyzer into a single Linux executable with PyInstaller.
# Run from the build/ folder on Linux with Python 3.8+ and Tkinter (python3-tk) installed.
#   python3 -m pip install pyinstaller pyserial hidapi     # (EV2400/pywin32 is Windows-only; skipped on Linux)
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m PyInstaller --noconfirm --clean --onefile \
  --name "battery-BMS-Analyzer" \
  --paths src \
  --add-data "VERSION:." --add-data "firmware/dist:firmware/dist" --add-data "firmware/manifest.json:firmware" --add-data "data:data" --add-data "firmware/dyson:firmware/dyson" --add-data "firmware/swd:firmware/swd" --add-data "docs/visual-help:docs/visual-help" \
  --hidden-import hw_adapters --hidden-import bms_scpi --hidden-import bms_adapters \
  --hidden-import bms_core --hidden-import bms_service --hidden-import bms_keystore \
  src/bms_app.py

echo
echo "Built dist/battery-BMS-Analyzer"
echo "Install the .desktop entry (optional): cp build/battery-bms-analyzer.desktop ~/.local/share/applications/"
echo "Serial/CP2112 access may need your user in the 'dialout'/'plugdev' group and a udev rule."
