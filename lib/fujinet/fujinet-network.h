/* SPDX-License-Identifier: GPL-3.0-only, from Quest of the Four
 * Atari ST: the part of fujinet-lib's network API the core uses, implemented on
 * STinG (network_sting.c). Same names and values as fujinet-lib, so the core is unchanged. */
#ifndef FUJINET_NETWORK_H
#define FUJINET_NETWORK_H

#include <stdint.h>

#define FN_ERR_OK        0x00
#define FN_ERR_IO_ERROR  0x01
#define FN_ERR_NO_DEVICE 0x05

#define OPEN_MODE_RW     0x0C
#define OPEN_TRANS_NONE  0x00

uint8_t network_init(void);
uint8_t network_open(const char *devicespec, uint8_t mode, uint8_t trans);
uint8_t network_close(const char *devicespec);
uint8_t network_status(const char *devicespec, uint16_t *bw, uint8_t *c, uint8_t *err);
int16_t network_read_nb(const char *devicespec, void *buf, uint16_t len);
uint8_t network_write(const char *devicespec, const void *buf, uint16_t len);

void network_shutdown(void);

#endif
