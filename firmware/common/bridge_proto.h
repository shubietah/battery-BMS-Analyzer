/* battery-BMS-Analyzer SMBus bridge firmware — shared protocol core (hardware independent).
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 shubietah.com
 *
 * Our own independent implementation. It does NOT contain or derive from OpenBatteryInformation (GPL-3.0)
 * or any other third-party firmware. Only the text protocol below is shared on the wire.
 *
 * Protocol (115200 baud, newline-terminated, host -> board / board -> host):
 *   V            -> V fwstudio-diy-bridge <version> <board>    identify (used to verify a flash)
 *   R <cmd hex>  -> R <word hex4>                              SMBus read word (read only)
 *   B <cmd hex>  -> B <hex bytes>                              SMBus block read (read only): the bytes the gauge
 *                                                              returns after its length byte (0-32), e.g. the
 *                                                              manufacturer / device name strings
 *   W <word hex> -> K                                          SMBus write word to ManufacturerAccess
 *                                                              (command 0x00) ONLY
 *   anything bad -> E <message>
 * The board can never write any SMBus command other than 0x00.
 */
#ifndef BRIDGE_PROTO_H
#define BRIDGE_PROTO_H
#include <stdint.h>

#define BRIDGE_FW_VERSION 3          /* bump on every firmware change; the app compares this number */
#define BRIDGE_SBS_ADDR   0x0B       /* 7-bit SBS battery address */
#define BRIDGE_MAC_CMD    0x00       /* ManufacturerAccess: the ONLY command ever written */
#define BRIDGE_LINE_MAX   24
#define BRIDGE_BLOCK_MAX  32       /* SMBus block data is at most 32 bytes */

typedef struct {
    /* return 0 on success. read: *w gets the little-endian word. write_mac: writes cmd 0x00 + word LSB first */
    int  (*smb_read_word)(uint8_t cmd, uint16_t *w);
    /* block read: buf holds up to BRIDGE_BLOCK_MAX bytes, *len gets the count the gauge reported; 0 = success */
    int  (*smb_read_block)(uint8_t cmd, uint8_t *buf, uint8_t *len);
    int  (*smb_write_mac)(uint16_t w);
    void (*puts_line)(const char *s);     /* sends s plus "\n" */
    const char *board;                    /* "uno", "esp32c3", ... */
} bridge_hal;

/* Feed one received byte; executes a command when a newline arrives. */
void bridge_feed(const bridge_hal *hal, char c);
/* Execute one complete line (exposed for host tests). */
void bridge_exec(const bridge_hal *hal, const char *line);

#endif
