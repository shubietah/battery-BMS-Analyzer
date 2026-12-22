#!/usr/bin/env bash
# Build the bridge firmware images into firmware/dist and refresh firmware/manifest.json.
#   Uno/Nano : needs avr-gcc + avr-libc (apt install gcc-avr avr-libc)            -> dist/bridge_uno.hex
#   ESP32-C3 : needs arduino-cli with the esp32:esp32 core installed (optional)   -> dist/bridge_esp32c3.bin
#   ESP32-C3 power board (charge / discharge switch, separate image)              -> dist/power_esp32c3.bin
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p dist
make -C uno clean >/dev/null && make -C uno >/dev/null && cp uno/bridge_uno.hex dist/bridge_uno.hex
echo "built dist/bridge_uno.hex"
if command -v arduino-cli >/dev/null 2>&1; then
  tmp="$(mktemp -d)"; mkdir -p "$tmp/esp32c3_bridge"
  cp esp32c3/esp32c3_bridge/esp32c3_bridge.ino common/bridge_proto.c common/bridge_proto.h "$tmp/esp32c3_bridge/"
  arduino-cli compile --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc --output-dir "$tmp/out" "$tmp/esp32c3_bridge"
  cp "$tmp/out/esp32c3_bridge.ino.merged.bin" dist/bridge_esp32c3.bin   # merged image: flash at 0x0
  echo "built dist/bridge_esp32c3.bin"
  mkdir -p "$tmp/esp32c3_power"
  cp esp32c3/esp32c3_power/esp32c3_power.ino common/power_proto.c common/power_proto.h "$tmp/esp32c3_power/"
  arduino-cli compile --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc --output-dir "$tmp/out_power" "$tmp/esp32c3_power"
  cp "$tmp/out_power/esp32c3_power.ino.merged.bin" dist/power_esp32c3.bin   # merged image: flash at 0x0
  echo "built dist/power_esp32c3.bin"
else
  echo "arduino-cli not found: ESP32-C3 images NOT built (source: esp32c3/esp32c3_bridge, esp32c3/esp32c3_power)"
fi
python3 make_manifest.py
