/* The program: the same C on every machine of this project. Each machine's
 * platforms/<machine>/platform.c gives it the rp_ calls of retro_platform.h (the rules for the
 * C in this folder are there too); its Makefile builds this folder together with it.
 *
 * Made by a development kit's `make new` as a start: it says hello and counts keys until the
 * machine's RETURN or ENTER key.
 */
#include "retro_platform.h"

int main(void)
{
    unsigned char k;

    rp_init();
    rp_clear();
    rp_print("HELLO FROM THE " RP_TITLE "!\n\n");
    rp_print("CORE/MAIN.C RUNS THE SAME\n");
    rp_print("ON EVERY MACHINE.\n\n");
    rp_print("PRESS KEYS, " RP_KEY_NAME " ENDS.\n");
    for (;;) {
        k = rp_wait_key();
        if (k == RP_KEY_ENTER)
            break;
        rp_print("*");
    }
    rp_print("\nBYE.\n");
    rp_exit();
    return 0;
}
