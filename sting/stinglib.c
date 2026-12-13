/* Small helpers for the kit's STinG programs (no C library): text output, numbers, IP
   addresses, and finding STinG's client API through its 'STiK' cookie. */
#include <osbind.h>
#include "stinglib.h"

TPL *tpl;

void out(const char *s)
{
    Cconws(s);
}

void outnum(long n)
{
    char buf[12];
    int i = 11;
    int neg = n < 0;
    unsigned long u = neg ? -n : n;
    buf[i] = 0;
    do {
        buf[--i] = '0' + u % 10;
        u /= 10;
    } while (u);
    if (neg)
        buf[--i] = '-';
    out(buf + i);
}

void outip(uint32 ip)
{
    outnum(ip >> 24 & 255); out(".");
    outnum(ip >> 16 & 255); out(".");
    outnum(ip >> 8 & 255);  out(".");
    outnum(ip & 255);
}

long parse_num(const char *s)
{
    long n = 0;
    while (*s == ' ')
        s++;
    while (*s >= '0' && *s <= '9')
        n = n * 10 + (*s++ - '0');
    return n;
}

int parse_ip(const char *s, uint32 *ip)
{
    uint32 v = 0;
    int part;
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

/* a DEFAULT.CFG variable, or def when it is not set (STinG returns "0" for missing ones) */
const char *cfg(const char *name, const char *def)
{
    const char *v = tpl->getvstr(name);
    return (v && !(v[0] == '0' && v[1] == 0) && v[0]) ? v : def;
}

static long cookie_value;

static long find_cookie(void)
{
    long *jar = *(long **)0x5a0;
    cookie_value = 0;
    if (jar)
        for (; jar[0]; jar += 2)
            if (jar[0] == STIK_COOKIE) {
                cookie_value = jar[1];
                break;
            }
    return 0;
}

int sting_init(void)
{
    DRV_LIST *drivers;
    int i;
    Supexec(find_cookie);
    drivers = (DRV_LIST *)cookie_value;
    if (!drivers) {
        out("STinG is not loaded (no STiK cookie): STING.PRG must run first.\r\n");
        return 0;
    }
    for (i = 0; i < 10; i++)
        if (drivers->magic[i] != STIK_MAGIC[i]) {
            out("STiK cookie found, but no STinG behind it.\r\n");
            return 0;
        }
    tpl = (TPL *)drivers->get_dftab("TRANSPORT_TCPIP");
    if (!tpl) {
        out("STinG has no TRANSPORT_TCPIP layer.\r\n");
        return 0;
    }
    return 1;
}

void wait_key_or(int seconds)          /* pause so the text can be read (a key ends it) */
{
    long i;
    for (i = 0; i < seconds * 50L; i++) {   /* 50 vertical blanks a second (PAL) */
        if (Cconis())
            break;
        Vsync();
    }
}
