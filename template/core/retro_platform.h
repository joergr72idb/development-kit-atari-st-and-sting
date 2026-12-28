/* The machine layer: what each machine's platform.c gives the shared core (the C files in core/).
 *
 * This is the part a new project starts with: the calls of the Retro Workbench's machine layer
 * draft 1 (rp_ names) that a first program needs. The same file is in every development kit's
 * template/core/, so the projects of all kits fit together; more calls come when the draft is
 * agreed.
 *
 * A project made with the kits' `make new` has
 *     core/                    the program: portable C, only the calls below
 *     platforms/<machine>/     platform.c (these calls), platform.h (the defines), Makefile
 * Each machine's Makefile builds the C files in core/ together with its platform.c, with that
 * machine's kit.
 *
 * ---- Rules for core/ (every compiler of the kits: cc65, SDCC, z88dk, Open Watcom, GCC, vbcc, C68)
 *   - C89: declare variables at the start of a block, no // comments.
 *   - unsigned char (0-255) and unsigned int (0-65535) for values; int is 16 bits on the 8-bit
 *     machines and the PC, 32 on the 68000 ones. No float, no recursion, no malloc.
 *   - No stdio (printf costs kilobytes on 8 bits): text goes through rp_print.
 *   - Text in core/ is UPPER CASE literals, at most 31 characters a line (the ZX Spectrum has 32
 *     columns). On the C64 the compiler stores literals in PETSCII; rp_print shows them right.
 *   - Small: the smallest machines leave about 20-30 KB for program and data.
 *
 * ---- platform.h defines
 *   RP_MACHINE      the machine's name as the kits use it: "c64", "cpc", "atari-xl", ...
 *   RP_TITLE        the machine for people, at most 15 characters: "COMMODORE 64"
 *   RP_COLS         text columns (32 ZX Spectrum, 40 most, 60 QL, 80 PC and Amiga)
 *   RP_ROWS         text rows (24 or 25)
 *   RP_HZ           how often rp_clock() counts in a second (18 PC, 50 or 60 the others)
 *   RP_KEY_NAME     what the key that gives RP_KEY_ENTER is called: "RETURN", "ENTER"
 *   RP_PETSCII      (C64 only) literals are PETSCII
 */
#ifndef RETRO_PLATFORM_H
#define RETRO_PLATFORM_H

#include "platform.h"

/* ---- start and end ---------------------------------------------------------------------------- */

#define RP_OK          1
#define RP_NO_NETWORK  2
unsigned char rp_init(void);        /* screen and keyboard set up; RP_OK (| RP_NO_NETWORK) */
void rp_exit(void);                 /* back to the machine's own state before the program ends */

/* ---- text: a scrolling screen of RP_COLS x RP_ROWS --------------------------------------------- */

void rp_clear(void);                /* clear the screen, cursor top left */
void rp_print(const char *s);       /* at the cursor; '\n' starts a new line, scrolls at the bottom */

/* ---- text at a fixed place: status lines, menus, simple games ------------------------------------ */

void rp_text(unsigned char row, unsigned char col, const char *s, unsigned char width);
                                    /* s at row, col (0, 0 = top left), then blanks up to width
                                       characters; no '\n' in s. What does not fit is cut off, nothing
                                       scrolls, and rp_print goes on where it was. */

/* ---- colour -------------------------------------------------------------------------------------- */

#define RP_WHITE    0
#define RP_RED      1
#define RP_GREEN    2
#define RP_YELLOW   3
#define RP_CYAN     4
#define RP_MAGENTA  5
void rp_colour(unsigned char c);    /* the colour of rp_text from now on, on black. Each machine shows the
                                       nearest it has, so never let a colour alone carry a meaning:
                                       CPC: red, yellow, magenta are orange, green and cyan are green;
                                       QL: red and magenta are red, green and cyan green, yellow white;
                                       Apple II: red and magenta are inverse, the others normal;
                                       Atari XL: own characters only (rp_shape), other text white;
                                       Atari ST on a monochrome monitor: no colours */

/* ---- own characters ------------------------------------------------------------------------------ */

void rp_shape(char code, const unsigned char *bits);
                                    /* rp_text shows the character code as this picture from now on: 8 bytes,
                                       top row first, bit 7 = left; bits must stay valid. After rp_init;
                                       rp_exit brings the old characters back.
                                         - A text has either own characters (and blanks) or ordinary
                                           ones, not both.
                                         - Atari XL: 4 pixels of double width and 4 colours, the one of
                                           rp_colour at the time of rp_shape. Draw in double pixels.
                                         - Apple II, PC with CGA: no pictures. Take characters that
                                           look a little like them. */

/* ---- sound --------------------------------------------------------------------------------------- */

#define RP_TONE_LOW   36            /* C2, 65 Hz; one more is a semitone higher (MIDI's numbers) */
#define RP_TONE_HIGH  95            /* B6, 1976 Hz */
#define RP_NOISE      1
void rp_tone(unsigned char note);   /* sounds until the next rp_tone; 0 = silence. Call it again with the
                                       same note whenever rp_clock has changed: on the ZX Spectrum and
                                       the Apple II the program itself has to move the loudspeaker, there
                                       a call sounds for most of a frame (15 and 12 ms) and only then
                                       comes back. QL: nothing above C6, 1.4 s at most without a new note. */

/* ---- time --------------------------------------------------------------------------------------- */

unsigned int rp_clock(void);        /* counts up RP_HZ times a second and starts again at 0 after its
                                       highest value. Only differences mean something:
                                           start = rp_clock();
                                           while ((unsigned int)(rp_clock() - start) < 2 * RP_HZ) ...
                                       Up to 18 minutes are safe everywhere. Apple II: no timer, it
                                       counts while the program keeps asking (else it runs slow). */

/* ---- keyboard ---------------------------------------------------------------------------------- */

#define RP_KEY_NONE    0
#define RP_KEY_UP      1            /* the cursor keys */
#define RP_KEY_DOWN    2
#define RP_KEY_LEFT    3
#define RP_KEY_RIGHT   4
#define RP_KEY_DEL     8
#define RP_KEY_ENTER   13
#define RP_KEY_ESC     27           /* or the machine's nearest key (C64: RUN/STOP) */
/* everything else: the character as C writes it, letters in upper case: k == 'A'. That is ASCII, on the
   C64 PETSCII (RP_PETSCII): convert before you send it anywhere */

unsigned char rp_key(void);         /* the next key typed, or RP_KEY_NONE: no waiting */
unsigned char rp_wait_key(void);    /* waits for a key; never a joystick move */

/* ---- joystick: what is held right now ------------------------------------------------------------ */

/* The machine's usual joystick port. Where the cursor keys and SPACE are the joystick (QL) or stand
   in for it (PC, ZX Spectrum: 5 6 7 8 and 0), they are also typed: move with rp_stick or with the
   keys of rp_key, not with both. The CPC's fire buttons type X and Z. */
unsigned char rp_stick(void);       /* 0 = centre, or RP_KEY_UP, _DOWN, _LEFT, _RIGHT; a diagonal
                                       counts as up or down */
unsigned char rp_fire(void);        /* 1 while fire is held */

#endif
