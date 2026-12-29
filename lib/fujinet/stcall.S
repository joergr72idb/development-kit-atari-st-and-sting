// SPDX-License-Identifier: GPL-3.0-only, from Quest of the Four (clients/atarist/stcall.S)
// long st_call(void *fn, const unsigned short *words, long nwords)
// Calls a STinG API function (Pure C, cdecl) from this client, which is built with 32-bit int:
// STinG wants its arguments as 16-bit words on the stack (a 32-bit value = two words, high
// word first), returns int16 or a pointer in d0, and may change d2/a2 - all saved here.
    .globl  st_call
st_call:
    movem.l %d2-%d7/%a2-%a6,-(%sp)  // 11 registers = 44 bytes
    move.l  48(%sp),%a0             // fn
    move.l  52(%sp),%a1             // words
    move.l  56(%sp),%d1             // nwords
    move.l  %sp,%a6                 // a6: kept by Pure C functions
    add.l   %d1,%a1
    add.l   %d1,%a1                 // a1 = end of the words
    bra.s   2f
1:  move.w  -(%a1),-(%sp)           // last word first: words[0] ends up on top
2:  dbra    %d1,1b
    jsr     (%a0)
    move.l  %a6,%sp
    movem.l (%sp)+,%d2-%d7/%a2-%a6
    rts
