# Development kit for the Atari ST and STinG

> **Made with AI:** most of this project was built together with Claude, Anthropic's AI assistant:
> much of the code, the documentation and the texts. The idea, the testing and the decisions about
> what goes in are mine. If you'd rather not spend your time on AI-assisted work, that's completely
> fine - thanks for stopping by!

A cross-development kit for the **Atari ST**: write C (and 68000 assembler) on Linux or macOS, run it in the
**Hatari** emulator with **EmuTOS**, and copy the same program to a real ST. Built like the other
development kits (Atari XL, C64, CPC, Apple II): one setup script, `make run`, `make shot`.

The goal of the second step is networking with **STinG**, the TCP/IP stack for TOS, over the
ST's serial port - in Hatari first, then on real hardware. See [STinG](#sting) below.

| Part | What | From |
|---|---|---|
| Compiler | GCC 13.5 + binutils 2.42 for `m68k-atari-mintelf`, built from source | [FreeMiNT](https://github.com/freemint) (`gcc-13-mintelf` at `5e5494e8f`, `binutils-2_42-mintelf` at `d60f9176`) |
| C library | mintlib 0.60.1, fdlibm (maths), gemlib 0.44 (GEM/AES/VDI) | Thorsten Otto's [cross-MiNT packages](https://tho-otto.de/crossmint.php) (68000 code, used only on the ST) |
| Small C library | libcmini (master d4f4e0e; optional, much smaller programs) | [freemint/libcmini](https://github.com/freemint/libcmini) |
| Emulator | Hatari (Debian/Ubuntu package) | [hatari.tuxfamily.org](https://hatari.tuxfamily.org/) |
| Operating system | EmuTOS 1.4, 192 KB ROM image (free, GPL) - no Atari TOS ROM needed | [emutos.sourceforge.io](https://emutos.sourceforge.io/) |

Nothing from Atari's ROMs is needed or included. Everything is downloaded or built by the setup script;
`opt/`, `src/` and `build/` are not in git.

## Setup (Linux)

```sh
sudo apt install build-essential git curl bison flex texinfo unzip hatari libslirp-dev pkg-config
tools/setup-linux.sh          # about 30-60 minutes: GCC is built from source
make ver
```

`tools/setup-linux.sh gcc` (or `binutils sysroot libcmini emutos`) rebuilds only that part. If SourceForge does
not answer, the setup builds EmuTOS 1.4 from its [source on GitHub](https://github.com/emutos/emutos) instead. Logs are
in `build/logs/`.

## Setup (macOS)

```sh
tools/setup-macos.sh          # Homebrew packages (hatari, bison, gmp, mpfr, libmpc, ...), then the same builds
make ver
```

Apple Silicon, macOS 27, tested 2026-12-26 (Hatari 2.6.1 from Homebrew). Differences: GCC uses
Homebrew's gmp/mpfr/mpc instead of the in-tree copies, binutils and GCC link the system zlib (their
bundled zlib no longer compiles against the macOS SDK), and headless Hatari runs set
`SDL_VIDEO_EXTERNAL_CONTEXT=1` (SDL3 would give the offscreen window OpenGL). Tested: `make`,
`make shot` (HELLO.TOS).

## Use

```sh
make                          # samples -> build/*.TOS, copied to stdisk/
make run                      # Hatari in a window, HELLO.TOS starts by itself
make run PRG=-                # just the EmuTOS desktop
make shot                     # no window: after 8 s build/shot.png + build/shot.txt
make shot PRG=HELLO.TOS SECONDS=12 KEYS='57'   # 57 = space: ends HELLO
make LIBC=cmini               # with libcmini: HELLO.TOS 13 KB instead of 109 KB
make mcp                      # Hatari for an AI agent (see "Debugging with an AI agent")
make shot PROGRAM=/path/to/game.tos   # your own program: copied onto drive C, started as PRG
```

`PROGRAM=file` names the program for `run`, `shot` and `mcp` the same way in every kit, for scripts
and tools that drive several kits; here a `.TOS` or `.PRG` file (8.3 name) is copied into `stdisk/` with its name in capitals and
started as `PRG` (if `PRG=` is given too, it wins). Use an absolute path when the program is not in the kit folder (`make -C` changes into the kit first).

`make check` tells whether the kit is ready: every tool, ROM and system program the targets need,
as `ok`, `MISSING` (with the command that fixes it) or `optional`. It fails (make exits non-zero) when
something required is missing, so scripts and tools can test a kit before they use it.

`make versions` lists what the kit has really built on this computer, one `name: version` line
per part: the kit's own commit, every source checkout in `src/` with its tag or commit
(`(patched)` where the kit applies a patch), versions in download names, tools from the system's
packages. The setup builds pinned versions only; paste this list into a bug report.

Tags (`v1.0`, `v1.1`, ...) mark tested sets: the kit with exactly the tool versions its setup
pins, checked with `make check` and a shot. `git checkout v1.0` gives the kit as it was tested;
the tag's message lists the versions (`git show v1.0`). `main` may be newer and not tested yet.

`SHOT_MS=ms` sets how long `make shot` runs, in milliseconds, the same way in every kit (for scripts
and tools that drive several kits). Here it becomes whole `SECONDS` of wall clock (rounded up). Each kit keeps its own
starting point, and `KEYS` keep their own syntax and units.

`stdisk/` is drive **C:** in Hatari (GEMDOS hard disk emulation): put programs and data there.
The emulated machine is a plain 1 MB colour Atari ST in low resolution
(`MACHINE=ste MEMSIZE=4096 make run` for others, `TOS=/path/to/tos.img` for a real TOS image).
Hatari keeps its settings in `build/hatari/home`, never in your own Hatari configuration.

`make shot` keys are a key script, played from Hatari's start (`tools/stkeys.py`): commands
separated by `;` - `wait Nms` (milliseconds; `wait N` too: the ST counts in ms; EmuTOS needs about
5 s to boot), `type TEXT` (UK keyboard, `\n` = Return), `key NAME` (RETURN ENTER SPACE ESC TAB
BACKSPACE UP DOWN LEFT RIGHT F1-F10 HELP UNDO DELETE INSERT HOME, a character, a scan code, or
`ctrl+c`, `shift+f1` ...), `joy DIR` (Hatari's FIFO has no joystick events: up, down, left, right
tap the cursor keys, fire is Space). These four are the key script core: they mean the same in
every kit (`wait 500ms` is half a second everywhere). E.g.
`make shot SECONDS=14 KEYS='wait 7000ms; type hello\n; key ESC'`.
The older form still works: single characters or ST scan codes (57 = space, 28 = Return, 1 = Esc),
sent one by one after half of `SECONDS`.

`build/shot.txt` is the text screen as plain text. The ST keeps no text in memory, so
`tools/sttext.py` reads it from the screenshot: each character cell is compared with the system font
of the TOS image (8x8 in low and medium resolution, 8x16 in high), also inverse text. It reads the
text console's character grid - what TOS programs write; GEM text at other positions (menus,
dialogs, icon labels) and graphics come out as `#`. Plain ASCII as in the other kits.

EmuTOS's 192 KB image reports itself as TOS 1.04, like a typical ST.

## Your own program

```sh
opt/cross/bin/m68k-atari-mintelf-gcc -O2 -m68000 -o MYPROG.TOS myprog.c
gst2ascii MYPROG.TOS > MYPROG.sym        # optional: the names for the debugger (make mcp)
opt/cross/bin/m68k-atari-mintelf-strip MYPROG.TOS
cp MYPROG.TOS stdisk/ && make run PRG=MYPROG.TOS
```

`.TOS` = text program (console), `.PRG` = GEM program (with the mouse and windows, gemlib: `-lgem`).
On a real ST: copy the file to a floppy, a hard disk or an SD card adapter.

## Debugging with an AI agent (MCP)

`tools/st_mcp.py` is an [MCP](https://modelcontextprotocol.io) server (stdio, Python standard
library only) that lets an AI agent such as Claude Code drive the emulated ST and debug a program
in it. `make mcp` starts Hatari through `tools/st_ctl.py`, which holds Hatari's debugger and
command FIFO and offers them on a control socket (`build/hatari/mcp/ctl.sock`, owner-only). Hatari
itself is not patched: its debugger, breakpoints and symbol loading are its own.

```sh
make mcp                          # Hatari in a window, HELLO.TOS starts after each reset
make mcp PRG=MYPROG.TOS           # another program on drive C; PRG=- = the desktop
make mcp MCP_HIDDEN=1             # no window
```

The kit's `.mcp.json` registers the server as `atari-st` for Claude Code started in this folder
(it asks once whether to use it). Hatari has to be running (`make mcp`) before the agent uses the
tools.

| Tools | |
|---|---|
| `screen_text`, `console_log`, `screenshot`, `type_text`, `press_key`, `wait`, `reset`, `quit` | the ST as a user sees it. Text: what TOS programs write to the console (Hatari's `--conout 2`), rebuilt as a screen; GEM and graphics: `screenshot` |
| `registers`, `read_memory`, `write_memory`, `disassemble` | addresses as `$FC0000`, `0xFC0000`, a symbol (`main`) or an expression (`(a7+4)`, `TEXT+$110`) |
| `chips`, `set_register` | what is in the video registers and the palette, the YM2149 and the MFP, with its meaning, also the timers' start values, which an ST does not give back; another value in a register, a flag or the program counter, while stopped |
| `freeze`, `restore` | the whole ST in a file (Hatari's own memory state, with a checksum) and back, running or stopped, also in a Hatari started later; breakpoints stay. Not in it: the files on drive C. A file that is damaged is refused |
| `breakpoint`, `wait_for_stop`, `continue`, `pause`, `step` | (a stop at a watch says which instruction it was) Hatari's conditional breakpoints (`d0 = 1`, `(a0).w = $4e75`); `watch`: `write:ADDR` stops after the value there has changed (4 bytes, or `size` 1, 2), `write:R7` or `write:R0-R1` at a register of the sound chip; `step` over=true steps over `bsr`/`jsr` |
| `start_program`, `load_symbols` | restart the program (warm reset), stop at its first instruction, load its names, run to `main` |
| `debug` | any command of Hatari's debugger (`info gemdos`, `info basepage`, `symbols name ...`, `e ...`) |

`make` writes `build/HELLO.sym` (Hatari's `gst2ascii`, before the program is stripped; the
program stays the same). Hatari places the names itself, from the program's TEXT address.

A session with HELLO.TOS (tested 2026-12-09 on Debian 13 with Hatari 2.5.0, with and without a
window):

| Tool call | Answer |
|---|---|
| `start_program` symbols=`build/HELLO.sym` | stopped at the first instruction ($E81C = TEXT), 580 symbols, then at `main` ($E92C) |
| `disassemble` addr=`main` | `trap #$0E` (Getrez), `jsr (a3)` with `lea puts,a3` |
| `breakpoint` add `puts`, `continue` | stopped at `puts` ($1110E) |
| `read_memory` addr=`(a7+4)` | its argument: `Hello from the Atari ST!` |
| `step` over=true, `breakpoint` clear, `continue`, `screen_text` | HELLO's text and `Press a key.` |
| `type_text` `Hi! a@b.c (x+y)=1; "ok"?` + Return (to a key test program) | exactly these characters (UK keyboard) |

When the agent's connection ends, its breakpoints are removed and a stopped ST runs on. Keys and
screenshots work only while the ST runs (Hatari reads its FIFO between frames).

## STinG

STinG 1.26, the TCP/IP stack for TOS, runs in Hatari: it talks SLIP over the ST's serial port to the
kit's **SLIP bridge** on the PC, which passes the ST's packets to libslirp (the user-mode network
stack QEMU uses). No root, no network interface on the PC.

```sh
tools/setup-linux.sh sting    # once: downloads STinG 1.26 (pinned, checksums) into opt/sting
make sting-test               # headless: STinG boots, STNGTEST.TOS does DNS + TCP -> build/sting-test.png
make sting-run                # the same in a window: run C:\STNGTEST.TOS or your own STinG program
make sting-run FWD=tcp:2323:23   # also: 127.0.0.1:2323 on the PC reaches port 23 on the ST
make slip-test                # checks only the bridge, without Hatari
```

![STNGTEST.TOS in Hatari: DNS and a TCP exchange with the PC](docs/sting-test.png)

**What is on drive C** (`make stingdisk` -> `build/stingdisk/`):

| File | What |
|---|---|
| `AUTO\STING.PRG`, `AUTO\STING.INF` | STinG 1.26 kernel, path to its folder |
| `STING\TCP.STX`, `UDP.STX`, `RESOLVE.STX` | STinG's protocol modules (TCP.STX 01.41 by Christian Zietz) |
| `STING\SLIP.STX` | **the kit's own serial driver** (`sting/slip.c`) |
| `STING\DEFAULT.CFG`, `ROUTE.TAB` | settings (`sting/`; written with CR LF - STinG 1.26 misreads LF-only files) |
| `STNGTEST.TOS` | the test program and smallest STinG client example (`sting/stngtest.c`) |
| `PING.PRG` | STinG's GEM ping |

**The ST's network:** ST **10.0.2.15**, gateway **10.0.2.2** (= the PC; 10.0.2.2 also reaches the PC's
own 127.0.0.1), DNS **10.0.2.3**. Connections to the LAN and the internet go out through the PC.
`SLIP_IP`, `SLIP_MTU`, `SLIP_BAUD` in `DEFAULT.CFG` change the ST's side.

**Why our own SLIP.STX:** STinG's `SERIAL.STX` needs the XBIOS call `Bconmap` (TOS 2+, or HSModem on
TOS 1), which EmuTOS's 192 KB image doesn't have, and its last binary (01.15) crashes on the 256 KB image.
`SLIP.STX` uses only what every TOS has (the BIOS character vectors of the serial port, `Rsconf`),
reads its settings from `DEFAULT.CFG` and switches the port on by itself - no control panel needed.
So the same disk should also work on a real ST with TOS 1.x: copy `build/stingdisk` to its drive C
and run `build/slipbridge --tty /dev/ttyUSB0 --baud 19200` on the PC (not tested on hardware yet).

**Your own STinG program:** `sting/stingapi.h` (the client API, written for the kit from STinG's
`TRANSPRT.H` layout) + `sting/stinglib.c`, built with `-mshort -ffixed-d2 -ffixed-a2` and no C library
like `STNGTEST.TOS` in the Makefile: STinG is Pure C code (16-bit `int`, may change d2/a2).
Plan and background: [`docs/sting.md`](docs/sting.md).

**Special solution:** STs in the LAN through a Livingston PortMaster (a terminal server from the 1990s) instead of the
bridge, with a 720 KB floppy image (STinG + Quest client): [`special/portmaster`](special/portmaster/README.md).

## A new project: `make new`

```sh
make new DIR=../my-game              # NAME=mygame for the program (default: the folder's name)
cd ../my-game/platforms/atari-st && make run
```

writes a small C project that builds, runs and shoots at once:

- `my-game/core/` - the program (`main.c`: says hello, counts keys until RETURN) and
  `retro_platform.h`, the calls it may use: `rp_init`, `rp_clear`, `rp_print`, `rp_text`
  (text at a fixed place), `rp_clock` (a clock, `RP_HZ` counts a second), `rp_key`, `rp_wait_key`,
  `rp_stick` and `rp_fire` (joystick: the joystick port; `KEYS='joy ...'` cannot move it, Hatari's script channel only has keys), `rp_exit`,
  and for games `rp_colour` (six colours), `rp_shape` (own characters) and `rp_tone` (sound).
  Here: black on white on a monochrome monitor, sound: the sound chip; `make run` has the sound on.
  The rules for portable C on all the kits' compilers are in that file.
- `my-game/platforms/atari-st/` - this machine's layer (`platform.c`, `platform.h`) and a `Makefile` with
  `make`, `make run`, `make shot`, `make disk`, `make clean` and `make program` (prints the program's path).

**The network** is there when a C file in `core/` says `#include "rp_net.h"`: `rp_net_get(host, path, answer, size)` fetches a
text from a web server; `rp_net_open`, `rp_net_send`, `rp_net_read` and `rp_net_close` are one TCP connection for a protocol
of your own. The same calls work on all nine machines; the rules are in `core/rp_net.h`. Without that line the
program stays as small as before. Here it uses STinG (`tools/setup-linux.sh sting`, `tools/setup-macos.sh sting`) with `lib/fujinet/`; in Hatari this computer is `10.0.2.2`.
Plain HTTP only. The network code is GPL-3, so a program that you pass on with it has to be GPL-3 too.

`core/` is the same in every kit with `make new`. Run `make new DIR=../my-game` in another kit (e.g.
`development-kit-amiga-and-fujinet`) and `platforms/amiga/` joins the project around the same core; files
already in `core/` are kept (only a `retro_platform.h` from an older kit that you did not change is
brought up to date, because the new machine needs its new calls). The project's Makefiles find the kit in `my-game/devkits/` or next to
the project folder; from anywhere else: `make DEV=/path/to/this/kit`.

The program is `build/NAME.TOS` (capitals, at most 8 characters). Text goes through the TOS console
(VT52), keys through the BIOS (cursor keys by their scan codes); `rp_exit` waits for a key before the
desktop draws over the screen.

`make` also writes `build/NAME.lbl`, made with `nm` before the program is stripped: every function and
global variable, static ones too, counted from the start of the program. The Retro Workbench's
inspector reads it (code view, watch list, breakpoints by name).

`build/NAME.lines` (since 2026-12-29) says which C line every address of the program belongs to: the Retro Workbench's
inspector shows the line and takes `main.c:24` as a breakpoint. `tools/clines.py` writes it at every build, from GCC's `-g`, before the strip;
the program itself is the same without it.

## Disk images: `make disk`

```sh
make disk PROGRAM=/path/to/GAME.TOS                # -> /path/to/GAME.st     # IMAGE=path: somewhere else
```

The program alone on a 720 KB floppy (`.st`, FAT12 written by mtools: `sudo apt install mtools`); start it from the desktop. An `.st` as `PROGRAM` is copied. Tested: Hatari boots such a floppy (without drive C, with the program in `A:\AUTO` for the test) and runs `HELLO.TOS`. `tools/stshot.sh` also takes a path with a drive now, e.g. `A:\GAME.TOS` with `HATARI_EXTRA="--disk-a game.st"`.
The Retro Workbench runs it after every good build when the project file says `"disk": true`.

## The kit for tools: `retrokit.json`

`retrokit.json` describes this kit for scripts and tools that drive several kits the same way
(format version 0.1): the machine and its screen, the languages and network library, the setup
script and its parts, the program formats and how a program is given (`PROGRAM=`), the commands
(`make check`, `make`, `make run`, `make shot`, `make mcp`, `make stop`), what a shot writes and how
long it runs (`SHOT_MS=`), the key script commands (with the core `wait Nms`, `type`, `key`, `joy`
that every kit understands), the MCP server and the ports. In a command, `{file}`, `{ms}` and
`{keys}` stand for the values a tool fills in. Every kit of the family has one in its top folder.

## The other kits

The same kind of kit - toolchain, emulator, headless `make shot` and an MCP server for AI agents - for other machines:

| Kit | Built on |
|---|---|
| [Atari 8-bit (XL/XE) and FujiNet](https://github.com/joergr72idb/development-kit-atari-xl-and-fujinet) | cc65, fujinet-lib, FastBasic, atari800 |
| [Commodore 64 and FujiNet](https://github.com/joergr72idb/development-kit-c64-and-fujinet) | cc65, fujinet-lib, VICE with FujiNet |
| [Amstrad CPC and the M4 board](https://github.com/joergr72idb/development-kit-cpc-and-m4) | SDCC, RASM, CPCSyntaxError with M4 |
| [Apple II and FujiNet](https://github.com/joergr72idb/development-kit-apple2-and-fujinet) | cc65, fujinet-lib, FujiNet Go Apple II |
| [IBM PC/AT and FujiNet](https://github.com/joergr72idb/development-kit-pc-and-fujinet) | Open Watcom, fujinet-lib, 86Box |
| [Sinclair QL (FujiNet planned)](https://github.com/joergr72idb/development-kit-ql-and-fujinet) | C68, GNU as, sQLux |
| [ZX Spectrum and the Spectranet](https://github.com/joergr72idb/development-kit-zx-spectrum-and-spectranet) | z88dk, Fuse |

## Build your own reference library

The manuals of the time - programmer's references, technical guides, ROM listings, the
datasheets of the chips - are the best source for registers, addresses, timings and ROM or
operating system calls: better than memory, and much better than an AI's guess. This repository
cannot ship them, because most are still under copyright. **Everyone has to build their own
library.** Many Atari ST books and manuals are scanned on the Internet Archive
([archive.org](https://archive.org)); check the rights for each one before you download it.

Keep the PDFs next to the repositories, outside git, for example `../reference/<machine>/`, with a
text version of each (OCR, e.g. `ocrmypdf` and `pdftotext`) so that `grep` finds a register in
seconds. This repository's `CLAUDE.md` tells an AI agent to search that folder before it states a
hardware fact, and to name book and page; without the folder it says so instead of guessing.

## Licence

The kit's own files: MIT (see `LICENSE`), except `sting/slip.c` (GPL-2.0 or later, it follows TheHulk's
`CART_NET.STX`) and `lib/fujinet/` (GPL-3.0). The tools it downloads keep their own licences (GCC and binutils GPL, EmuTOS GPL,
mintlib/gemlib/libcmini see their sources). **STinG** is freeware by Peter Rottengatter and Ronald
Andersson ("released as FREEWARE for use and distribution, but not as Public Domain"), TCP.STX 01.41 by
Christian Zietz: it is not part of this repository - `tools/setup-linux.sh sting` downloads it from
[TheHulk's repository](https://github.com/RetroLoft/thehulk) (source: [th-otto/STinG](https://github.com/th-otto/STinG)).
