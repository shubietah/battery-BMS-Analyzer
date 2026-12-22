/* battery-BMS-Analyzer ESP32 power board — ESP32-C3 (Arduino-ESP32 core 3.x). SPDX-License-Identifier: MIT
 * Copyright (c) 2026 shubietah.com. Own implementation.
 *
 * Switches an external current-limited CC/CV charger (relay) and a discharge load (low-side MOSFET, optional
 * constant-current stage) for the app's Charge / discharge page. Uses the shared protocol core
 * (../../common/power_proto.*, copied next to this file by firmware/build_firmware.sh).
 *
 * Safety layers, from the hardware up (docs/ESP32-POWER.md has the circuit):
 *   1. 10 k pull-downs on both driver inputs: a board that is reset, unflashed or unpowered leaves both outputs OFF.
 *   2. The INA226 ALERT pin (latched, open-drain) pulls both driver inputs low through diodes on an over-current,
 *      without any help from this code.
 *   3. power_tick() trips on over-current, over/under-voltage, reverse current, temperature, sensor faults and a
 *      silent host (link watchdog), and latches every output OFF until the host clears it.
 *   4. The chip's task watchdog resets a hung loop; the next boot starts latched (WDT_RESET).
 * It never raises a charge current: the charger's own current limit sets it.
 *
 * Pins (ESP32-C3; strapping pins 2/8/9 and USB pins 18/19 are left alone):
 *   GPIO4  CHG_EN    -> 2.2 k -> TC4427A IN A (charge relay)
 *   GPIO5  LOAD_EN   -> 2.2 k -> TC4427A IN B (load MOSFET)
 *   GPIO10 LOAD_SET  PWM -> RC filter -> constant-current reference (only with the optional CC stage)
 *   GPIO6  SDA, GPIO7 SCL -> INA226 (7-bit 0x40)
 *   GPIO3  ALERT     <- INA226 ALERT (10 k pull-up to 3V3)
 *   GPIO0  NTC pack, GPIO1 NTC load heatsink: 3V3 -> 10 k -> pin -> 10 k NTC (B 3950) -> GND
 * Build with "USB CDC On Boot: Enabled" so Serial is the native USB port.
 * UNTESTED ON HARDWARE: compiled in CI only. Bench-test it as docs/ESP32-POWER.md describes before use. */
#include <Wire.h>
#include <math.h>
#include "esp_task_wdt.h"
#include "esp_system.h"
extern "C" {
#include "power_proto.h"
}

static const int PIN_CHG_EN = 4, PIN_LOAD_EN = 5, PIN_LOAD_SET = 10;
static const int PIN_SDA = 6, PIN_SCL = 7, PIN_ALERT = 3;
static const int PIN_NTC_PACK = 0, PIN_NTC_LOAD = 1;
static const uint8_t INA_ADDR = 0x40;
static const uint32_t PWM_HZ = 20000;
static const uint8_t PWM_BITS = 10;
static const uint32_t PWM_MAX = (1u << PWM_BITS) - 1;

/* ---- INA226 ---------------------------------------------------------------------------------- */
static int ina_write(uint8_t reg, uint16_t v) {
    Wire.beginTransmission(INA_ADDR);
    Wire.write(reg);
    Wire.write((uint8_t)(v >> 8));
    Wire.write((uint8_t)(v & 0xFF));
    return Wire.endTransmission() == 0 ? 0 : -1;
}
static int ina_read(uint8_t reg, uint16_t *v) {
    Wire.beginTransmission(INA_ADDR);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return -1;
    if (Wire.requestFrom(INA_ADDR, (size_t)2) != 2) return -1;
    uint8_t hi = Wire.read(), lo = Wire.read();
    *v = ((uint16_t)hi << 8) | lo;
    return 0;
}
static bool ina_ok = false, chg_on = false, dsg_on = false;
/* identify the chip and set the conversion mode. The alert mask is NOT touched here: C and D arm it. */
static int ina_setup(void) {
    uint16_t id = 0, die = 0;
    if (ina_read(0xFE, &id) || id != 0x5449) return -1;       /* manufacturer "TI" */
    if (ina_read(0xFF, &die) || die != 0x2260) return -1;     /* INA226 */
    /* 4 averages, 1.1 ms bus and shunt conversion, continuous: a fresh value about every 9 ms */
    return ina_write(0x00, 0x4327);
}

/* ---- NTC ----------------------------------------------------------------------------------------- */
static int16_t ntc_dc(int pin) {
    uint32_t mv = 0;
    for (int i = 0; i < 8; i++) mv += analogReadMilliVolts(pin);
    mv /= 8;
    /* above ~2.45 V the ADC is near its top (NTC open or below about 3 C); below 30 mV the NTC is shorted */
    if (mv >= 2450 || mv < 30) return POWER_TEMP_NA;
    float r = 10000.0f * (float)mv / (3300.0f - (float)mv);
    float t = 1.0f / (1.0f / 298.15f + logf(r / 10000.0f) / 3950.0f) - 273.15f;
    return (int16_t)lroundf(t * 10.0f);
}

/* ---- HAL ----------------------------------------------------------------------------------------- */
static int hal_read(power_meas *m) {
    uint16_t cfg, sh, bus;
    if (!ina_ok) {
        /* never re-initialise under load: a reset INA226 has lost its alert limit, so keep failing until the
           protocol core trips SENSOR and switches everything off */
        if (chg_on || dsg_on || ina_setup()) return -1;
        ina_ok = true;
    }
    /* a power-on default config (0x4127) means the chip reset behind our back and lost its alert set-up */
    if (ina_read(0x00, &cfg) || cfg != 0x4327 || ina_read(0x01, &sh) || ina_read(0x02, &bus)) { ina_ok = false; return -1; }
    /* shunt LSB 2.5 uV: mA = raw * 2.5 / R(mOhm); bus LSB 1.25 mV */
    m->ma = (int32_t)(int16_t)sh * 25 / (10 * POWER_SHUNT_MOHM);
    m->mv = (int32_t)bus * 125 / 100;
    m->t_pack_dc = ntc_dc(PIN_NTC_PACK);
    m->t_load_dc = ntc_dc(PIN_NTC_LOAD);
    return 0;
}
static void hal_charge(int on) { digitalWrite(PIN_CHG_EN, on ? HIGH : LOW); chg_on = on; }
static void hal_discharge(int on, uint16_t ma) {
    dsg_on = on;
    if (!on) {
        digitalWrite(PIN_LOAD_EN, LOW);
        ledcWrite(PIN_LOAD_SET, 0);
        return;
    }
    /* reference at 0 first, switch closed, then ramp the reference so the CC stage never starts with a spike */
    ledcWrite(PIN_LOAD_SET, 0);
    digitalWrite(PIN_LOAD_EN, HIGH);
    uint32_t duty = (uint32_t)ma * PWM_MAX / POWER_LOAD_FS_MA;
    for (int i = 1; i <= 10; i++) {
        delay(5);
        ledcWrite(PIN_LOAD_SET, duty * i / 10);
    }
}
static int hal_alert(void) { return digitalRead(PIN_ALERT) == LOW; }
static int hal_alert_arm(int dir, int32_t imax_ma) {
    /* limit in shunt LSBs (2.5 uV): uV = mA * mOhm */
    int32_t counts = imax_ma * POWER_SHUNT_MOHM * 2 / 5;
    if (counts > 32767) counts = 32767;
    uint16_t lim = (uint16_t)(int16_t)(dir > 0 ? counts : -counts);
    uint16_t mask = (dir > 0 ? 0x8000 : 0x4000) | 0x0001;       /* SOL (charge) or SUL (discharge), latched */
    uint16_t junk;
    if (ina_write(0x07, lim) || ina_write(0x06, mask)) return -1;
    return ina_read(0x06, &junk);                                 /* reading Mask/Enable releases an old latch */
}
static int hal_alert_clear(void) {
    uint16_t junk;
    if (ina_write(0x06, 0x0000)) return -1;
    return ina_read(0x06, &junk);
}
static uint32_t hal_ms(void) { return millis(); }
static void hal_puts(const char *s) { Serial.println(s); }

static const power_hal HAL = { hal_read, hal_charge, hal_discharge, hal_alert, hal_alert_arm, hal_alert_clear,
                               hal_ms, hal_puts, "esp32c3_power" };
static power_state st;

static const char *boot_reason(void) {
    switch (esp_reset_reason()) {
    case ESP_RST_TASK_WDT: case ESP_RST_INT_WDT: case ESP_RST_WDT: return "WDT_RESET";
    case ESP_RST_PANIC: return "PANIC_RESET";
    case ESP_RST_BROWNOUT: return "BROWNOUT";
    default: return NULL;
    }
}

void setup() {
    /* outputs OFF before anything else */
    pinMode(PIN_CHG_EN, OUTPUT); digitalWrite(PIN_CHG_EN, LOW);
    pinMode(PIN_LOAD_EN, OUTPUT); digitalWrite(PIN_LOAD_EN, LOW);
    pinMode(PIN_LOAD_SET, OUTPUT); digitalWrite(PIN_LOAD_SET, LOW);
    ledcAttach(PIN_LOAD_SET, PWM_HZ, PWM_BITS);
    ledcWrite(PIN_LOAD_SET, 0);
    pinMode(PIN_ALERT, INPUT);
    analogReadResolution(12);
    analogSetAttenuation(ADC_11db);
    Serial.begin(115200);
    Wire.begin(PIN_SDA, PIN_SCL, 400000);
    Wire.setTimeOut(20);
    ina_ok = ina_setup() == 0;
    if (ina_ok) ina_write(0x06, 0x0000);                        /* alert functions off until C or D */
    esp_task_wdt_config_t cfg = { .timeout_ms = 1000, .idle_core_mask = 0, .trigger_panic = true };
    if (esp_task_wdt_reconfigure(&cfg) != ESP_OK) esp_task_wdt_init(&cfg);
    esp_task_wdt_add(NULL);
    power_init(&st, &HAL, boot_reason());
}

void loop() {
    static uint32_t last_tick = 0;
    while (Serial.available()) power_feed(&st, (char)Serial.read());
    if (millis() - last_tick >= 10) {
        last_tick = millis();
        power_tick(&st);
    }
    esp_task_wdt_reset();
}
