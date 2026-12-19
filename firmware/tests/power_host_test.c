/* Host-side test of the ESP32 power board protocol core with a fake HAL. SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <string.h>
#include "../common/power_proto.h"

static char outbuf[1024]; static int fails = 0;
static power_meas M = {14800, 0, 250, 300};
static int read_fail = 0, alert = 0, alert_arm_fail = 0, alert_dir = 0, alert_clear_fail = 0;
static int32_t alert_lim = 0;
static int chg = 0, dsg = 0; static uint16_t dsg_ma = 0; static int chg_calls = 0;
static uint32_t now = 1000;

static int h_read(power_meas *m) { if (read_fail) return -1; *m = M; return 0; }
static void h_chg(int on) { chg = on; chg_calls++; }
static void h_dsg(int on, uint16_t ma) { dsg = on; dsg_ma = on ? ma : 0; }
static int h_alert(void) { return alert; }
static int h_arm(int dir, int32_t lim) { if (alert_arm_fail) return -1; alert_dir = dir; alert_lim = lim; return 0; }
static int h_clear(void) { if (alert_clear_fail) return -1; alert = 0; return 0; }
static uint32_t h_ms(void) { return now; }
static void h_puts(const char *s) { strncat(outbuf, s, sizeof outbuf - strlen(outbuf) - 2); strcat(outbuf, "\n"); }
static const power_hal H = { h_read, h_chg, h_dsg, h_alert, h_arm, h_clear, h_ms, h_puts, "testboard" };
static power_state st;

static void send(const char *s) { outbuf[0] = 0; for (; *s; s++) power_feed(&st, *s); }
static void expect(const char *in, const char *want) {
    char w2[256]; snprintf(w2, sizeof w2, "%s%s", want, want[0] ? "\n" : "");
    send(in);
    if (strcmp(outbuf, w2)) { printf("FAIL %s -> '%s' (wanted '%s')\n", in, outbuf, want); fails++; }
}
static void starts(const char *in, const char *prefix) {
    send(in);
    if (strncmp(outbuf, prefix, strlen(prefix))) { printf("FAIL %s -> '%s' (wanted '%s...')\n", in, outbuf, prefix); fails++; }
}
static void check(int cond, const char *what) { if (!cond) { printf("FAIL %s\n", what); fails++; } }
static void reset(void) {
    M.mv = 14800; M.ma = 0; M.t_pack_dc = 250; M.t_load_dc = 300;
    read_fail = alert = alert_arm_fail = alert_clear_fail = 0; now = 1000;
    power_init(&st, &H, NULL);
}
static void tick(uint32_t ms) { now += ms; power_tick(&st); }

int main(void) {
    char want[64];
    reset();
    check(!chg && !dsg, "outputs OFF after init");
    snprintf(want, sizeof want, "V fwstudio-diy-power %d testboard", POWER_FW_VERSION);
    expect("V\n", want);
    starts("I\n", "I shunt_mohm=10 vmax_abs=36000 imax_abs=8000");
    expect("S\n", "S OFF NA NA NA NA -");
    tick(10);
    expect("S\n", "S OFF 14800 0 250 300 -");
    /* nothing switches on before limits are set */
    expect("C\n", "E no limits, send L first");
    expect("D 1000\n", "E no limits, send L first");
    check(!chg && !dsg, "no output without limits");
    /* limit validation */
    expect("L 16800 12000 3000 450\n", "E need L vmax vmin imax tmax wd");
    expect("L 37000 12000 3000 450 2000\n", "E voltage limits out of range");
    expect("L 16800 16800 3000 450 2000\n", "E voltage limits out of range");
    expect("L 16800 500 3000 450 2000\n", "E voltage limits out of range");
    expect("L 16800 12000 9000 450 2000\n", "E current limit out of range");
    expect("L 16800 12000 0 450 2000\n", "E current limit out of range");
    expect("L 16800 12000 3000 700 2000\n", "E temperature limit out of range");
    expect("L 16800 12000 3000 450 100\n", "E watchdog out of range");
    expect("L 16800 12000 3000 450 20000\n", "E watchdog out of range");
    expect("L -1 12000 3000 450 2000\n", "E need L vmax vmin imax tmax wd");
    expect("L 16800 12000 3000 450 2000 7\n", "E need L vmax vmin imax tmax wd");
    check(!st.armed, "bad limits leave the board unarmed");
    expect("L 16800 12000 3000 450 2000\n", "K");
    /* charge on, arms the hardware alert in the charge direction */
    expect("C\n", "K");
    check(chg && !dsg && alert_dir == 1 && alert_lim == 3000, "charge on with alert armed +3000 mA");
    expect("C\n", "K");                               /* idempotent */
    expect("D 500\n", "E charge on, send O first");
    expect("L 16800 12000 3000 450 2000\n", "E outputs on, send O first");
    M.ma = 2500; tick(20);
    expect("S\n", "S CHG 14800 2500 250 300 -");
    /* over-current trips and latches */
    M.ma = 3100; tick(20);
    check(!chg && !dsg && st.state == POWER_TRIP, "over-current switches everything off");
    expect("S\n", "S TRIP 14800 3100 250 300 OVERCURRENT");
    expect("C\n", "E tripped, send X to clear");
    expect("O\n", "K");
    expect("S\n", "S TRIP 14800 3100 250 300 OVERCURRENT");   /* O does not clear a trip */
    M.ma = 0;
    expect("X\n", "K");
    tick(20);
    expect("S\n", "S OFF 14800 0 250 300 -");
    /* over-voltage while charging */
    expect("C\n", "K");
    M.mv = 16800; tick(20);
    check(!chg && st.state == POWER_TRIP && !strcmp(st.reason, "OVERVOLT"), "charge trips at vmax");
    expect("X\n", "K");
    expect("C\n", "E pack voltage at or above vmax");
    M.mv = 11000;
    expect("C\n", "E pack voltage at or below vmin (protection open or deeply discharged)");
    M.mv = 14800;
    /* reverse current while charging (back-feed / wiring) */
    expect("C\n", "K"); M.ma = -500; tick(20);
    check(!strcmp(st.reason, "REVERSE") && !chg, "charge trips on current flowing out of the pack");
    M.ma = 0; expect("X\n", "K");
    /* temperatures */
    expect("C\n", "K"); M.t_pack_dc = 450; tick(20);
    check(!strcmp(st.reason, "OVERTEMP") && !chg, "pack temperature trip");
    M.t_pack_dc = 250; expect("X\n", "K");
    expect("C\n", "K"); M.t_load_dc = 850; tick(20);
    check(!strcmp(st.reason, "LOAD_HOT"), "load heatsink trip");
    M.t_load_dc = 300; expect("X\n", "K");
    expect("C\n", "K"); M.t_pack_dc = POWER_TEMP_NA; tick(20);
    check(!strcmp(st.reason, "SENSOR") && !chg, "missing NTC trips SENSOR");
    expect("X\n", "K");
    expect("C\n", "E temperature sensor fault");
    M.t_pack_dc = -400; expect("C\n", "E temperature sensor fault");          /* open NTC reads very cold */
    M.t_pack_dc = 460; expect("C\n", "E pack too hot");
    M.t_pack_dc = 250; M.t_load_dc = 900; expect("C\n", "E load too hot");
    M.t_load_dc = 300;
    /* sensor read failures */
    expect("C\n", "K");
    read_fail = 1; tick(20); tick(20);
    check(chg, "two failed reads are tolerated");
    tick(20);
    check(!chg && !strcmp(st.reason, "SENSOR"), "three failed reads trip SENSOR");
    expect("C\n", "E tripped, send X to clear");
    expect("X\n", "K");
    expect("C\n", "E sensor read failed");
    read_fail = 0;
    /* hardware alert */
    expect("C\n", "K"); alert = 1; tick(20);
    check(!chg && !strcmp(st.reason, "HW_OC"), "INA226 alert trips HW_OC");
    alert_clear_fail = 1; expect("X\n", "E hardware alert still active");
    alert_clear_fail = 0; expect("X\n", "K");
    alert = 1; expect("C\n", "E hardware alert active"); alert = 0;
    alert_arm_fail = 1; expect("C\n", "E could not arm the hardware alert"); alert_arm_fail = 0;
    check(!chg, "charge stays off when the alert cannot be armed");
    /* link watchdog */
    expect("C\n", "K");
    tick(1500); check(chg, "still on inside the watchdog window");
    expect("S\n", "S CHG 14800 0 250 300 -");        /* any command feeds the watchdog */
    tick(1900); check(chg, "status poll restarted the watchdog");
    tick(200); check(!chg && !strcmp(st.reason, "LINK"), "no command for longer than wd trips LINK");
    expect("X\n", "K");
    expect("Z\n", "E unknown command");
    check(st.state == POWER_OFF, "unknown command changes nothing");
    /* discharge */
    expect("D\n", "E need D mA");
    expect("D x\n", "E need D mA");
    expect("D 3001\n", "E set point above the current limit");
    expect("D 1500\n", "K");
    check(dsg && dsg_ma == 1500 && !chg && alert_dir == -1, "discharge on, constant-current set point, alert armed for discharge");
    expect("C\n", "E discharge on, send O first");
    expect("D 100\n", "E discharge already on, send O first");
    M.ma = -1500; tick(20);
    expect("S\n", "S DSG 14800 -1500 250 300 -");
    M.mv = 12000; tick(20);
    check(!dsg && !strcmp(st.reason, "UNDERVOLT"), "discharge stops at vmin");
    M.mv = 14800; M.ma = 0; expect("X\n", "K");
    expect("D 0\n", "K");
    check(dsg && dsg_ma == 0, "D 0 = plain switched resistor");
    M.ma = -3500; tick(20);
    check(!dsg && !strcmp(st.reason, "OVERCURRENT"), "discharge over-current trip");
    M.ma = 0; expect("X\n", "K");
    expect("D 0\n", "K"); M.ma = 400; tick(20);
    check(!dsg && !strcmp(st.reason, "REVERSE"), "discharge trips on charge current");
    M.ma = 0; expect("X\n", "K");
    expect("D 0\n", "K"); expect("O\n", "K");
    check(!dsg && !chg && st.state == POWER_OFF, "O switches the load off");
    tick(5000); check(st.state == POWER_OFF, "watchdog only matters with an output on");
    M.mv = 12000; expect("D 0\n", "E pack voltage at or below vmin"); M.mv = 14800;
    /* parser robustness */
    outbuf[0] = 0; { int i; for (i = 0; i < 80; i++) power_feed(&st, 'L'); power_feed(&st, '\n'); }
    check(!strcmp(outbuf, "E line too long\n"), "over-long line rejected");
    expect("VV\n", "E unknown command");
    expect("C 1\n", "E unknown command");
    expect("S 1\n", "E unknown command");
    expect("\n\n", "");
    check(!chg && !dsg, "nothing switched on by bad input");
    /* boot after a watchdog reset starts latched */
    power_init(&st, &H, "WDT_RESET");
    check(st.state == POWER_TRIP && !chg && !dsg, "boot after a watchdog reset is latched off");
    expect("S\n", "S TRIP NA NA NA NA WDT_RESET");
    expect("C\n", "E tripped, send X to clear");
    if (fails) { printf("%d FAILURE(S)\n", fails); return 1; }
    printf("power protocol host test: all passed\n");
    return 0;
}
