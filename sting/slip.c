/*
 * SLIP.STX - a SLIP port driver for STinG on the ST's serial port (Modem 1), written for the
 * development kit.
 *
 * Why not STinG's SERIAL.STX? It needs the XBIOS call Bconmap (TOS 2 and later, or HSModem
 * on TOS 1), and its last binary (01.15) crashes on EmuTOS's 256 KB image with an address
 * error. This driver uses only what every TOS has: the BIOS character vectors for device 1
 * (AUX = Modem 1) and Rsconf. It works on EmuTOS 192 KB (Hatari) and on a real ST with TOS 1.x.
 *
 * STinG calls send() and receive() from its 200 Hz timer thread (supervisor mode, interrupt
 * level of the interrupted program, below 4): no BIOS traps there, and no waiting for the
 * serial port - the system's own routines are called through the vectors xconstat/xconin/
 * xcostat/xconout, and a datagram that does not fit into the send buffer continues next time.
 *
 * At load time it reads DEFAULT.CFG (defaults in brackets):
 *   SLIP_IP    the ST's address [10.0.2.15]   SLIP_MTU  [1500]   SLIP_BAUD  [19200]
 * sets the serial speed and switches the port on - no control panel needed.
 *
 * The module's structure (loading, the datagram queues, input_ip) follows the gcc-built
 * CART_NET.STX of TheHulk (RetroLoft, https://github.com/RetroLoft/thehulk), which is GPL-2.0 or
 * later - so this file is too, unlike the rest of the kit (MIT):
 *
 * This program is free software; you can redistribute it and/or modify it under the terms of the
 * GNU General Public License as published by the Free Software Foundation; either version 2 of the
 * License, or (at your option) any later version.
 */
#include <osbind.h>
#include <mint/basepage.h>
#include "stingapi.h"

#define NULL ((void *)0)

#define DRIVER_NAME "SLIP.STX"
#define PORT_NAME   "Modem 1"
#define VERSION     "00.01"
#define MOD_DATE    (((2026 - 1980) << 9) | (12 << 5) | 14)

#define AUX         1                   /* BIOS device: the RS-232 port */
#define SLIP_END    0xC0
#define SLIP_ESC    0xDB
#define SLIP_ESC_END 0xDC
#define SLIP_ESC_ESC 0xDD
#define MAXPKT      2048
#define RX_PER_POLL 1024                /* bytes read per STinG call */

TPL *tpl;
STX *stx;

static int16 set_state(PORT *port, int16 state);
static int16 cntrl(PORT *port, uint32 arg, int16 code);
static void send_dgrams(PORT *port);
static void receive_dgrams(PORT *port);

static DRIVER my_driver = {
    set_state, cntrl, send_dgrams, receive_dgrams,
    PORT_NAME, VERSION, MOD_DATE, "development kit for the Atari ST", NULL, NULL
};

static PORT my_port = {
    PORT_NAME, L_SER_PTP, 0, 0L, 0x0a00020fUL, 0xffffff00UL,
    1500, MAXPKT - 48, 0L, NULL, 0L, NULL, 0, &my_driver, NULL
};

static char ser_in[8192], ser_out[2048];   /* bigger serial buffers than TOS's 256 bytes */
static _IOREC *iorec;

static uint8 rxbuf[MAXPKT];
static int16 rxlen, rxesc, rxover;
static uint8 txbuf[2 * MAXPKT + 2];     /* one SLIP-encoded datagram */
static int16 txlen, txpos;

/* ---------- no C library ---------- */

void *memcpy(void *d, const void *s, unsigned long n)
{
    uint8 *dp = d;
    const uint8 *sp = s;
    while (n--)
        *dp++ = *sp++;
    return d;
}

void *memset(void *d, int c, unsigned long n)
{
    uint8 *dp = d;
    while (n--)
        *dp++ = (uint8)c;
    return d;
}

static void say(const char *s) { Cconws(s); }

static void say_num(long n)
{
    char b[12];
    int i = 11;
    b[i] = 0;
    do {
        b[--i] = (char)('0' + n % 10);
        n /= 10;
    } while (n && i);
    say(b + i);
}

static void say_ip(uint32 ip)
{
    say_num(ip >> 24 & 255); say(".");
    say_num(ip >> 16 & 255); say(".");
    say_num(ip >> 8 & 255);  say(".");
    say_num(ip & 255);
}

static long num(const char *s)
{
    long n = 0;
    while (*s == ' ')
        s++;
    while (*s >= '0' && *s <= '9')
        n = n * 10 + (*s++ - '0');
    return n;
}

static int parse_ip(const char *s, uint32 *ip)
{
    uint32 v = 0;
    int part;
    if (!s)
        return 0;
    for (part = 0; part < 4; part++) {
        long n = 0;
        int digits = 0;
        while (*s == ' ')
            s++;
        while (*s >= '0' && *s <= '9') {
            n = n * 10 + (*s++ - '0');
            digits++;
        }
        if (!digits || n > 255)
            return 0;
        v = v << 8 | n;
        if (part < 3 && *s++ != '.')
            return 0;
    }
    *ip = v;
    return 1;
}

static const char *var(const char *name)        /* NULL when not set ("0" from STinG) */
{
    const char *v = tpl->getvstr(name);
    return (v && v[0] && !(v[0] == '0' && v[1] == 0)) ? v : NULL;
}

/* ---------- the serial port through the BIOS vectors (supervisor mode) ---------- */

typedef long (*BFN)(int16 dev);
typedef long (*BOUT)(int16 dev, int16 c);
#define XCONSTAT ((BFN *)0x51e)
#define XCONIN   ((BFN *)0x53e)
#define XCOSTAT  ((BFN *)0x55e)
#define XCONOUT  ((BOUT *)0x57e)

static int rx_ready(void) { return XCONSTAT[AUX](AUX) != 0; }
static uint8 rx_byte(void) { return (uint8)XCONIN[AUX](AUX); }
static int tx_ready(void) { return XCOSTAT[AUX](AUX) != 0; }
static void tx_byte(uint8 c) { XCONOUT[AUX](AUX, c); }

/* ---------- receive: SLIP -> datagrams for STinG ---------- */

static void input_ip(const uint8 *ip, int16 len)
{
    IP_DGRAM *dg, **q;
    int16 hlen = (int16)((ip[0] & 15) * 4);
    int16 total = (int16)(ip[2] << 8 | ip[3]);

    if (len < 20 || (ip[0] >> 4) != 4 || hlen < 20 || total > len || hlen > total) {
        my_port.stat_dropped++;
        return;
    }
    dg = tpl->KRmalloc(sizeof(IP_DGRAM));
    if (!dg) {
        my_port.stat_dropped++;
        return;
    }
    memcpy(dg->hdr, ip, 20);
    dg->opt_length = (int16)(hlen - 20);
    dg->pkt_length = (int16)(total - hlen);
    dg->options = tpl->KRmalloc(dg->opt_length ? dg->opt_length : 1);
    dg->pkt_data = tpl->KRmalloc(dg->pkt_length ? dg->pkt_length : 1);
    if (!dg->options || !dg->pkt_data) {
        stx->IP_discard(dg, 1);
        my_port.stat_dropped++;
        return;
    }
    memcpy(dg->options, ip + 20, dg->opt_length);
    memcpy(dg->pkt_data, ip + hlen, dg->pkt_length);
    dg->recvd = &my_port;
    dg->next = NULL;
    stx->set_dgram_ttl(dg);
    for (q = &my_port.receive; *q; q = &(*q)->next)
        ;
    *q = dg;
    my_port.stat_rcv_data += total;
}

static void receive_dgrams(PORT *port)
{
    int n;
    if (port != &my_port || !my_port.active)
        return;
    for (n = 0; n < RX_PER_POLL && rx_ready(); n++) {
        uint8 c = rx_byte();
        if (c == SLIP_END) {
            if (rxlen && !rxover)
                input_ip(rxbuf, rxlen);
            rxlen = rxesc = rxover = 0;
            continue;
        }
        if (c == SLIP_ESC) {
            rxesc = 1;
            continue;
        }
        if (rxesc) {
            c = c == SLIP_ESC_END ? SLIP_END : c == SLIP_ESC_ESC ? SLIP_ESC : c;
            rxesc = 0;
        }
        if (rxlen < MAXPKT)
            rxbuf[rxlen++] = c;
        else
            rxover = 1;
    }
}

/* ---------- send: datagrams from STinG -> SLIP ---------- */

static void put(uint8 c)
{
    if (c == SLIP_END) {
        txbuf[txlen++] = SLIP_ESC;
        txbuf[txlen++] = SLIP_ESC_END;
    } else if (c == SLIP_ESC) {
        txbuf[txlen++] = SLIP_ESC;
        txbuf[txlen++] = SLIP_ESC_ESC;
    } else
        txbuf[txlen++] = c;
}

static void encode(const IP_DGRAM *dg)
{
    const uint8 *p;
    int16 i;
    txlen = txpos = 0;
    txbuf[txlen++] = SLIP_END;           /* ends any line noise before the datagram */
    for (i = 0; i < 20; i++)
        put(dg->hdr[i]);
    for (p = dg->options, i = 0; i < dg->opt_length; i++)
        put(p[i]);
    for (p = dg->pkt_data, i = 0; i < dg->pkt_length; i++)
        put(p[i]);
    txbuf[txlen++] = SLIP_END;
}

static void send_dgrams(PORT *port)
{
    if (port != &my_port || !my_port.active)
        return;
    for (;;) {
        while (txpos < txlen) {          /* the datagram being sent */
            if (!tx_ready())
                return;                  /* the send buffer is full: continue next time */
            tx_byte(txbuf[txpos++]);
        }
        if (!my_port.send)
            return;
        {
            IP_DGRAM *dg = my_port.send;
            my_port.send = dg->next;
            if (stx->check_dgram_ttl(dg) != E_NORMAL)
                continue;                /* expired: STinG has discarded it */
            if (20 + dg->opt_length + dg->pkt_length > MAXPKT) {
                stx->IP_discard(dg, 1);
                my_port.stat_dropped++;
                continue;
            }
            encode(dg);
            my_port.stat_sd_data += 20 + dg->opt_length + dg->pkt_length;
            stx->IP_discard(dg, 1);
        }
    }
}

/* ---------- control ---------- */

static void drop_all(IP_DGRAM **q)
{
    while (*q) {
        IP_DGRAM *next = (*q)->next;
        stx->IP_discard(*q, 1);
        *q = next;
    }
}

static int16 set_state(PORT *port, int16 state)
{
    if (port != &my_port)
        return 0;
    rxlen = rxesc = rxover = 0;
    txlen = txpos = 0;
    if (!state) {
        drop_all(&my_port.send);
        drop_all(&my_port.receive);
    }
    return 1;
}

static int16 cntrl(PORT *port, uint32 arg, int16 code)
{
    (void)arg;
    (void)code;
    return port == &my_port ? E_FNAVAIL : E_PARAMETER;
}

/* ---------- loading ---------- */

static long sting_cookie(void)
{
    long *p;
    for (p = *(long **)0x5a0L; p && *p; p += 2)
        if (*p == STIK_COOKIE)
            return p[1];
    return 0;
}

static int same(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}

static void quit(const char *s)
{
    say(DRIVER_NAME ": ");
    say(s);
    Pterm(-1);
}

/* the serial port's input and output buffers -> ser_in / ser_out (in supervisor mode, interrupts
   off while the pointers change). A full SLIP datagram at 19200 baud takes ~0.8 s; with 256 bytes
   a few missed STinG polls (an application busy inside STinG's API) already lose bytes. */
static long set_buffers(void)
{
    int16 sr;
    __asm__ volatile ("move.w %%sr,%0\n\tori.w #0x0700,%%sr" : "=d" (sr));
    iorec[0].ibuf = ser_in;
    iorec[0].ibufsiz = sizeof ser_in;
    iorec[0].ibufhd = iorec[0].ibuftl = 0;
    iorec[0].ibuflow = sizeof ser_in / 4;
    iorec[0].ibufhi = sizeof ser_in / 4 * 3;
    iorec[1].ibuf = ser_out;
    iorec[1].ibufsiz = sizeof ser_out;
    iorec[1].ibufhd = iorec[1].ibuftl = 0;
    iorec[1].ibuflow = sizeof ser_out / 4;
    iorec[1].ibufhi = sizeof ser_out / 4 * 3;
    __asm__ volatile ("move.w %0,%%sr" : : "d" (sr));
    return 0;
}

static int baud_code(long baud)          /* Rsconf speed numbers */
{
    static const long rates[] = {19200, 9600, 4800, 3600, 2400, 2000, 1800, 1200,
                                 600, 300, 200, 150, 134, 110, 75, 50};
    int i;
    for (i = 0; i < 16; i++)
        if (rates[i] == baud)
            return i;
    return 0;
}

void slip_main(BASEPAGE *bp)
{
    DRV_LIST *sting;
    PORT *ports;
    DRIVER *drv;
    const char *v;
    long baud = 19200, mtu;
    uint32 ip;

    bp->p_cmdlin[1 + (unsigned char)bp->p_cmdlin[0]] = '\0';
    if (!same(bp->p_cmdlin + 1, "STinG_Load"))
        quit("a STinG module: put it into STinG's folder\r\n");
    sting = (DRV_LIST *)Supexec(sting_cookie);
    if (!sting || !same(sting->magic, STIK_MAGIC))
        quit("STinG not found\r\n");
    tpl = (TPL *)sting->get_dftab("TRANSPORT_TCPIP");
    stx = (STX *)sting->get_dftab("MODULE_LAYER");
    if (!tpl || !stx)
        quit("STinG's tables not found\r\n");

    if ((v = var("SLIP_IP")) != NULL && parse_ip(v, &ip))
        my_port.ip_addr = ip;
    if ((v = var("SLIP_MTU")) != NULL && (mtu = num(v)) >= 68 && mtu <= my_port.max_mtu)
        my_port.mtu = (int16)mtu;
    if ((v = var("SLIP_BAUD")) != NULL)
        baud = num(v);
    Rsconf(baud_code(baud), 0, -1, -1, -1, -1);     /* no handshake */
    iorec = (_IOREC *)Iorec(0);                      /* RS-232: input, then output record */
    Supexec(set_buffers);

    stx->query_chains((void **)&ports, (void **)&drv, NULL);
    while (ports->next)
        ports = ports->next;
    ports->next = &my_port;
    while (drv->next)
        drv = drv->next;
    my_driver.basepage = bp;
    drv->next = &my_driver;

    say(DRIVER_NAME " " VERSION ": " PORT_NAME " ");
    say_ip(my_port.ip_addr);
    say(", MTU ");
    say_num(my_port.mtu);
    say(", ");
    say_num(baud);
    say(" baud");
    say(tpl->on_port(PORT_NAME) ? ", on\r\n" : ", NOT on\r\n");

    Ptermres((long)bp->p_bbase + bp->p_blen - (long)bp, 0);
}
