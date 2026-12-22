/* SPDX-License-Identifier: MIT  — see power_proto.h */
#include "power_proto.h"
#include <stdio.h>
#include <string.h>

/* decimal, optional leading spaces, at most 6 digits, no sign. Returns pointer after the number or NULL. */
static const char *parse_dec(const char *s, long maxv, long *out) {
    long v = 0; int n = 0;
    while (*s == ' ') s++;
    for (; *s >= '0' && *s <= '9'; s++, n++) {
        v = v * 10 + (*s - '0');
        if (n >= 6 || v > maxv) return NULL;
    }
    if (!n || (*s && *s != ' ')) return NULL;
    *out = v;
    return s;
}

static int temp_valid(int16_t t) {
    return t != POWER_TEMP_NA && t > POWER_TMIN_VALID_DC && t < POWER_TMAX_VALID_DC;
}

static void all_off(power_state *st) {
    st->hal->set_charge(0);
    st->hal->set_discharge(0, 0);
}

static void trip(power_state *st, const char *why) {
    all_off(st);
    st->state = POWER_TRIP;
    strncpy(st->reason, why, sizeof st->reason - 1);
    st->reason[sizeof st->reason - 1] = 0;
}

void power_init(power_state *st, const power_hal *hal, const char *boot_trip) {
    memset(st, 0, sizeof *st);
    st->hal = hal;
    all_off(st);
    st->state = POWER_OFF;
    strcpy(st->reason, "-");
    st->last_line_ms = hal->millis();
    if (boot_trip) trip(st, boot_trip);
}

/* fresh reading for a start decision; 0 = usable */
static int fresh(power_state *st) {
    power_meas m;
    if (st->hal->read(&m)) return -1;
    st->m = m; st->have_m = 1; st->fails = 0;
    return 0;
}

/* common start checks; returns an error text or NULL */
static const char *start_check(power_state *st) {
    if (st->state == POWER_TRIP) return "E tripped, send X to clear";
    if (!st->armed) return "E no limits, send L first";
    if (st->hal->alert_active()) return "E hardware alert active";
    if (fresh(st)) return "E sensor read failed";
    if (!temp_valid(st->m.t_pack_dc) || !temp_valid(st->m.t_load_dc)) return "E temperature sensor fault";
    if (st->m.t_pack_dc >= st->tmax_dc) return "E pack too hot";
    if (st->m.t_load_dc >= POWER_TLOAD_MAX_DC) return "E load too hot";
    return NULL;
}

static void put_status(power_state *st) {
    static const char *NAMES[] = {"OFF", "CHG", "DSG", "TRIP"};
    char out[96], mv[12], ma[12], tp[8], tl[8];
    if (st->have_m) {
        snprintf(mv, sizeof mv, "%ld", (long)st->m.mv);
        snprintf(ma, sizeof ma, "%ld", (long)st->m.ma);
    } else {
        strcpy(mv, "NA"); strcpy(ma, "NA");
    }
    if (st->have_m && temp_valid(st->m.t_pack_dc)) snprintf(tp, sizeof tp, "%d", st->m.t_pack_dc); else strcpy(tp, "NA");
    if (st->have_m && temp_valid(st->m.t_load_dc)) snprintf(tl, sizeof tl, "%d", st->m.t_load_dc); else strcpy(tl, "NA");
    snprintf(out, sizeof out, "S %s %s %s %s %s %s", NAMES[st->state], mv, ma, tp, tl, st->reason);
    st->hal->puts_line(out);
}

void power_exec(power_state *st, const char *line) {
    const power_hal *hal = st->hal;
    char out[160];
    long v;
    const char *p;
    const char *err;
    if (!line[0]) return;
    if (!strchr("VILCDOXS", line[0]) || (line[1] && line[1] != ' ') || (strchr("VISOXC", line[0]) && line[1])) {
        hal->puts_line("E unknown command"); return;
    }
    st->last_line_ms = hal->millis();          /* a recognised command: the host is alive */
    switch (line[0]) {
    case 'V':
        snprintf(out, sizeof out, "V fwstudio-diy-power %d %s", POWER_FW_VERSION, hal->board);
        hal->puts_line(out);
        return;
    case 'I':
        snprintf(out, sizeof out, "I shunt_mohm=%d vmax_abs=%d imax_abs=%d tmax_abs=%d tload_max=%d load_fs=%d wd_min=%d wd_max=%d",
                 POWER_SHUNT_MOHM, POWER_VMAX_ABS_MV, POWER_IMAX_ABS_MA, POWER_TMAX_ABS_DC, POWER_TLOAD_MAX_DC,
                 POWER_LOAD_FS_MA, POWER_WD_MIN_MS, POWER_WD_MAX_MS);
        hal->puts_line(out);
        return;
    case 'S':
        put_status(st);
        return;
    case 'O':
        all_off(st);
        if (st->state != POWER_TRIP) st->state = POWER_OFF;
        hal->puts_line("K");
        return;
    case 'X':
        if (st->state == POWER_CHG || st->state == POWER_DSG) { hal->puts_line("E outputs on, send O first"); return; }
        all_off(st);
        if (hal->alert_clear() || hal->alert_active()) { hal->puts_line("E hardware alert still active"); return; }
        st->state = POWER_OFF;
        strcpy(st->reason, "-");
        hal->puts_line("K");
        return;
    case 'L': {
        long vmax, vmin, imax, tmax, wd;
        if (st->state == POWER_CHG || st->state == POWER_DSG) { hal->puts_line("E outputs on, send O first"); return; }
        p = line + 1;
        if (!(p = parse_dec(p, 999999, &vmax)) || !(p = parse_dec(p, 999999, &vmin)) || !(p = parse_dec(p, 999999, &imax)) ||
            !(p = parse_dec(p, 999999, &tmax)) || !(p = parse_dec(p, 999999, &wd)) || *p) {
            hal->puts_line("E need L vmax vmin imax tmax wd"); return;
        }
        if (vmax > POWER_VMAX_ABS_MV || vmin < 1000 || vmin >= vmax) { hal->puts_line("E voltage limits out of range"); return; }
        if (imax < 1 || imax > POWER_IMAX_ABS_MA) { hal->puts_line("E current limit out of range"); return; }
        if (tmax < 1 || tmax > POWER_TMAX_ABS_DC) { hal->puts_line("E temperature limit out of range"); return; }
        if (wd < POWER_WD_MIN_MS || wd > POWER_WD_MAX_MS) { hal->puts_line("E watchdog out of range"); return; }
        st->vmax_mv = vmax; st->vmin_mv = vmin; st->imax_ma = imax; st->tmax_dc = tmax; st->wd_ms = wd;
        st->armed = 1;
        hal->puts_line("K");
        return;
    }
    case 'C':
        if (st->state == POWER_CHG) { hal->puts_line("K"); return; }
        if (st->state == POWER_DSG) { hal->puts_line("E discharge on, send O first"); return; }
        if ((err = start_check(st))) { hal->puts_line(err); return; }
        if (st->m.mv <= st->vmin_mv) { hal->puts_line("E pack voltage at or below vmin (protection open or deeply discharged)"); return; }
        if (st->m.mv >= st->vmax_mv) { hal->puts_line("E pack voltage at or above vmax"); return; }
        if (hal->alert_arm(+1, st->imax_ma)) { hal->puts_line("E could not arm the hardware alert"); return; }
        st->last_line_ms = hal->millis();
        hal->set_charge(1);
        st->state = POWER_CHG;
        hal->puts_line("K");
        return;
    case 'D':
        if (!parse_dec(line + 1, 65535, &v)) { hal->puts_line("E need D mA"); return; }
        if (st->state == POWER_CHG) { hal->puts_line("E charge on, send O first"); return; }
        if (st->state == POWER_DSG) { hal->puts_line("E discharge already on, send O first"); return; }
        if ((err = start_check(st))) { hal->puts_line(err); return; }
        if (v > st->imax_ma || v > POWER_LOAD_FS_MA) { hal->puts_line("E set point above the current limit"); return; }
        if (st->m.mv <= st->vmin_mv) { hal->puts_line("E pack voltage at or below vmin"); return; }
        if (st->m.mv > POWER_VMAX_ABS_MV) { hal->puts_line("E pack voltage above the board rating"); return; }
        if (hal->alert_arm(-1, st->imax_ma)) { hal->puts_line("E could not arm the hardware alert"); return; }
        st->last_line_ms = hal->millis();
        hal->set_discharge(1, (uint16_t)v);
        st->state = POWER_DSG;
        hal->puts_line("K");
        return;
    }
}

void power_feed(power_state *st, char c) {
    if (c == '\n' || c == '\r') {
        if (st->over) st->hal->puts_line("E line too long");
        else { st->buf[st->n] = 0; power_exec(st, st->buf); }
        st->n = 0; st->over = 0;
    } else if (st->n < POWER_LINE_MAX - 1) {
        st->buf[st->n++] = c;
    } else {
        st->over = 1;
    }
}

#define REVERSE_MA 200   /* current the wrong way for the active output: wiring fault or back-feed */

void power_tick(power_state *st) {
    const power_hal *hal = st->hal;
    power_meas m;
    int on = st->state == POWER_CHG || st->state == POWER_DSG;
    if (hal->read(&m)) {
        st->have_m = 0;
        if (++st->fails >= POWER_SENSOR_FAILS && on) trip(st, "SENSOR");
        return;
    }
    st->fails = 0; st->m = m; st->have_m = 1;
    if (!on) return;
    if (hal->alert_active()) { trip(st, "HW_OC"); return; }
    if (m.ma > st->imax_ma || -m.ma > st->imax_ma) { trip(st, "OVERCURRENT"); return; }
    if (st->state == POWER_CHG && m.mv >= st->vmax_mv) { trip(st, "OVERVOLT"); return; }
    if (st->state == POWER_DSG && m.mv <= st->vmin_mv) { trip(st, "UNDERVOLT"); return; }
    if ((st->state == POWER_CHG && m.ma < -REVERSE_MA) || (st->state == POWER_DSG && m.ma > REVERSE_MA)) { trip(st, "REVERSE"); return; }
    if (!temp_valid(m.t_pack_dc) || !temp_valid(m.t_load_dc)) { trip(st, "SENSOR"); return; }
    if (m.t_pack_dc >= st->tmax_dc) { trip(st, "OVERTEMP"); return; }
    if (m.t_load_dc >= POWER_TLOAD_MAX_DC) { trip(st, "LOAD_HOT"); return; }
    if ((uint32_t)(hal->millis() - st->last_line_ms) > (uint32_t)st->wd_ms) { trip(st, "LINK"); return; }
}
