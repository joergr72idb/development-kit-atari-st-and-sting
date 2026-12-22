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
 *   RP_COLS         text columns (32 ZX Spectrum, 40 most, 80 PC)
 *   RP_ROWS         text rows (24 or 25)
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

/* ---- keyboard ---------------------------------------------------------------------------------- */

#define RP_KEY_NONE    0
#define RP_KEY_UP      1            /* the cursor keys */
#define RP_KEY_DOWN    2
#define RP_KEY_LEFT    3
#define RP_KEY_RIGHT   4
#define RP_KEY_DEL     8
#define RP_KEY_ENTER   13
#define RP_KEY_ESC     27           /* or the machine's nearest key (C64: RUN/STOP) */
/* everything else: the character, letters in upper case (ASCII) */

unsigned char rp_key(void);         /* the next key typed, or RP_KEY_NONE: no waiting */
unsigned char rp_wait_key(void);    /* waits for a key; never a joystick move */

#endif
