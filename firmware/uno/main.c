/* battery-BMS-Analyzer SMBus bridge — Arduino Uno / Nano (ATmega328P @ 16 MHz), bare-metal AVR C.
 * SPDX-License-Identifier: MIT   Copyright (c) 2026 shubietah.com
 *
 * Own implementation: no Arduino core, no Wire library, no third-party code. UART 115200 8N1 on the USB
 * serial chip; TWI (I2C/SMBus) master at ~100 kHz on SDA=A4, SCL=A5.
 *
 * ELECTRICAL: this firmware does NOT enable the ATmega's internal pull-ups (the Arduino Wire library would,
 * pulling SDA/SCL up to 5 V). Use external ~4.7 kOhm pull-ups to the PACK-side 3.3 V and a bidirectional
 * level shifter between the Uno (5 V) and the pack. See docs/HARDWARE.md.
 */
#include <avr/io.h>
#include <util/delay.h>
#include <stdint.h>
#include "../common/bridge_proto.h"

#ifndef F_CPU
#define F_CPU 16000000UL
#endif

/* ---- UART ---- */
static void uart_init(void) {
    UBRR0 = (F_CPU / 8 / 115200) - 1;           /* U2X0 mode: 16 -> 115.2k, error 2.1% */
    UCSR0A = _BV(U2X0);
    UCSR0B = _BV(RXEN0) | _BV(TXEN0);
    UCSR0C = _BV(UCSZ01) | _BV(UCSZ00);         /* 8N1 */
}
static void uart_putc(char c) { while (!(UCSR0A & _BV(UDRE0))) {} UDR0 = c; }
static void uart_puts_line(const char *s) { while (*s) uart_putc(*s++); uart_putc('\n'); }

/* ---- TWI master with timeouts (never hangs on a stuck bus) ---- */
#define TW_START 0x08
#define TW_REP_START 0x10
#define TW_MT_SLA_ACK 0x18
#define TW_MT_DATA_ACK 0x28
#define TW_MR_SLA_ACK 0x40
#define TW_MR_DATA_ACK 0x50
#define TW_MR_DATA_NACK 0x58

static int twi_wait(void) {
    uint16_t t = 0;
    while (!(TWCR & _BV(TWINT))) { if (++t > 20000) return -1; _delay_us(5); }
    return 0;
}
static int twi_cmd(uint8_t cr, uint8_t expect) {
    TWCR = cr | _BV(TWINT) | _BV(TWEN);
    if (twi_wait()) return -1;
    return ((TWSR & 0xF8) == expect) ? 0 : -1;
}
static void twi_stop(void) { TWCR = _BV(TWINT) | _BV(TWEN) | _BV(TWSTO); _delay_us(20); }
static int twi_send(uint8_t b, uint8_t expect) { TWDR = b; return twi_cmd(0, expect); }
static void twi_init(void) {
    PORTC &= ~(_BV(PC4) | _BV(PC5));            /* internal pull-ups OFF (external pull-ups to 3.3 V) */
    TWSR = 0; TWBR = ((F_CPU / 100000UL) - 16) / 2;   /* 100 kHz */
    TWCR = _BV(TWEN);
}

static int smb_read_word(uint8_t cmd, uint16_t *w) {
    uint8_t lo, hi; int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(cmd, TW_MT_DATA_ACK)) goto out;
    if (twi_cmd(_BV(TWSTA), TW_REP_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 1, TW_MR_SLA_ACK)) goto out;
    if (twi_cmd(_BV(TWEA), TW_MR_DATA_ACK)) goto out;
    lo = TWDR;
    if (twi_cmd(0, TW_MR_DATA_NACK)) goto out;  /* NACK the last byte */
    hi = TWDR;
    *w = ((uint16_t)hi << 8) | lo;
    rc = 0;
out:
    twi_stop();
    return rc;
}

/* SMBus block read (read only): cmd, repeated start, length byte, then that many data bytes (last one NACKed). */
static int smb_read_block(uint8_t cmd, uint8_t *buf, uint8_t *len) {
    uint8_t n, i; int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(cmd, TW_MT_DATA_ACK)) goto out;
    if (twi_cmd(_BV(TWSTA), TW_REP_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 1, TW_MR_SLA_ACK)) goto out;
    if (twi_cmd(_BV(TWEA), TW_MR_DATA_ACK)) goto out;          /* length byte, ACK */
    n = TWDR;
    if (n > BRIDGE_BLOCK_MAX) goto out;
    for (i = 0; i < n; i++) {
        if (i + 1 < n) { if (twi_cmd(_BV(TWEA), TW_MR_DATA_ACK)) goto out; }
        else           { if (twi_cmd(0, TW_MR_DATA_NACK)) goto out; }   /* NACK the last byte */
        buf[i] = TWDR;
    }
    *len = n;
    rc = 0;
out:
    twi_stop();
    return rc;
}

/* Write path 1 of 3: SBS command 0x00 (ManufacturerAccess), word sent LSB first. */
static int smb_write_mac(uint16_t w) {
    int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(BRIDGE_MAC_CMD, TW_MT_DATA_ACK)) goto out;
    if (twi_send((uint8_t)(w & 0xFF), TW_MT_DATA_ACK)) goto out;
    if (twi_send((uint8_t)(w >> 8), TW_MT_DATA_ACK)) goto out;
    rc = 0;
out:
    twi_stop();
    return rc;
}

/* v4: block write of exactly 20 bytes to ManufacturerInput (0x2F) at 0x0B: cmd, count, data. */
static int smb_write_input(const uint8_t *buf) {
    uint8_t i; int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_SBS_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(BRIDGE_INPUT_CMD, TW_MT_DATA_ACK)) goto out;
    if (twi_send(BRIDGE_INPUT_LEN, TW_MT_DATA_ACK)) goto out;
    for (i = 0; i < BRIDGE_INPUT_LEN; i++)
        if (twi_send(buf[i], TW_MT_DATA_ACK)) goto out;
    rc = 0;
out:
    twi_stop();
    return rc;
}

/* v4: I2C gauge at 0x55, register 0x3E (AltManufacturerAccess) only, word LSB first. */
static int i2c_write_altmac(uint16_t w) {
    int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_I2C_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(BRIDGE_ALTMAC_REG, TW_MT_DATA_ACK)) goto out;
    if (twi_send((uint8_t)(w & 0xFF), TW_MT_DATA_ACK)) goto out;
    if (twi_send((uint8_t)(w >> 8), TW_MT_DATA_ACK)) goto out;
    rc = 0;
out:
    twi_stop();
    return rc;
}

/* v4: read n bytes from register reg of the I2C gauge at 0x55 (read only). */
static int i2c_read(uint8_t reg, uint8_t *buf, uint8_t n) {
    uint8_t i; int rc = -1;
    if (twi_cmd(_BV(TWSTA), TW_START)) goto out;
    if (twi_send((BRIDGE_I2C_ADDR << 1) | 0, TW_MT_SLA_ACK)) goto out;
    if (twi_send(reg, TW_MT_DATA_ACK)) goto out;
    if (twi_cmd(_BV(TWSTA), TW_REP_START)) goto out;
    if (twi_send((BRIDGE_I2C_ADDR << 1) | 1, TW_MR_SLA_ACK)) goto out;
    for (i = 0; i < n; i++) {
        if (i + 1 < n) { if (twi_cmd(_BV(TWEA), TW_MR_DATA_ACK)) goto out; }
        else           { if (twi_cmd(0, TW_MR_DATA_NACK)) goto out; }
        buf[i] = TWDR;
    }
    rc = 0;
out:
    twi_stop();
    return rc;
}

static const bridge_hal HAL = { smb_read_word, smb_read_block, smb_write_mac, smb_write_input,
                                i2c_write_altmac, i2c_read, uart_puts_line, "uno" };

int main(void) {
    uart_init();
    twi_init();
    for (;;) {
        if (UCSR0A & _BV(RXC0)) bridge_feed(&HAL, (char)UDR0);
    }
}
