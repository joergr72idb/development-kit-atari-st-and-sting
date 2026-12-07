# Development kit for the Atari ST and STinG

A cross-development kit for the **Atari ST**: write C (and 68000 assembler) on Linux, run it in the
**Hatari** emulator with **EmuTOS**, and copy the same program to a real ST. Built like the other
development kits (Atari XL, C64, CPC, Apple II): one setup script, `make run`, `make shot`.

The goal of the second step is networking with **STinG**, the TCP/IP stack for TOS, over the
ST's serial port - in Hatari first, then on real hardware. See [STinG](#sting) below.

| Part | What | From |
|---|---|---|
| Compiler | GCC 13.5 + binutils 2.42 for `m68k-atari-mintelf`, built from source | [FreeMiNT](https://github.com/freemint) (`gcc-13-mintelf`, `binutils-2_42-mintelf`) |
| C library | mintlib 0.60.1, fdlibm (maths), gemlib 0.44 (GEM/AES/VDI) | Thorsten Otto's [cross-MiNT packages](https://tho-otto.de/crossmint.php) (68000 code, used only on the ST) |
| Small C library | libcmini (master d4f4e0e; optional, much smaller programs) | [freemint/libcmini](https://github.com/freemint/libcmini) |
| Emulator | Hatari (Debian/Ubuntu package) | [hatari.tuxfamily.org](https://hatari.tuxfamily.org/) |
| Operating system | EmuTOS 1.4, 192 KB ROM image (free, GPL) - no Atari TOS ROM needed | [emutos.sourceforge.io](https://emutos.sourceforge.io/) |

Nothing from Atari's ROMs is needed or included. Everything is downloaded or built by the setup script;
`opt/`, `src/` and `build/` are not in git.

## Setup (Linux)

```sh
sudo apt install build-essential git curl bison flex texinfo unzip hatari
tools/setup-linux.sh          # about 30-60 minutes: GCC is built from source
make ver
```

`tools/setup-linux.sh gcc` (or `binutils sysroot libcmini emutos`) rebuilds only that part. Logs are
in `build/logs/`.

## Use

```sh
make                          # samples -> build/*.TOS, copied to stdisk/
make run                      # Hatari in a window, HELLO.TOS starts by itself
make run PRG=-                # just the EmuTOS desktop
make shot                     # no window: screenshot after 8 s -> build/shot.png
make shot PRG=HELLO.TOS SECONDS=12 KEYS='57'   # 57 = space: ends HELLO
make LIBC=cmini               # with libcmini: HELLO.TOS 13 KB instead of 109 KB
```

`stdisk/` is drive **C:** in Hatari (GEMDOS hard disk emulation): put programs and data there.
The emulated machine is a plain 1 MB colour Atari ST in low resolution
(`MACHINE=ste MEMSIZE=4096 make run` for others, `TOS=/path/to/tos.img` for a real TOS image).
Hatari keeps its settings in `build/hatari/home`, never in your own Hatari configuration.

`make shot` keys are single characters or ST scan codes (57 = space, 28 = Return, 1 = Esc),
sent one by one after half of `SECONDS`.

EmuTOS's 192 KB image reports itself as TOS 1.04, like a typical ST.

## Your own program

```sh
opt/cross/bin/m68k-atari-mintelf-gcc -O2 -m68000 -o MYPROG.TOS myprog.c
opt/cross/bin/m68k-atari-mintelf-strip MYPROG.TOS
cp MYPROG.TOS stdisk/ && make run PRG=MYPROG.TOS
```

`.TOS` = text program (console), `.PRG` = GEM program (with the mouse and windows, gemlib: `-lgem`).
On a real ST: copy the file to a floppy, a hard disk or an SD card adapter.

## STinG

Planned: STinG in Hatari over the emulated serial port (RS-232 to a pseudo terminal on the PC), with
SLIP or PPP on the PC side, then the same setup on a real ST. Not done yet - the plan and the open
questions are in [`docs/sting.md`](docs/sting.md).

## Licence

The kit's own files: MIT (see `LICENSE`). The tools it downloads keep their own licences (GCC and
binutils GPL, EmuTOS GPL, mintlib/gemlib/libcmini see their sources).
