/* The Atari ST's machine layer: the rp_ calls of retro_platform.h, through the TOS console
 * (GEMDOS text output with VT52 codes, scrolls by itself) and the BIOS keyboard. */
#include <osbind.h>
#include "retro_platform.h"

unsigned char rp_init(void)
{
    Cconws("\033E\033f");               /* VT52: clear the screen, cursor off */
    return RP_OK | RP_NO_NETWORK;       /* no network calls in this start; STinG adds them */
}

void rp_exit(void)
{
    /* At its end a TOS program goes back to the desktop, which draws over the screen: wait for a
       key first, so that the last screen stays readable. */
    Cconws("\r\n(A KEY ENDS THE PROGRAM)");
    while (Bconstat(2))
        Bconin(2);
    Bconin(2);
}

void rp_clear(void)
{
    Cconws("\033E");
}

void rp_print(const char *s)
{
    for (; *s; ++s) {
        if (*s == '\n')
            Cconws("\r\n");
        else
            Cconout(*s);
    }
}

/* the BIOS's key (scan code in bits 16-23, character in bits 0-7) -> the codes of
   retro_platform.h */
static unsigned char key_code(long k)
{
    unsigned char c = k & 0xFF, scan = (k >> 16) & 0xFF;

    switch (scan) {
    case 0x48: return RP_KEY_UP;
    case 0x50: return RP_KEY_DOWN;
    case 0x4B: return RP_KEY_LEFT;
    case 0x4D: return RP_KEY_RIGHT;
    }
    if (c == 127)                       /* Delete; Backspace is 8 already */
        return RP_KEY_DEL;
    if (c >= 'a' && c <= 'z')
        return c - 'a' + 'A';
    return c;                           /* Return and Enter 13, Esc 27; 0 for keys like F1 */
}

unsigned char rp_key(void)
{
    unsigned char k;

    while (Bconstat(2)) {
        k = key_code(Bconin(2));
        if (k != RP_KEY_NONE)
            return k;
    }
    return RP_KEY_NONE;
}

unsigned char rp_wait_key(void)
{
    unsigned char k;

    do
        k = key_code(Bconin(2));
    while (k == RP_KEY_NONE);
    return k;
}
