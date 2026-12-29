/* The calls of rp_net.h on fujinet-lib's network calls, which every kit has for its machine. RP_NET comes
 * from the Makefiles (rp_net.mk) when a C file in core/ includes rp_net.h; otherwise this file is empty. */
#ifndef RP_NET

typedef char rp_net_is_off;

#else

#include <stdlib.h>
#include <string.h>
#include "retro_platform.h"
#include "rp_net.h"
#include "fujinet-network.h"

static char spec[80];                   /* the open connection, "" = none */
static unsigned char ready;

static unsigned char to_ascii(unsigned char c)
{
#ifdef RP_PETSCII
    if (c >= 0xC1 && c <= 0xDA) return c - 0x80;
    if (c >= 0x41 && c <= 0x5A) return c + 0x20;
#endif
    return c;
}

static unsigned char from_ascii(unsigned char c)
{
#ifdef RP_PETSCII                       /* numbers, not letters: cc65 would translate those */
    if (c >= 0x61 && c <= 0x7A) return c - 0x20;
    if (c >= 0x41 && c <= 0x5A) return c + 0x80;
#endif
    return c;
}

void rp_net_to_ascii(char *text)
{
    for (; *text; ++text)
        *text = to_ascii(*text);
}

void rp_net_from_ascii(char *text)
{
    for (; *text; ++text)
        *text = from_ascii(*text);
}

int rp_net_open(const char *host_port)
{
    if (!ready) {
        if (network_init() != FN_ERR_OK)
            return RP_NET_NO_DEVICE;
        ready = 1;
#ifdef RP_NET_SHUTDOWN                  /* Amiga, Atari ST: gives the network back at the end */
        atexit(network_shutdown);
#endif
    }
    rp_net_close();
    if (strlen(host_port) > sizeof spec - 10)
        return RP_NET_NO_ANSWER;
    strcpy(spec, "N:TCP://");
    strcat(spec, host_port);
    strcat(spec, "/");
    rp_net_to_ascii(spec);
    if (network_open(spec, OPEN_MODE_RW, OPEN_TRANS_NONE) != FN_ERR_OK) {
        rp_net_close();
        return RP_NET_NO_ANSWER;
    }
    return 0;
}

void rp_net_close(void)
{
    if (spec[0])
        network_close(spec);
    spec[0] = 0;
}

int rp_net_send(const void *data, unsigned int length)
{
    if (!spec[0] || network_write(spec, (unsigned char *)data, length) != FN_ERR_OK)
        return RP_NET_NO_ANSWER;
    return 0;
}

int rp_net_read(void *data, unsigned int size)
{
    uint16_t waiting = 0;
    uint8_t connected = 0, err = 0;
    int r;

    if (!spec[0] || network_status(spec, &waiting, &connected, &err) != FN_ERR_OK)
        return RP_NET_NO_ANSWER;
    if (!waiting)
        return connected ? 0 : RP_NET_NO_ANSWER;
    if (waiting > size)
        waiting = size;
    if (waiting > 512)
        waiting = 512;
    r = network_read_nb(spec, (unsigned char *)data, waiting);
    return r < 0 ? RP_NET_NO_ANSWER : r;
}

/* one piece of the request; '|' is the end of a line, as numbers: cc65 translates \r and \n */
static int send_text(const char *s)
{
    static char piece[64];
    unsigned char n;

    while (*s) {
        for (n = 0; *s && n < sizeof piece - 1; ++s)
            if (*s == '|') {
                piece[n++] = 13;
                piece[n++] = 10;
            } else
                piece[n++] = to_ascii(*s);
        if (rp_net_send(piece, n))
            return RP_NET_NO_ANSWER;
    }
    return 0;
}

int rp_net_get(const char *host, const char *path, char *answer, unsigned int size)
{
    static char part[128];              /* the answer as it comes */
    unsigned int len = 0, seen = 0, start;
    unsigned char line_end = 0, i, c, ok = 0;
    int r;

    answer[0] = 0;
    if (strlen(host) > 60)
        return RP_NET_NO_ANSWER;
    strcpy(part, host);
    if (!strchr(host, ':'))
        strcat(part, ":80");
    r = rp_net_open(part);
    if (r)
        return r;
    if (send_text("GET ") || send_text(path) || send_text(" HTTP/1.0|Host: ") || send_text(host)
            || send_text("|User-Agent: retro||")) {
        rp_net_close();
        return RP_NET_NO_ANSWER;
    }
    start = rp_clock();
    while (len < size - 1) {
        r = rp_net_read(part, sizeof part);
        if (r < 0)
            break;                      /* HTTP/1.0: the server closes after the answer */
        if (r == 0) {
            if ((unsigned int)(rp_clock() - start) > RP_NET_SECONDS * RP_HZ) {
                line_end = 0;           /* not the whole answer */
                break;
            }
            continue;
        }
        start = rp_clock();
        for (i = 0; i < (unsigned char)r; ++i) {
            c = part[i];
            if (seen < 10) {            /* "HTTP/1.0 200 OK": the tenth character decides */
                if (++seen == 10)
                    ok = c == '2';
            } else if (line_end < 2) {  /* the header, up to an empty line */
                if (c == 10)
                    ++line_end;
                else if (c != 13)
                    line_end = 0;
            } else if (len < size - 1) {
                if (c == 10)
                    answer[len++] = '\n';
                else if (c >= 32 && c < 127)
                    answer[len++] = from_ascii(c);
            }
        }
    }
    rp_net_close();
    answer[len] = 0;
    if (line_end < 2)
        return RP_NET_NO_ANSWER;
    return ok ? (int)len : RP_NET_REFUSED;
}

#endif
