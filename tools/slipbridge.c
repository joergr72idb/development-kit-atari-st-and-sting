/*
 * slipbridge - puts an Atari ST running STinG (SLIP over its RS-232 port) on the network,
 * without root: SLIP on one side, libslirp (QEMU's user-mode network stack) on the other.
 *
 *   slipbridge --pty build/st-serial [options]     Hatari: --rs232-in/--rs232-out build/st-serial
 *   slipbridge --tty /dev/ttyUSB0 [--baud 19200]   a real ST on a USB-serial cable
 *
 * options:
 *   --fwd tcp:HOSTPORT:STPORT   127.0.0.1:HOSTPORT on this PC reaches the ST's STPORT (also udp:)
 *   --ip A.B.C.D                the ST's address (default 10.0.2.15)
 *   --mtu N                     largest packet towards the ST (default 1500)
 *   --restricted                no internet: only this PC (10.0.2.2) and DNS (10.0.2.3)
 *   -v                          one line per packet
 *
 * The ST's network (configure the same in STinG):
 *   ST 10.0.2.15/24, gateway 10.0.2.2 (= this PC; 10.0.2.2 also reaches the PC's 127.0.0.1),
 *   DNS 10.0.2.3. Connections out to the LAN/internet are made by this program (NAT).
 *
 * SLIP (RFC 1055) carries bare IP packets. libslirp wants Ethernet frames, so the bridge adds
 * an Ethernet header on the way in, removes it on the way out, and answers libslirp's ARP
 * questions for the ST.
 */
#define _XOPEN_SOURCE 700
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE      /* macOS: cfmakeraw, inet_aton and the faster baud rates, which _XOPEN_SOURCE hides there */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#include <libslirp.h>        /* pkg-config gives its folder; <slirp/...> is not found with Homebrew */

#define SLIP_END     0xC0
#define SLIP_ESC     0xDB
#define SLIP_ESC_END 0xDC
#define SLIP_ESC_ESC 0xDD
#define MAXPKT       4096
#define MAXFDS       256
#define MAXTIMERS    64

static const uint8_t st_mac[6] = {0x52, 0x54, 0x00, 0x00, 0x00, 0x51};   /* invented, local */
static uint8_t slirp_mac[6] = {0xff, 0xff, 0xff, 0xff, 0xff, 0xff};      /* learnt from slirp */
static struct in_addr st_ip;
static int line_fd = -1;
static int verbose;
static const char *link_path;
static Slirp *slirp;

/* ---------- logging ---------- */

static void logpkt(const char *dir, const uint8_t *ip, int len)
{
    if (!verbose || len < 20)
        return;
    static const char *names[256] = {[1] = "ICMP", [6] = "TCP", [17] = "UDP"};
    const char *p = names[ip[9]] ? names[ip[9]] : "IP";
    int hl = (ip[0] & 15) * 4;
    char s[64] = "", d[64] = "";
    snprintf(s, sizeof s, "%d.%d.%d.%d", ip[12], ip[13], ip[14], ip[15]);
    snprintf(d, sizeof d, "%d.%d.%d.%d", ip[16], ip[17], ip[18], ip[19]);
    if ((ip[9] == 6 || ip[9] == 17) && len >= hl + 4)
        fprintf(stderr, "%s %s %s:%d > %s:%d len %d\n", dir, p, s, ip[hl] << 8 | ip[hl + 1],
                d, ip[hl + 2] << 8 | ip[hl + 3], len);
    else
        fprintf(stderr, "%s %s %s > %s len %d\n", dir, p, s, d, len);
}

/* ---------- serial side: SLIP ---------- */

static void line_write(const uint8_t *buf, size_t n)
{
    while (n > 0) {
        ssize_t w = write(line_fd, buf, n);
        if (w < 0) {
            if (errno == EINTR)
                continue;
            if (errno == EAGAIN) {          /* the ST reads slowly: wait for room */
                struct pollfd p = {line_fd, POLLOUT, 0};
                poll(&p, 1, 1000);
                continue;
            }
            perror("slipbridge: write to the serial line");
            return;
        }
        buf += w;
        n -= (size_t)w;
    }
}

static void slip_send(const uint8_t *pkt, int len)   /* IP packet -> ST */
{
    uint8_t out[2 * MAXPKT + 2];
    int o = 0;
    out[o++] = SLIP_END;                    /* flushes line noise before the packet */
    for (int i = 0; i < len; i++) {
        if (pkt[i] == SLIP_END) {
            out[o++] = SLIP_ESC;
            out[o++] = SLIP_ESC_END;
        } else if (pkt[i] == SLIP_ESC) {
            out[o++] = SLIP_ESC;
            out[o++] = SLIP_ESC_ESC;
        } else
            out[o++] = pkt[i];
    }
    out[o++] = SLIP_END;
    line_write(out, (size_t)o);
}

static void to_slirp(const uint8_t *ip, int len)       /* IP packet from the ST -> libslirp */
{
    uint8_t frame[14 + MAXPKT];
    if (len < 20 || (ip[0] >> 4) != 4)
        return;                             /* only IPv4 */
    memcpy(frame, slirp_mac, 6);
    memcpy(frame + 6, st_mac, 6);
    frame[12] = 0x08;
    frame[13] = 0x00;
    memcpy(frame + 14, ip, (size_t)len);
    logpkt("ST>", ip, len);
    slirp_input(slirp, frame, len + 14);
}

static void slip_receive(const uint8_t *buf, ssize_t n)
{
    static uint8_t pkt[MAXPKT];
    static int len, esc, overflow;
    for (ssize_t i = 0; i < n; i++) {
        uint8_t c = buf[i];
        if (c == SLIP_END) {
            if (len > 0 && !overflow)
                to_slirp(pkt, len);
            len = esc = overflow = 0;
            continue;
        }
        if (c == SLIP_ESC) {
            esc = 1;
            continue;
        }
        if (esc) {
            c = c == SLIP_ESC_END ? SLIP_END : c == SLIP_ESC_ESC ? SLIP_ESC : c;
            esc = 0;
        }
        if (len < MAXPKT)
            pkt[len++] = c;
        else
            overflow = 1;
    }
}

/* ---------- libslirp callbacks ---------- */

static void arp_reply(const uint8_t *req)       /* libslirp asks: who has the ST's address? */
{
    uint8_t f[42];
    memcpy(f, req + 6, 6);                      /* to the asker */
    memcpy(f + 6, st_mac, 6);
    f[12] = 0x08; f[13] = 0x06;                 /* ARP */
    memcpy(f + 14, req + 14, 6);                /* hw type, proto, sizes */
    f[20] = 0; f[21] = 2;                       /* reply */
    memcpy(f + 22, st_mac, 6);
    memcpy(f + 28, req + 38, 4);                /* sender IP = the address asked for */
    memcpy(f + 32, req + 22, 10);               /* target = the asker's MAC + IP */
    slirp_input(slirp, f, sizeof f);
}

static slirp_ssize_t send_packet(const void *buf, size_t len, void *opaque)
{
    const uint8_t *f = buf;
    (void)opaque;
    if (len < 14)
        return (slirp_ssize_t)len;
    memcpy(slirp_mac, f + 6, 6);
    if (f[12] == 0x08 && f[13] == 0x06 && len >= 42 && f[21] == 1) {
        if (memcmp(f + 38, &st_ip, 4) == 0)
            arp_reply(f);
    } else if (f[12] == 0x08 && f[13] == 0x00 && len >= 34) {
        /* short frames carry Ethernet padding (60-byte minimum): send only the IP total length */
        int iplen = f[16] << 8 | f[17];
        if (iplen < 20 || iplen > (int)len - 14)
            return (slirp_ssize_t)len;
        logpkt("ST<", f + 14, iplen);
        slip_send(f + 14, iplen);
    }
    return (slirp_ssize_t)len;
}

static void guest_error(const char *msg, void *opaque)
{
    (void)opaque;
    fprintf(stderr, "slipbridge: libslirp: %s\n", msg);
}

static int64_t clock_get_ns(void *opaque)
{
    struct timespec ts;
    (void)opaque;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

struct timer {
    SlirpTimerCb cb;
    void *cb_opaque;
    int64_t expire_ms;                          /* -1 = not armed */
    int used;
};
static struct timer timers[MAXTIMERS];

static void *timer_new(SlirpTimerCb cb, void *cb_opaque, void *opaque)
{
    (void)opaque;
    for (int i = 0; i < MAXTIMERS; i++)
        if (!timers[i].used) {
            timers[i] = (struct timer){cb, cb_opaque, -1, 1};
            return &timers[i];
        }
    fprintf(stderr, "slipbridge: out of timers\n");
    exit(1);
}

static void timer_free(void *t, void *opaque)
{
    (void)opaque;
    ((struct timer *)t)->used = 0;
}

static void timer_mod(void *t, int64_t expire_ms, void *opaque)
{
    (void)opaque;
    ((struct timer *)t)->expire_ms = expire_ms;
}

static void run_timers(void)
{
    int64_t now = clock_get_ns(NULL) / 1000000;
    for (int i = 0; i < MAXTIMERS; i++)
        if (timers[i].used && timers[i].expire_ms >= 0 && timers[i].expire_ms <= now) {
            timers[i].expire_ms = -1;
            timers[i].cb(timers[i].cb_opaque);
        }
}

/* libslirp 4.9 brought slirp_os_socket and register_poll_socket; 4.8 (Debian 13) has only ints and
   register_poll_fd */
#if !SLIRP_CHECK_VERSION(4, 9, 0)
typedef int slirp_os_socket;
#else
static void no_poll_socket(slirp_os_socket s, void *opaque) { (void)s; (void)opaque; }
#endif
static void no_poll_fd(int fd, void *opaque) { (void)fd; (void)opaque; }
static void notify(void *opaque) { (void)opaque; }

/* ---------- poll glue ---------- */

static struct pollfd pfds[MAXFDS];
static int npfds;

static int add_poll(slirp_os_socket fd, int events, void *opaque)
{
    (void)opaque;
    if (npfds >= MAXFDS)
        return -1;
    short ev = 0;
    if (events & SLIRP_POLL_IN)  ev |= POLLIN;
    if (events & SLIRP_POLL_OUT) ev |= POLLOUT;
    if (events & SLIRP_POLL_PRI) ev |= POLLPRI;
    pfds[npfds] = (struct pollfd){fd, ev, 0};
    return npfds++;
}

static int get_revents(int idx, void *opaque)
{
    (void)opaque;
    if (idx < 0 || idx >= npfds)
        return 0;
    short r = pfds[idx].revents;
    int ev = 0;
    if (r & POLLIN)  ev |= SLIRP_POLL_IN;
    if (r & POLLOUT) ev |= SLIRP_POLL_OUT;
    if (r & POLLPRI) ev |= SLIRP_POLL_PRI;
    if (r & POLLERR) ev |= SLIRP_POLL_ERR;
    if (r & POLLHUP) ev |= SLIRP_POLL_HUP;
    return ev;
}

/* ---------- serial line setup ---------- */

static void make_raw(int fd, speed_t speed)
{
    struct termios t;
    if (tcgetattr(fd, &t) < 0)
        return;
    cfmakeraw(&t);
    t.c_cflag |= CLOCAL | CREAD;
    if (speed) {
        cfsetispeed(&t, speed);
        cfsetospeed(&t, speed);
    }
    tcsetattr(fd, TCSANOW, &t);
}

static speed_t baud(int b)
{
    switch (b) {
    case 9600: return B9600;
    case 19200: return B19200;
    case 38400: return B38400;
    case 57600: return B57600;
    case 115200: return B115200;
    }
    fprintf(stderr, "slipbridge: unsupported baud rate %d\n", b);
    exit(2);
}

static int open_pty(const char *path)
{
    int m = posix_openpt(O_RDWR | O_NOCTTY);
    if (m < 0 || grantpt(m) < 0 || unlockpt(m) < 0) {
        perror("slipbridge: pseudo terminal");
        exit(1);
    }
    const char *name = ptsname(m);
    /* keep the other end open ourselves: otherwise reads fail with EIO while Hatari is not
       running yet, and the line settings would be lost between Hatari's opens */
    int s = open(name, O_RDWR | O_NOCTTY);
    make_raw(s, 0);
    make_raw(m, 0);
    unlink(path);
    if (symlink(name, path) < 0) {
        perror("slipbridge: link");
        exit(1);
    }
    link_path = path;
    fprintf(stderr, "slipbridge: pseudo terminal %s, link %s\n", name, path);
    return m;
}

static void quit(int sig)
{
    (void)sig;
    if (link_path)
        unlink(link_path);
    _exit(0);
}

static void usage(void)
{
    fprintf(stderr,
            "usage: slipbridge (--pty LINK | --tty DEVICE [--baud N]) [--fwd tcp|udp:HOSTPORT:STPORT]...\n"
            "                  [--ip A.B.C.D] [--mtu N] [--restricted] [-v]\n");
    exit(2);
}

int main(int argc, char **argv)
{
    const char *pty = NULL, *tty = NULL;
    const char *fwd[16];
    int nfwd = 0, b = 19200, mtu = 1500, restricted = 0;
    inet_aton("10.0.2.15", &st_ip);

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "-v")) verbose = 1;
        else if (!strcmp(a, "--restricted")) restricted = 1;
        else if (!v) usage();
        else if (!strcmp(a, "--pty")) pty = v, i++;
        else if (!strcmp(a, "--tty")) tty = v, i++;
        else if (!strcmp(a, "--baud")) b = atoi(v), i++;
        else if (!strcmp(a, "--mtu")) mtu = atoi(v), i++;
        else if (!strcmp(a, "--ip")) { if (!inet_aton(v, &st_ip)) usage(); i++; }
        else if (!strcmp(a, "--fwd") && nfwd < 16) fwd[nfwd++] = v, i++;
        else usage();
    }
    if (!pty == !tty)
        usage();

    if (pty)
        line_fd = open_pty(pty);
    else {
        line_fd = open(tty, O_RDWR | O_NOCTTY);
        if (line_fd < 0) {
            perror(tty);
            return 1;
        }
        make_raw(line_fd, baud(b));
        fprintf(stderr, "slipbridge: %s at %d baud\n", tty, b);
    }
    fcntl(line_fd, F_SETFL, fcntl(line_fd, F_GETFL) | O_NONBLOCK);
    signal(SIGINT, quit);
    signal(SIGTERM, quit);
    signal(SIGPIPE, SIG_IGN);

    SlirpConfig cfg = {0};
    cfg.version = 4;
    cfg.restricted = restricted;
    cfg.in_enabled = true;
    inet_aton("10.0.2.0", &cfg.vnetwork);
    inet_aton("255.255.255.0", &cfg.vnetmask);
    inet_aton("10.0.2.2", &cfg.vhost);
    inet_aton("10.0.2.15", &cfg.vdhcp_start);
    inet_aton("10.0.2.3", &cfg.vnameserver);
    cfg.if_mtu = (size_t)mtu;
    cfg.if_mru = MAXPKT;
    cfg.disable_dhcp = true;                    /* SLIP has no DHCP: the ST's address is fixed */

    /* libslirp uses register_poll_fd with config versions below 6 (and in versions before 4.9),
       register_poll_socket otherwise: give both (an empty one crashes slirp_add_hostfwd) */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
    static const SlirpCb cb = {
        .send_packet = send_packet,
        .guest_error = guest_error,
        .clock_get_ns = clock_get_ns,
        .timer_new = timer_new,
        .timer_free = timer_free,
        .timer_mod = timer_mod,
        .notify = notify,
#if SLIRP_CHECK_VERSION(4, 9, 0)
        .register_poll_socket = no_poll_socket,
        .unregister_poll_socket = no_poll_socket,
#endif
        .register_poll_fd = no_poll_fd,
        .unregister_poll_fd = no_poll_fd,
    };
#pragma GCC diagnostic pop
    slirp = slirp_new(&cfg, &cb, NULL);
    if (!slirp) {
        fprintf(stderr, "slipbridge: libslirp did not start\n");
        return 1;
    }

    for (int i = 0; i < nfwd; i++) {
        char proto[4];
        int hp, gp;
        struct in_addr lo;
        inet_aton("127.0.0.1", &lo);
        if (sscanf(fwd[i], "%3[a-z]:%d:%d", proto, &hp, &gp) != 3 ||
            (strcmp(proto, "tcp") && strcmp(proto, "udp")))
            usage();
        if (slirp_add_hostfwd(slirp, !strcmp(proto, "udp"), lo, hp, st_ip, gp) < 0) {
            fprintf(stderr, "slipbridge: cannot forward %s (port in use?)\n", fwd[i]);
            return 1;
        }
        fprintf(stderr, "slipbridge: 127.0.0.1:%d -> ST %s:%d (%s)\n", hp, inet_ntoa(st_ip), gp, proto);
    }
    fprintf(stderr, "slipbridge: ST %s, gateway 10.0.2.2, DNS 10.0.2.3%s\n", inet_ntoa(st_ip),
            restricted ? ", no internet" : "");

    for (;;) {
        uint32_t timeout = 1000;
        npfds = 0;
        pfds[npfds++] = (struct pollfd){line_fd, POLLIN, 0};
#if SLIRP_CHECK_VERSION(4, 9, 0)
        slirp_pollfds_fill_socket(slirp, &timeout, add_poll, NULL);
#else
        slirp_pollfds_fill(slirp, &timeout, add_poll, NULL);
#endif
        int64_t now = clock_get_ns(NULL) / 1000000;
        for (int i = 0; i < MAXTIMERS; i++)
            if (timers[i].used && timers[i].expire_ms >= 0) {
                int64_t wait = timers[i].expire_ms - now;
                if (wait < 0) wait = 0;
                if (wait < timeout) timeout = (uint32_t)wait;
            }
        int r = poll(pfds, (nfds_t)npfds, (int)timeout);
        if (r > 0 && (pfds[0].revents & POLLIN)) {
            uint8_t buf[4096];
            ssize_t n = read(line_fd, buf, sizeof buf);
            if (n > 0)
                slip_receive(buf, n);
            else if (n == 0 && tty) {
                fprintf(stderr, "slipbridge: %s closed\n", tty);
                return 1;
            }
        }
        slirp_pollfds_poll(slirp, r < 0, get_revents, NULL);
        run_timers();
    }
}
