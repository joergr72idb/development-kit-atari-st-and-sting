/* The network for core/: the same calls on every machine (FujiNet, M4, Spectranet, STinG).
 *
 * Include this file in a C file of core/ and the Makefiles link the machine's network code; without it
 * the program needs none. The simplest use, a text from a web server:
 *
 *     #include "rp_net.h"
 *     static char answer[400];
 *
 *     if (rp_net_get("192.168.1.20:8000", "/HELLO.TXT", answer, sizeof answer) >= 0)
 *         rp_print(answer);
 *
 * Plain HTTP only (no https). While a call waits, the program waits: at most RP_NET_SECONDS without a
 * byte, but the network itself can take longer to give up a connection. End a sound (rp_tone(0)) first.
 */
#ifndef RP_NET_H
#define RP_NET_H

#define RP_NET_SECONDS     10

/* what the calls return instead of a length */
#define RP_NET_NO_DEVICE   (-1)     /* no FujiNet, M4, Spectranet or STinG found (the Atari
                                       XL cannot tell: RP_NET_NO_ANSWER there) */
#define RP_NET_NO_ANSWER   (-2)     /* no connection, or no (whole) answer */
#define RP_NET_REFUSED     (-3)     /* the web server answered, but not with 200 OK */

/* GET http://host/path: the answer's text, ready for rp_print, with a 0 at the end; cut off at size.
   host is "name" (port 80), "name:port" or "1.2.3.4:port". The path is sent as it is written: on the C64
   and in core/ upper case stays upper case. Returns the length of the text (0 = empty) or an error. */
int rp_net_get(const char *host, const char *path, char *answer, unsigned int size);

/* one TCP connection for your own protocol, bytes as they are */
int rp_net_open(const char *host_port);                 /* 0 or an error */
int rp_net_send(const void *data, unsigned int length); /* 0 or an error */
int rp_net_read(void *data, unsigned int size);         /* what has arrived, 0 = nothing at the moment,
                                                           RP_NET_NO_ANSWER = the other side has closed */
void rp_net_close(void);

/* text in core/ <-> ASCII on the line, in place: only the C64 changes anything (PETSCII) */
void rp_net_to_ascii(char *text);
void rp_net_from_ascii(char *text);

#endif
