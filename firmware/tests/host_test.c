/* Host-side test of the shared bridge protocol core with a fake HAL. SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "../common/bridge_proto.h"

static char outbuf[512]; static int fails = 0;
static int last_cmd = -1, writes = 0; static uint16_t last_word = 0;
static int read_fail = 0, write_fail = 0;

static int hal_read(uint8_t cmd, uint16_t *w) { last_cmd = cmd; if (read_fail) return -1; *w = (uint16_t)(0x1200 + cmd); return 0; }
static int hal_write(uint16_t w) { if (write_fail) return -1; writes++; last_word = w; return 0; }
static void hal_puts(const char *s) { strncat(outbuf, s, sizeof outbuf - strlen(outbuf) - 2); strcat(outbuf, "\n"); }
static int blk_fail = 0, blk_len = 3;
static int hal_block(uint8_t cmd, uint8_t *buf, uint8_t *len) {
    int i; if (blk_fail) return -1;
    for (i = 0; i < blk_len && i < 40; i++) buf[i < BRIDGE_BLOCK_MAX ? i : 0] = (uint8_t)('A' + i);
    *len = (uint8_t)blk_len; (void)cmd; return 0;
}
static uint8_t last_input[20]; static int inputs = 0, alt_writes = 0, i2c_reads = 0; static uint16_t last_alt = 0;
static int hal_input(const uint8_t *b) { memcpy(last_input, b, 20); inputs++; return 0; }
static int hal_alt(uint16_t w) { last_alt = w; alt_writes++; return 0; }
static int hal_i2c_read(uint8_t reg, uint8_t *buf, uint8_t n) { int i; i2c_reads++; for (i = 0; i < n; i++) buf[i] = (uint8_t)(reg + i); return 0; }
static const bridge_hal H = { hal_read, hal_block, hal_write, hal_input, hal_alt, hal_i2c_read, hal_puts, "testboard" };

static void feed(const char *s) { outbuf[0] = 0; for (; *s; s++) bridge_feed(&H, *s); }
static void expect(const char *in, const char *want) {
    char w2[128]; snprintf(w2, sizeof w2, "%s%s", want, want[0] ? "\n" : "");
    feed(in);
    if (strcmp(outbuf, w2)) { printf("FAIL %s -> '%s' (wanted '%s')\n", in, outbuf, want); fails++; }
}
#define EXPECT(in, want) expect(in, want)

int main(void) {
    char want[64];
    snprintf(want, sizeof want, "V fwstudio-diy-bridge %d testboard", BRIDGE_FW_VERSION);
    EXPECT("V\n", want);
    EXPECT("R 09\n", "R 1209");
    EXPECT("R ff\r\n", "R 12FF");
    EXPECT("R 100\n", "E bad command");           /* > 0xFF */
    EXPECT("R zz\n", "E bad command");
    EXPECT("R \n", "E bad command");
    EXPECT("W 0414\n", "K");
    if (last_word != 0x0414 || writes != 1) { printf("FAIL write word\n"); fails++; }
    EXPECT("W 3672\n", "K");
    EXPECT("W 1FFFF\n", "E bad word");              /* > 0xFFFF */
    EXPECT("W xyz\n", "E bad word");
    if (writes != 2) { printf("FAIL rejected writes must not reach the HAL\n"); fails++; }
    EXPECT("B 20\n", "B 414243");                    /* 'A','B','C' */
    blk_len = 0; EXPECT("B 21\n", "B ");               /* empty block */
    blk_len = 32; EXPECT("B 22\n", "B 4142434445464748494A4B4C4D4E4F505152535455565758595A5B5C5D5E5F60");
    blk_len = 33; EXPECT("B 23\n", "E no ack or bad block"); blk_len = 3;   /* length above 32 refused */
    blk_fail = 1; EXPECT("B 20\n", "E no ack or bad block"); blk_fail = 0;
    EXPECT("B zz\n", "E bad command");
    EXPECT("X 1\n", "E unknown command");
    EXPECT("VV\n", "E unknown command");
    EXPECT("W\n", "E unknown command");             /* no argument */
    read_fail = 1; EXPECT("R 09\n", "E no ack or short read"); read_fail = 0;
    write_fail = 1; EXPECT("W 0030\n", "E write not acked"); write_fail = 0;
    EXPECT("\n\n", "");                              /* blank lines are ignored */
    /* over-long line is rejected, then the parser recovers */
    outbuf[0] = 0; { int i; for (i = 0; i < 60; i++) bridge_feed(&H, 'A'); bridge_feed(&H, '\n'); }
    if (strcmp(outbuf, "E line too long\n")) { printf("FAIL long line '%s'\n", outbuf); fails++; }
    EXPECT("R 0D\n", "R 120D");
    /* v4: 0x2F block of exactly 20 bytes */
    EXPECT("A 000102030405060708090A0B0C0D0E0F10111213\n", "K");
    if (inputs != 1 || last_input[0] != 0 || last_input[19] != 0x13) { printf("FAIL input block\n"); fails++; }
    EXPECT("A 0001\n", "E need 20 hex bytes");
    EXPECT("A 000102030405060708090A0B0C0D0E0F1011121314\n", "E need 20 hex bytes");
    EXPECT("A 0g0102030405060708090A0B0C0D0E0F10111213\n", "E need 20 hex bytes");
    if (inputs != 1) { printf("FAIL rejected blocks must not reach the HAL\n"); fails++; }
    /* v4: I2C 0x55 AltManufacturerAccess word and read */
    EXPECT("G 0029\n", "K");
    if (alt_writes != 1 || last_alt != 0x0029) { printf("FAIL alt write\n"); fails++; }
    EXPECT("G 10000\n", "E bad word");
    EXPECT("H 3E 4\n", "H 3E3F4041");
    EXPECT("H 3E 24\n", "H 3E3F404142434445464748494A4B4C4D4E4F505152535455565758595A5B5C5D5E5F6061");
    EXPECT("H 3E 25\n", "E bad command");          /* 37 bytes > 36 */
    EXPECT("H 3E 0\n", "E bad command");
    EXPECT("H 80 2\n", "E bad command");           /* register above 0x7F */
    EXPECT("H 3E\n", "E bad command");
    if (i2c_reads != 2) { printf("FAIL rejected reads must not reach the HAL\n"); fails++; }
    /* no protocol input can ever make the HAL write anything but the MAC word: the write function has no
       command argument at all, which is checked at compile time by its signature (int (*)(uint16_t)). */
    if (fails) { printf("%d FAILURE(S)\n", fails); return 1; }
    printf("bridge protocol host test: all passed\n");
    return 0;
}
