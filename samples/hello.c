/* HELLO.TOS - the kit's first sample: text through the C library, then straight through the
 * operating system (GEMDOS Cconws, XBIOS Getrez, BIOS Bconin), as a TOS program in the text
 * screen. Waits for a key, so make shot can see the result.
 */
#include <stdio.h>
#include <osbind.h>

static unsigned short tos_version;

/* _sysbase (0x4F2) points to the OS header; the version word is at offset 2. Low memory is
   protected: read it in supervisor mode, through XBIOS Supexec. */
static long read_tos_version(void)
{
    const unsigned char *os = *(const unsigned char * const *)0x4F2;

    tos_version = *(const unsigned short *)(os + 2);
    return 0;
}

int main(void)
{
    static const char *res[] = { "low (320x200, 16 colours)", "medium (640x200, 4 colours)",
                                 "high (640x400, mono)" };
    int r = Getrez();

    printf("Hello from the Atari ST!\r\n\r\n");
    printf("Built with m68k-atari-mintelf-gcc.\r\n");
    printf("Resolution: %s\r\n", r >= 0 && r <= 2 ? res[r] : "other");
    Supexec(read_tos_version);
    printf("TOS version: %x.%02x\r\n\r\n", tos_version >> 8, tos_version & 0xFF);
    fflush(stdout);                     /* printf buffers; Cconws goes straight to the screen */
    (void)Cconws("Press a key.\r\n");
    Bconin(2);                          /* BIOS: wait for a key on the console */
    return 0;
}
