/* battery-BMS-Analyzer SMBus bridge — ESP32-C3 (Arduino-ESP32 core). SPDX-License-Identifier: MIT
 * Copyright (c) 2026 shubietah.com. Own implementation; no OpenBatteryInformation / GPL code.
 *
 * Uses the shared protocol core (../common/bridge_proto.*, copied next to this file by build_esp32c3.sh).
 * ESP32-C3 is a 3.3 V part: wire it straight to the pack's SMBus (SDA=GPIO8, SCL=GPIO9) with 4.7k pull-ups
 * to 3V3, NO level shifter. Build with "USB CDC On Boot: Enabled" so Serial is the native USB port.
 * UNTESTED ON HARDWARE in this build environment — see docs/HARDWARE.md. */
#include <Wire.h>
extern "C" {
#include "bridge_proto.h"
}

static const int PIN_SDA = 8, PIN_SCL = 9;

static int smb_read_word(uint8_t cmd, uint16_t *w) {
    Wire.beginTransmission(BRIDGE_SBS_ADDR);
    Wire.write(cmd);
    if (Wire.endTransmission(false) != 0) return -1;
    if (Wire.requestFrom((uint8_t)BRIDGE_SBS_ADDR, (size_t)2) != 2) return -1;
    uint8_t lo = Wire.read(), hi = Wire.read();
    *w = ((uint16_t)hi << 8) | lo;
    return 0;
}
static int smb_read_block(uint8_t cmd, uint8_t *buf, uint8_t *len) {
    Wire.beginTransmission(BRIDGE_SBS_ADDR);
    Wire.write(cmd);
    if (Wire.endTransmission(false) != 0) return -1;
    if (Wire.requestFrom((uint8_t)BRIDGE_SBS_ADDR, (size_t)(1 + BRIDGE_BLOCK_MAX)) < 1) return -1;
    uint8_t n = Wire.read();
    if (n > BRIDGE_BLOCK_MAX || Wire.available() < n) return -1;
    for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
    *len = n;
    return 0;
}
/* The ONLY write path: command 0x00 (ManufacturerAccess), low byte first. */
static int smb_write_mac(uint16_t w) {
    Wire.beginTransmission(BRIDGE_SBS_ADDR);
    Wire.write((uint8_t)BRIDGE_MAC_CMD);
    Wire.write((uint8_t)(w & 0xFF));
    Wire.write((uint8_t)(w >> 8));
    return Wire.endTransmission() == 0 ? 0 : -1;
}
static void puts_line(const char *s) { Serial.println(s); }
static const bridge_hal HAL = { smb_read_word, smb_read_block, smb_write_mac, puts_line, "esp32c3" };

void setup() {
    Serial.begin(115200);
    Wire.begin(PIN_SDA, PIN_SCL, 100000);
    Wire.setTimeOut(50);
}
void loop() {
    while (Serial.available()) bridge_feed(&HAL, (char)Serial.read());
}

