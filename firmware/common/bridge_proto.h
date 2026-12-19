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
 *   A <40 hex>   -> K                                          (v4) SMBus block write of EXACTLY 20 bytes to
 *                                                              ManufacturerInput (command 0x2F) ONLY: the
 *                                                              SHA-1/HMAC answer of TI bq30z554-R1 (SLUUA79 9.5)
 *   G <word hex> -> K                                          (v4) I2C write word to AltManufacturerAccess
 *                                                              (register 0x3E) of the I2C gauge at 7-bit 0x55
 *                                                              ONLY (TI bq28z610 / bq78z100, SLUUA65E 12.2)
 *   H <reg> <n>  -> H <hex bytes>                              (v4) I2C read (read only) of n (1-36) bytes from
 *                                                              register <reg> of the gauge at 0x55
 *   anything bad -> E <message>
 * Writes are limited to: SBS 0x0B command 0x00 (one word), SBS 0x0B command 0x2F (one 20-byte block), and
 * I2C 0x55 register 0x3E (one word). Each HAL write function fixes its own target: none takes an address or
 * command argument from the host.
 */
#ifndef BRIDGE_PROTO_H
#define BRIDGE_PROTO_H
#include <stdint.h>

#define BRIDGE_FW_VERSION 4          /* bump on every firmware change; the app compares this number */
#define BRIDGE_SBS_ADDR   0x0B       /* 7-bit SBS battery address */
#define BRIDGE_MAC_CMD    0x00       /* ManufacturerAccess: the ONLY command ever written */
#define BRIDGE_LINE_MAX   48
#define BRIDGE_BLOCK_MAX  32       /* SMBus block data is at most 32 bytes */
#define BRIDGE_INPUT_CMD  0x2F     /* ManufacturerInput: block write target for the bq30z554 HMAC answer */
#define BRIDGE_INPUT_LEN  20       /* exactly one 160-bit digest */
#define BRIDGE_I2C_ADDR   0x55     /* 7-bit address of TI I2C gauges (bq28z610, bq78z100) */
#define BRIDGE_ALTMAC_REG 0x3E     /* AltManufacturerAccess: the only I2C register ever written */
#define BRIDGE_I2C_READ_MAX 36     /* 0x3E..0x61: 2 command + 32 data + checksum + length */

typedef struct {
    /* return 0 on success. read: *w gets the little-endian word. write_mac: writes cmd 0x00 + word LSB first */
    int  (*smb_read_word)(uint8_t cmd, uint16_t *w);
    /* block read: buf holds up to BRIDGE_BLOCK_MAX bytes, *len gets the count the gauge reported; 0 = success */
    int  (*smb_read_block)(uint8_t cmd, uint8_t *buf, uint8_t *len);
    int  (*smb_write_mac)(uint16_t w);
    /* v4: block write of BRIDGE_INPUT_LEN bytes to SBS command 0x2F (count byte added by the HAL) */
    int  (*smb_write_input)(const uint8_t *buf);
    /* v4: I2C gauge at 0x55: write word LSB first to register 0x3E; read n bytes from register reg */
    int  (*i2c_write_altmac)(uint16_t w);
    int  (*i2c_read)(uint8_t reg, uint8_t *buf, uint8_t n);
    void (*puts_line)(const char *s);     /* sends s plus "\n" */
    const char *board;                    /* "uno", "esp32c3", ... */
} bridge_hal;

/* Feed one received byte; executes a command when a newline arrives. */
void bridge_feed(const bridge_hal *hal, char c);
/* Execute one complete line (exposed for host tests). */
void bridge_exec(const bridge_hal *hal, const char *line);

#endif
