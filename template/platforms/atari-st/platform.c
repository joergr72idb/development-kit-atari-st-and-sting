/* The Atari ST's machine layer: the rp_ calls of retro_platform.h, through the TOS console
 * (BIOS text output with VT52 codes, scrolls by itself) and the BIOS keyboard. Not GEMDOS: its
 * output ends the program at CTRL + C, without a chance to give the joystick vector back. */
#include <stdlib.h>
#include <osbind.h>
#include "retro_platform.h"

static void out(const char *s)
{
    while (*s)
        Bconout(2, *s++);
}

/* The keyboard processor sends a packet whenever a joystick moves; TOS calls the joystick vector
   with a0 = the packet: $FE or $FF, then the state of joystick 0 and of joystick 1 (bits 0-3 up,
   down, left, right, bit 7 fire). Keep joystick 1's: the port meant for a joystick (0 is the mouse). */
volatile unsigned char rp_joy1;
void rp_joy_handler(void);
#define STR2(x) #x
#define STR(x) STR2(x)
#define SYM(name) STR(__USER_LABEL_PREFIX__) #name
__asm__(".text\n"
        "        .globl " SYM(rp_joy_handler) "\n"
        SYM(rp_joy_handler) ":\n"
        "        cmp.b   #0xFE,(%a0)\n"
        "        bcs.s   1f\n"
        "        move.b  2(%a0)," SYM(rp_joy1) "\n"
        "1:      rts\n");
static void (*old_joyvec)(void *);

static void restore(void)
{
    static const char mouse_on[] = { 0x08 };    /* the keyboard processor: mouse as before */

    _KBDVECS *kv = Kbdvbase();

    if (old_joyvec) {
        kv->joyvec = old_joyvec;
        Ikbdws(0, mouse_on);
        old_joyvec = 0;
    }
}

unsigned char rp_init(void)
{
    static const char joy_on[] = { 0x14 };      /* the keyboard processor: report joystick moves */
    _KBDVECS *kv = Kbdvbase();

    old_joyvec = kv->joyvec;
    kv->joyvec = (void (*)(void *))rp_joy_handler;
    Ikbdws(0, joy_on);
    atexit(restore);
    out("\033E\033f\033v");             /* VT52: clear the screen, cursor off, long lines wrap */
    return RP_OK | RP_NO_NETWORK;       /* no network calls in this start; STinG adds them */
}

void rp_exit(void)
{
    /* At its end a TOS program goes back to the desktop, which draws over the screen: wait for a
       key first, so that the last screen stays readable. */
    restore();
    out("\r\n(A KEY ENDS THE PROGRAM)");
    while (Bconstat(2))
        Bconin(2);
    Bconin(2);
}

void rp_clear(void)
{
    out("\033E");
}

void rp_print(const char *s)
{
    for (; *s; ++s) {
        if (*s == '\n')
            out("\r\n");
        else
            Bconout(2, *s);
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

void rp_text(unsigned char row, unsigned char col, const char *s, unsigned char width)
{
    if (row >= RP_ROWS || col >= RP_COLS)
        return;
    if (width > RP_COLS - col)
        width = RP_COLS - col;
    out("\033j\033w\033Y");             /* VT52: keep the cursor, no wrap (so no scroll), go to ... */
    Bconout(2, ' ' + row);
    Bconout(2, ' ' + col);
    for (; width; --width)
        Bconout(2, *s ? *s++ : ' ');
    out("\033v\033k");                  /* wrap again, the cursor back */
}

static long hz200(void)                 /* the system's 200 Hz counter, only for the supervisor */
{
    return *(volatile long *)0x4BA;
}

unsigned int rp_clock(void)
{
    return (unsigned int)Supexec(hz200) >> 2;
}

unsigned char rp_stick(void)
{
    unsigned char j = rp_joy1;

    if (j & 1) return RP_KEY_UP;
    if (j & 2) return RP_KEY_DOWN;
    if (j & 4) return RP_KEY_LEFT;
    if (j & 8) return RP_KEY_RIGHT;
    return 0;
}

unsigned char rp_fire(void)
{
    return (rp_joy1 & 0x80) != 0;
}
