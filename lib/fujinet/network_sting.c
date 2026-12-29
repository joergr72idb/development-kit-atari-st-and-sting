/* SPDX-License-Identifier: GPL-3.0-only, from Quest of the Four
 * Atari ST: fujinet-lib's network calls on STinG's TCP API, so a program
 * runs unchanged. Copied from Quest of the Four (clients/atarist/network_sting.c).
 *
 * STinG (the TCP/IP stack for TOS) must be loaded: AUTO\STING.PRG. In Hatari the Atari ST kit's
 * SLIP bridge is the other end of the serial cable (make run); seen from the ST, the PC
 * running the bridge is 10.0.2.2. A real ST uses the same STinG setup over a serial cable, or any
 * other STinG network driver (e.g. TheHulk's cartridge) - this file does not care which.
 *
 * STinG is Pure C code: its functions take 16-bit arguments and may change d2/a2. This client is
 * built with 32-bit int, so every call goes through st_call (stcall.S). The TPL offsets below are
 * STinG 1.26's (TRANSPRT.H); see sting/stingapi.h of the Atari ST kit.
 */
#include <osbind.h>
#include <string.h>
#include <stdlib.h>
#include "fujinet-network.h"

long st_call(void *fn, const unsigned short *words, long nwords);

/* the TPL: a table of function pointers after three name pointers (STinG 1.26) */
enum { T_TCP_OPEN = 10, T_TCP_CLOSE = 11, T_TCP_SEND = 12, T_TCP_WAIT_STATE = 13,
       T_CNBYTE_COUNT = 19, T_CNGET_BLOCK = 22, T_RESOLVE = 24 };

#define E_OBUFFULL  -1
#define E_NODATA    -2
#define TESTABLISH   4

static void **tpl;
static short handle = -1;

#define HI(x) ((unsigned short)((unsigned long)(x) >> 16))
#define LO(x) ((unsigned short)(unsigned long)(x))

static short call(int fn, const unsigned short *w, long n)
{
    return (short)st_call(tpl[fn], w, n);
}

static long cookie;
static long find_sting(void)
{
    long *jar = *(long **)0x5A0;
    cookie = 0;
    for (; jar && jar[0]; jar += 2)
        if (jar[0] == 0x5354694BL) {        /* 'STiK' */
            cookie = jar[1];
            break;
        }
    return 0;
}

uint8_t network_init(void)
{
    char *drivers;
    unsigned short w[2];

    Supexec(find_sting);
    drivers = (char *)cookie;
    if (!drivers || memcmp(drivers, "STiKmagic", 10) != 0)
        return FN_ERR_NO_DEVICE;            /* no STinG: "NO NETWORK DEVICE FOUND" */
    /* DRV_LIST: magic[10], then get_dftab(name) */
    w[0] = HI("TRANSPORT_TCPIP");
    w[1] = LO("TRANSPORT_TCPIP");
    tpl = (void **)st_call(*(void **)(drivers + 10), w, 2);
    return tpl ? FN_ERR_OK : FN_ERR_NO_DEVICE;
}

void network_shutdown(void)
{
    if (handle >= 0)
        network_close(0);
}

static int parse_ip(const char *s, int n, unsigned long *ip)
{
    unsigned long v = 0, part = 0;
    int dots = 0, digits = 0, i;
    for (i = 0; i < n; ++i) {
        if (s[i] >= '0' && s[i] <= '9') {
            part = part * 10 + (s[i] - '0');
            if (part > 255 || ++digits > 3)
                return 0;
        } else if (s[i] == '.' && digits && dots < 3) {
            v = v << 8 | part;
            part = digits = 0;
            ++dots;
        } else
            return 0;
    }
    if (dots != 3 || !digits)
        return 0;
    *ip = v << 8 | part;
    return 1;
}

/* "N:TCP://host:port/" -> TCP_open, wait up to 10 s for the connection */
uint8_t network_open(const char *devicespec, uint8_t mode, uint8_t trans)
{
    const char *p = strstr(devicespec, "://"), *colon;
    char host[48];
    unsigned long ip;
    unsigned short port, w[8];
    short r;
    int n;

    (void)mode;
    (void)trans;
    if (!tpl || !p)
        return FN_ERR_IO_ERROR;
    p += 3;
    colon = strchr(p, ':');
    if (!colon || colon - p >= (int)sizeof host)
        return FN_ERR_IO_ERROR;
    n = colon - p;
    port = (unsigned short)atoi(colon + 1);
    if (!parse_ip(p, n, &ip)) {             /* a name: STinG's resolver (DNS) */
        unsigned long list[2];
        memcpy(host, p, n);
        host[n] = 0;
        w[0] = HI(host); w[1] = LO(host);
        w[2] = 0; w[3] = 0;                 /* char **real: not wanted */
        w[4] = HI(list); w[5] = LO(list);
        w[6] = 2;
        if (call(T_RESOLVE, w, 7) <= 0)
            return FN_ERR_IO_ERROR;
        ip = list[0];
    }
    w[0] = HI(ip); w[1] = LO(ip);
    w[2] = port;
    w[3] = 0;                               /* type of service */
    w[4] = 4096;                            /* send buffer */
    r = call(T_TCP_OPEN, w, 5);
    if (r < 0)
        return FN_ERR_IO_ERROR;
    handle = r;
    w[0] = (unsigned short)handle;
    w[1] = TESTABLISH;
    w[2] = 10;                              /* seconds */
    if (call(T_TCP_WAIT_STATE, w, 3) != 0) {
        network_close(0);
        return FN_ERR_IO_ERROR;
    }
    return FN_ERR_OK;
}

uint8_t network_close(const char *devicespec)
{
    unsigned short w[4];
    (void)devicespec;
    if (handle < 0)
        return FN_ERR_OK;
    w[0] = (unsigned short)handle;
    w[1] = 0;                               /* don't wait for the other side */
    w[2] = 0; w[3] = 0;                     /* int16 *result: not wanted */
    call(T_TCP_CLOSE, w, 4);
    handle = -1;
    return FN_ERR_OK;
}

uint8_t network_status(const char *devicespec, uint16_t *bw, uint8_t *c, uint8_t *err)
{
    unsigned short w[1];
    short n;
    (void)devicespec;
    *bw = 0;
    *c = 0;
    *err = 0;
    if (handle < 0)
        return FN_ERR_OK;
    w[0] = (unsigned short)handle;
    n = call(T_CNBYTE_COUNT, w, 1);
    if (n > 0) {
        *bw = (uint16_t)n;
        *c = 1;
    } else if (n == 0 || n == E_NODATA)
        *c = 1;                             /* connected, nothing waiting */
    return FN_ERR_OK;                       /* E_EOF and errors: *c = 0 = the server is gone */
}

int16_t network_read_nb(const char *devicespec, void *dst, uint16_t len)
{
    unsigned short w[4];
    short n;
    (void)devicespec;
    if (handle < 0)
        return 0;
    w[0] = (unsigned short)handle;
    w[1] = HI(dst); w[2] = LO(dst);
    w[3] = len > 0x7fff ? 0x7fff : len;
    n = call(T_CNGET_BLOCK, w, 4);
    return n > 0 ? n : 0;
}

/* The weather client runs in user mode (STinG's resolve() fails in supervisor mode): the timer
   _hz_200 is read through Supexec. (Quest's client runs in supervisor mode and reads it directly.) */
static unsigned long hz_ticks;
static long read_hz200(void)
{
    hz_ticks = *(volatile unsigned long *)0x4BA;
    return 0;
}
static unsigned long hz200(void)
{
    Supexec(read_hz200);
    return hz_ticks;
}

uint8_t network_write(const char *devicespec, const void *src, uint16_t len)
{
    unsigned short w[4];
    unsigned long t = hz200();
    short r;
    (void)devicespec;
    if (handle < 0)
        return FN_ERR_IO_ERROR;
    w[0] = (unsigned short)handle;
    w[1] = HI(src); w[2] = LO(src);
    w[3] = len;
    while ((r = call(T_TCP_SEND, w, 4)) == E_OBUFFULL && hz200() - t < 1000)
        ;                                   /* STinG sends in its own thread: wait up to 5 s */
    return r == 0 ? FN_ERR_OK : FN_ERR_IO_ERROR;
}
