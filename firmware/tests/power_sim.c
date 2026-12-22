/* Host build of the ESP32 power board protocol core over stdin/stdout, for the app's driver tests.
 * SPDX-License-Identifier: MIT
 *
 * Lines are fed to the real protocol core exactly as the board's USB serial would. Lines that start with '#'
 * drive the simulated hardware and never reach the core (the firmware has no such commands):
 *   #M <mV> <mA> <pack dC> <load dC>   set what the sensors read
 *   #F <0|1>                           sensor read failure
 *   #A <0|1>                           INA226 alert line
 *   #T <ms>                            advance the clock and run the safety tick every 10 ms
 *   #Q                                 -> Q <charge 0|1> <discharge 0|1> <discharge mA>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../common/power_proto.h"

static power_meas M = {14800, 0, 250, 300};
static int read_fail = 0, alert = 0, chg = 0, dsg = 0;
static uint16_t dsg_ma = 0;
static uint32_t now = 1000;

static int h_read(power_meas *m) { if (read_fail) return -1; *m = M; return 0; }
static void h_chg(int on) { chg = on; }
static void h_dsg(int on, uint16_t ma) { dsg = on; dsg_ma = on ? ma : 0; }
static int h_alert(void) { return alert; }
static int h_arm(int dir, int32_t lim) { (void)dir; (void)lim; return 0; }
static int h_clear(void) { alert = 0; return 0; }
static uint32_t h_ms(void) { return now; }
static void h_puts(const char *s) { fputs(s, stdout); fputc('\n', stdout); fflush(stdout); }
static const power_hal H = { h_read, h_chg, h_dsg, h_alert, h_arm, h_clear, h_ms, h_puts, "esp32c3_power" };

int main(int argc, char **argv) {
    static power_state st;
    char line[128];
    power_init(&st, &H, argc > 1 ? argv[1] : NULL);
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == '#') {
            long a, b, c, d;
            if (line[1] == 'M' && sscanf(line + 2, "%ld %ld %ld %ld", &a, &b, &c, &d) == 4) {
                M.mv = a; M.ma = b; M.t_pack_dc = (int16_t)c; M.t_load_dc = (int16_t)d;
            } else if (line[1] == 'F') read_fail = atoi(line + 2);
            else if (line[1] == 'A') alert = atoi(line + 2);
            else if (line[1] == 'T') {
                long ms = atol(line + 2), t;
                for (t = 0; t < ms; t += 10) { now += 10; power_tick(&st); }
            } else if (line[1] == 'Q') {
                printf("Q %d %d %u\n", chg, dsg, dsg_ma); fflush(stdout); continue;
            }
            printf("#\n"); fflush(stdout);
            continue;
        }
        for (char *p = line; *p; p++) power_feed(&st, *p);
    }
    return 0;
}
