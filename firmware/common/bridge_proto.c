/* SPDX-License-Identifier: MIT  — see bridge_proto.h */
#include "bridge_proto.h"
#include <stdio.h>
#include <string.h>

static int parse_hex(const char *s, long maxv, long *out) {
    long v = 0; int n = 0;
    while (*s == ' ') s++;
    for (; *s; s++, n++) {
        char c = *s; int d;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else return -1;
        v = v * 16 + d;
        if (n >= 4 || v > maxv) return -1;
    }
    if (!n) return -1;
    *out = v;
    return 0;
}

void bridge_exec(const bridge_hal *hal, const char *line) {
    char out[2 + 2 * BRIDGE_BLOCK_MAX + 4];
    long v;
    uint16_t w;
    uint8_t blk[BRIDGE_BLOCK_MAX], n, i;
    if (!line[0]) return;
    if (line[0] == 'V' && line[1] == 0) {
        snprintf(out, sizeof out, "V fwstudio-diy-bridge %d %s", BRIDGE_FW_VERSION, hal->board);
        hal->puts_line(out);
    } else if (line[0] == 'R' && line[1] == ' ') {
        if (parse_hex(line + 2, 0xFF, &v)) { hal->puts_line("E bad command"); return; }
        if (hal->smb_read_word((uint8_t)v, &w)) { hal->puts_line("E no ack or short read"); return; }
        snprintf(out, sizeof out, "R %04X", (unsigned)w);
        hal->puts_line(out);
    } else if (line[0] == 'B' && line[1] == ' ') {
        static const char HX[] = "0123456789ABCDEF";
        if (parse_hex(line + 2, 0xFF, &v)) { hal->puts_line("E bad command"); return; }
        n = 0;
        if (hal->smb_read_block((uint8_t)v, blk, &n) || n > BRIDGE_BLOCK_MAX) { hal->puts_line("E no ack or bad block"); return; }
        out[0] = 'B'; out[1] = ' ';
        for (i = 0; i < n; i++) { out[2 + 2 * i] = HX[blk[i] >> 4]; out[3 + 2 * i] = HX[blk[i] & 15]; }
        out[2 + 2 * n] = 0;
        hal->puts_line(out);
    } else if (line[0] == 'W' && line[1] == ' ') {
        if (parse_hex(line + 2, 0xFFFF, &v)) { hal->puts_line("E bad word"); return; }
        /* the HAL write function takes only the word: it can only ever address command 0x00 */
        hal->puts_line(hal->smb_write_mac((uint16_t)v) ? "E write not acked" : "K");
    } else {
        hal->puts_line("E unknown command");
    }
}

void bridge_feed(const bridge_hal *hal, char c) {
    static char buf[BRIDGE_LINE_MAX];
    static uint8_t n = 0, over = 0;
    if (c == '\n' || c == '\r') {
        if (over) hal->puts_line("E line too long");
        else { buf[n] = 0; bridge_exec(hal, buf); }
        n = 0; over = 0;
    } else if (n < BRIDGE_LINE_MAX - 1) {
        buf[n++] = c;
    } else {
        over = 1;
    }
}
