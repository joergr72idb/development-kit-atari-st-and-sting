// Start of the kit's small STinG programs (no C library): TOS starts at the first byte of TEXT.
// The stack TOS gives a program is fine for these; main's return value ends the program (Pterm).
    .globl  _start
_start:
    jsr     main
    move.w  %d0,-(%sp)
    move.w  #0x4c,-(%sp)        // Pterm
    trap    #1
