// Start of SLIP.STX: STinG starts its modules with Pexec, command line "STinG_Load".
// TOS puts the basepage address at 4(sp); hand it to slip_main (which ends with Ptermres).
    .globl  _start
_start:
    move.l  4(%sp),-(%sp)
    jsr     slip_main
    move.w  #-1,-(%sp)
    move.w  #0x4c,-(%sp)        // Pterm(-1) if slip_main returns
    trap    #1
