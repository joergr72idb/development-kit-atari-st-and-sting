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

/* colours: the console writes with the pen of ESC b; low resolution has 16 pens, medium 4, high 2 */
static short rez, old_pens[16];         /* rez: 2 = no colours to set or to put back */
static short rez_now;
static const short getrez_planes[3] = { 4, 2, 1 };
static const char pens[2][6] = { { 15, 1, 2, 3, 4, 5 }, { 3, 1, 2, 3, 2, 1 } };

static void set_colours(void)
{
    static const short rgb[6] = { 0x777, 0x733, 0x373, 0x770, 0x377, 0x737 };   /* RP_WHITE ... */
    short i;

    rez = rez_now = Getrez();
    if (rez > 1)
        return;                         /* monochrome: as it is */
    for (i = 0; i < 16; ++i)
        old_pens[i] = Setcolor(i, -1);
    Setcolor(0, 0);
    for (i = rez ? 2 : 5; i >= 0; --i)
        Setcolor(pens[rez][i], rgb[i]);
}

static void old_colours(void)
{
    short i;

    if (rez <= 1)
        for (i = 0; i < 16; ++i)
            Setcolor(i, old_pens[i]);
    rez = 2;
}

/* Own characters go straight into the screen memory: the console can only print the system's font */
static const unsigned char *shapes[128];
static unsigned char pen = 15;

void rp_shape(char code, const unsigned char *bits)
{
    shapes[(unsigned char)code] = bits;
}

/* one cell, 8 pixels wide; bits 0 = blank. The bitplanes' words lie side by side: low resolution
   has 4 (a word is 2 characters wide), medium 2, high 1 with characters of 16 lines */
static void draw_shape(short row, short col, const unsigned char *bits)
{
    short planes = getrez_planes[rez_now], lines = rez_now == 2 ? 16 : 8;
    unsigned char *p = (unsigned char *)Logbase() + (long)row * lines * (rez_now == 2 ? 80 : 160)
                       + (col >> 1) * 2 * planes + (col & 1);
    short y, i;

    for (y = 0; y < lines; ++y) {
        for (i = 0; i < planes; ++i)
            p[i * 2] = bits && pen >> i & 1 ? bits[rez_now == 2 ? y >> 1 : y] : 0;
        p += rez_now == 2 ? 80 : 160;
    }
}

void rp_colour(unsigned char c)
{
    if (rez_now < 2)
        pen = pens[rez_now][c];
    if (rez <= 1) {
        Bconout(2, 27);                 /* VT52: ESC b, then the pen in the low 4 bits */
        Bconout(2, 'b');
        Bconout(2, '0' + pens[rez][c]);
    }
}

/* The system's key click plays on the sound chip's channel A too and would cut into rp_tone:
   off for the program's time (conterm $484, bit 0) */
static unsigned char old_conterm;

static long click_off(void)
{
    old_conterm = *(volatile unsigned char *)0x484;
    *(volatile unsigned char *)0x484 = old_conterm & ~1;
    return 0;
}

static long click_back(void)
{
    *(volatile unsigned char *)0x484 = old_conterm;
    return 0;
}

static void restore(void)
{
    static const char mouse_on[] = { 0x08 };    /* the keyboard processor: mouse as before */

    _KBDVECS *kv = Kbdvbase();

    if (old_joyvec) {
        kv->joyvec = old_joyvec;
        Ikbdws(0, mouse_on);
        old_joyvec = 0;
        rp_tone(0);
        Supexec(click_back);
        old_colours();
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
    Supexec(click_off);
    set_colours();
    rp_colour(RP_WHITE);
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
    const char *t;

    if (row >= RP_ROWS || col >= RP_COLS)
        return;
    if (width > RP_COLS - col)
        width = RP_COLS - col;
    for (t = s; *t == ' '; ++t)
        ;
    if (!*t || shapes[*t & 0x7F]) {     /* only blanks, or own characters */
        for (; width; --width, ++col) {
            draw_shape(row, col, *s ? shapes[*s & 0x7F] : 0);
            if (*s)
                ++s;
        }
        return;
    }
    out("\033j\033w\033Y");             /* VT52: keep the cursor, no wrap (so no scroll), go to ... */
    Bconout(2, ' ' + row);
    Bconout(2, ' ' + col);
    for (; width; --width)
        Bconout(2, *s ? *s++ : ' ');
    out("\033v\033k");                  /* wrap again, the cursor back */
}

static unsigned int period(unsigned char note)  /* an octave up is half of it */
{
    static const unsigned int periods[12] = {   /* C2 to B2 */
        1911, 1804, 1703, 1607, 1517, 1432, 1351, 1276, 1204, 1136, 1073, 1012 };
    unsigned char octave = 0;

    for (note -= RP_TONE_LOW; note >= 12; note -= 12)
        ++octave;
    return periods[note] >> octave;
}

static void sound(short r, short v)
{
    Giaccess(v, r | 0x80);
}

/* the sound chip's channel A */
void rp_tone(unsigned char note)
{
    static unsigned char playing;
    unsigned int p;
    short ports;

    if (note == playing)
        return;
    playing = note;
    ports = Giaccess(0, 7) & 0xC0;      /* the chip's ports also run the disk drives: leave them */
    if (note == RP_NOISE) {
        sound(6, 12);                   /* the noise's pitch */
        sound(7, ports | 0x37);         /* only noise on A */
    } else if (note) {
        p = period(note);
        sound(0, p & 0xFF);
        sound(1, p >> 8);
        sound(7, ports | 0x3E);         /* only the tone on A */
    }
    sound(8, note ? 12 : 0);            /* the volume */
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
