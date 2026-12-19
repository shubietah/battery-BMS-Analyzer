/* battery-BMS-Analyzer ESP32 power board — charge / discharge switch protocol core (hardware independent).
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 shubietah.com
 *
 * A SEPARATE image from the SMBus bridge. This board only switches an external, current-limited CC/CV charger
 * on or off and switches (or sets) a discharge load. It never talks to the pack's gauge and has no way to raise a
 * charge current: the charger's own current limit sets it. Every output defaults to OFF and every fault latches
 * the outputs OFF until the host clears it while they are off.
 *
 * Protocol (115200 baud, newline-terminated, decimal numbers, host -> board / board -> host):
 *   V                                   -> V fwstudio-diy-power <version> <board>
 *   I                                   -> I shunt_mohm=<n> vmax_abs=<mV> imax_abs=<mA> tmax_abs=<dC>
 *                                            tload_max=<dC> load_fs=<mA> wd_min=<ms> wd_max=<ms>
 *   L <vmax mV> <vmin mV> <imax mA> <tmax dC> <wd ms>
 *                                       -> K       set the trip limits (refused while an output is on); arms C/D
 *   C                                   -> K       charge switch ON (only if armed, not tripped, discharge off,
 *                                                  vmin < pack V < vmax, temperatures valid and below the limit)
 *   D <mA>                              -> K       discharge load ON. mA = constant-current set point, 0 = plain
 *                                                  switched resistor (the resistor sets the current)
 *   O                                   -> K       everything OFF (always accepted, also while tripped)
 *   X                                   -> K       clear a latched trip (only with every output OFF)
 *   S                                   -> S <OFF|CHG|DSG|TRIP> <mV> <mA> <pack dC|NA> <load dC|NA> <reason|->
 *                                                  mA is positive while charging, negative while discharging
 *   anything bad                        -> E <message>
 * Every accepted line restarts the link watchdog. While an output is ON and no line arrives for <wd ms>, the
 * board trips (LINK) and switches everything off.
 */
#ifndef POWER_PROTO_H
#define POWER_PROTO_H
#include <stdint.h>

#define POWER_FW_VERSION    1          /* bump on every firmware change; the app compares this number */
#define POWER_LINE_MAX      48

/* absolute ceilings compiled into the board: the host can only set limits at or below these */
#ifndef POWER_SHUNT_MOHM
#define POWER_SHUNT_MOHM    10         /* INA226 shunt: 10 mOhm -> +/-8.19 A full scale (81.92 mV) */
#endif
#define POWER_VMAX_ABS_MV   36000      /* INA226 bus input limit is 36 V: 8S Li-ion at 4.2 V = 33.6 V */
/* below the shunt's 81.92 mV full scale, and never above 8 A (relay, fuse and wiring ratings of the reference build) */
#define POWER_IMAX_ABS_MA   ((81000 / POWER_SHUNT_MOHM) < 8000 ? (81000 / POWER_SHUNT_MOHM) : 8000)
#define POWER_TMAX_ABS_DC   600        /* pack temperature never above 60.0 C */
#define POWER_TLOAD_MAX_DC  850        /* load heatsink trip, fixed: 85.0 C */
#define POWER_TMIN_VALID_DC (-300)     /* below -30 C the NTC is open or missing -> sensor fault */
#define POWER_TMAX_VALID_DC 1250       /* above 125 C the NTC is shorted -> sensor fault */
#define POWER_LOAD_FS_MA    5000       /* constant-current load full scale (PWM 100 %) */
#define POWER_WD_MIN_MS     500
#define POWER_WD_MAX_MS     10000
#define POWER_SENSOR_FAILS  3          /* this many failed sensor reads in a row trips SENSOR */
#define POWER_TEMP_NA       (-32768)   /* a temperature reading that is not available */

typedef struct {
    int32_t mv;          /* pack voltage at the board terminals */
    int32_t ma;          /* + charge, - discharge */
    int16_t t_pack_dc;   /* pack NTC, 0.1 C, or POWER_TEMP_NA */
    int16_t t_load_dc;   /* load heatsink NTC, 0.1 C, or POWER_TEMP_NA */
} power_meas;

typedef struct {
    int  (*read)(power_meas *m);              /* 0 = success */
    void (*set_charge)(int on);
    void (*set_discharge)(int on, uint16_t ma);
    int  (*alert_active)(void);               /* 1 = the INA226 hardware over-current alert is holding outputs off */
    int  (*alert_arm)(int dir, int32_t imax_ma); /* dir +1 charge, -1 discharge; 0 = success */
    int  (*alert_clear)(void);                /* release the latched alert; 0 = success */
    uint32_t (*millis)(void);
    void (*puts_line)(const char *s);         /* sends s plus "\n" */
    const char *board;
} power_hal;

enum { POWER_OFF = 0, POWER_CHG = 1, POWER_DSG = 2, POWER_TRIP = 3 };

typedef struct {
    const power_hal *hal;
    int state;
    int armed;
    int32_t vmax_mv, vmin_mv, imax_ma, tmax_dc, wd_ms;
    uint32_t last_line_ms;
    int fails;
    power_meas m;
    int have_m;
    char reason[16];
    char buf[POWER_LINE_MAX];
    uint8_t n, over;
} power_state;

/* boot_trip: NULL for a normal start, or a reason (e.g. "WDT_RESET") to start latched in TRIP */
void power_init(power_state *st, const power_hal *hal, const char *boot_trip);
void power_feed(power_state *st, char c);
void power_exec(power_state *st, const char *line);
/* call often (every 10-20 ms): reads the sensors and enforces every limit and the link watchdog */
void power_tick(power_state *st);

#endif
