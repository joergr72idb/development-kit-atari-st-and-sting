/*
 * STNGTEST.TOS - checks STinG's network from the ST:
 *   1. DNS: resolves TEST_NAME           [example.org]
 *   2. TCP: connects to TEST_HOST:TEST_PORT [10.0.2.2:7777] (10.0.2.2 = the PC running the bridge),
 *      sends "HELLO FROM STING", shows what comes back.
 * TEST_* are DEFAULT.CFG variables. The kit's tools/sting_echo.py is a matching server on the PC.
 * This is also the smallest example of a STinG client: see stingapi.h for how to build one.
 */
#include <osbind.h>
#include "stinglib.h"

static void show_error(const char *what, int16 err)
{
    out(what);
    out(": ");
    out(tpl->get_err_text(err));
    out(" (");
    outnum(err);
    out(")\r\n");
}

static void test_dns(void)
{
    const char *name = cfg("TEST_NAME", "example.org");
    uint32 list[4];
    char *real = 0;
    int16 n;
    out("DNS  ");
    out(name);
    out(" ... ");
    n = tpl->resolve(name, &real, list, 4);
    if (n > 0) {
        outip(list[0]);
        out("  OK\r\n");
    } else
        show_error("FAIL", n);
}

static int test_tcp(void)
{
    uint32 host;
    uint16 port = (uint16)parse_num(cfg("TEST_PORT", "7777"));
    static const char hello[] = "HELLO FROM STING\r\n";
    char buf[128];
    int16 h, r, n, got = 0;
    long tries;

    if (!parse_ip(cfg("TEST_HOST", "10.0.2.2"), &host)) {
        out("TEST_HOST is not an address\r\n");
        return 0;
    }
    out("TCP  ");
    outip(host);
    out(":");
    outnum(port);
    out(" ... ");
    h = tpl->TCP_open(host, port, 0, 2000);
    if (h < 0) {
        show_error("open FAIL", h);
        return 0;
    }
    r = tpl->TCP_wait_state(h, TESTABLISH, 10);
    if (r != E_NORMAL) {
        show_error("connect FAIL", r);
        tpl->TCP_close(h, 0, 0);
        return 0;
    }
    out("connected\r\n");
    r = tpl->TCP_send(h, hello, sizeof hello - 1);
    if (r != E_NORMAL) {
        show_error("send FAIL", r);
        tpl->TCP_close(h, 0, 0);
        return 0;
    }
    out("     sent: HELLO FROM STING\r\n     got:  ");
    for (tries = 0; tries < 500; tries++) {        /* up to ~10 s */
        n = tpl->CNbyte_count(h);
        if (n == E_EOF || (n < 0 && n != E_NODATA))
            break;
        if (n > 0) {
            if (n > (int16)sizeof buf - 1)
                n = sizeof buf - 1;
            n = tpl->CNget_block(h, buf, n);
            if (n > 0) {
                buf[n] = 0;
                out(buf);
                got += n;
                if (buf[n - 1] == '\n')
                    break;
            }
        }
        Vsync();
    }
    tpl->TCP_close(h, 2, 0);
    out(got ? "TCP  OK\r\n" : "(nothing)\r\nTCP  FAIL: no reply\r\n");
    return got > 0;
}

static void list_ports(void)           /* every port STinG knows, with its state */
{
    char name[32];
    PNTA p;
    int16 r;
    p.name_len = sizeof name - 1;
    p.port_name = name;
    out("Ports:");
    for (r = tpl->cntrl_port(0, (uint32)&p, CTL_KERN_FIRST_PORT); r == E_NORMAL;
         r = tpl->cntrl_port(0, (uint32)&p, CTL_KERN_NEXT_PORT)) {
        name[sizeof name - 1] = 0;
        out(" ");
        out(name);
        out(tpl->query_port(name) ? " (on)" : " (off)");
    }
    out("\r\n");
}

int main(void)
{
    int ok;
    out("\033v\r\nSTNGTEST: STinG network check\r\n\r\n");   /* ESC v: wrap long lines */
    if (!sting_init()) {
        wait_key_or(10);
        return 1;
    }
    out("STinG ");
    out(tpl->version);
    out("\r\n");
    list_ports();
    test_dns();
    ok = test_tcp();
    out(ok ? "\r\nALL OK\r\n" : "\r\nFAILED\r\n");
    wait_key_or(30);
    return ok ? 0 : 1;
}
