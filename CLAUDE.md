# CLAUDE.md - Development kit for the Atari ST and STinG

Toolchain only - real programs live in their own project folders and point to this kit.

- `tools/setup-linux.sh` builds into `opt/` (sources `src/`, downloads `src/dl/`, logs `build/logs/`).
  The cross compiler (m68k-atari-mintelf, GCC 13 + binutils 2.42, FreeMiNT branches) is built from
  source - Thorsten Otto's prebuilt compiler binaries were not used (2026-12-07: running a downloaded
  host binary was refused by the safety check while the user was away). His -dev packages (mintlib,
  fdlibm, gemlib) are 68000 code only and unpacked into the sysroot.
- Hatari is the apt package (2.5.0 on Debian 13, 2026-12-09). Always run it with its own HOME/XDG_CONFIG_HOME
  (`build/hatari/home`): without that it read settings from outside the kit (an extended VDI screen
  1024x768 and drives C-F) - `tools/hatari-opts.sh` + the Makefile do this.
- Headless: `SDL_VIDEODRIVER=offscreen SDL_AUDIODRIVER=dummy`, `--cmd-fifo` for
  `hatari-shortcut screenshot|quit` and `hatari-event keypress <key>` (tools/stshot.sh; <key> = one character or a scan code, 57 space,
  28 Return - names like `space` are refused). Screenshots
  go to `--screenshot-dir` as grabNNNN.png (palette PNG, 832x552 with borders in low/medium: screen at 96,58;
  high 640x400 without). EmuTOS boots to the desktop in about 5 s.
- `build/shot.txt` (2026-12-17): stshot.sh runs tools/sttext.py on the screenshot - cells matched against the
  TOS image's GEM fonts, found by their headers ("8x8 system font"/"8x16 system font" name at header+4,
  dat_table/form_width/form_height at +76, ROM base $FC0000 for 192 KB), resolution + origin tried, exact or
  nearest within 4 pixels, both polarities. Tested: HELLO low + mono, a Setscreen medium test with ESC p inverse.
  The GEM desktop's menu bar is not on the cell grid and icon labels use the 6x6 font: `#`.
- Key script core (2026-12-17, same in all 8 kits): tools/stkeys.py plays `wait Nms; type; key NAME; joy DIR`
  into the FIFO from Hatari's start (keys via st_mcp.py's Session.key_cmds, loaded with importlib), then waits
  until SECONDS. stshot.sh takes it when KEYS has a ';' or starts with a command word; else the old form (keys at
  SECONDS/2 - at 5 s they arrive before HELLO runs, old behaviour). joy = cursor keys, fire Space (no FIFO
  joystick). Tested with a Crawcin scan code program: A b 1 Return Up Left Space F1 Ctrl+C Esc all exact.
- `--harddrive stdisk` = GEMDOS drive C, `--auto C:\PRG` starts a program after boot.
- EmuTOS 1.4, 192 KB UK image (`etos192uk.img`) - free, no Atari ROM in the kit. Downloads are tried three times; if
  SourceForge stays away, the setup builds the tag VERSION_1_4 from GitHub with the kit's compiler (2027-01-02; runs the
  same in Hatari, not byte for byte the official file; the macOS script's fallback was never run on a Mac).
- HELLO.TOS: mintlib 109 KB, `LIBC=cmini` 13 KB; both checked in Hatari 2026-12-07 (text, then
  KEYS=57 back to the desktop). libcmini is pinned to master d4f4e0e: v0.54 fails with GCC 13.
- STinG: docs/sting.md. The SLIP bridge `tools/slipbridge.c` (libslirp, no root; `make slip`, `make net`,
  `make slip-test` = tools/slip_test.py plays the ST with hand-made packets, all PASS 2026-12-14).
  libslirp lessons: frames to the guest are padded to 60 bytes - cut to the IP total length before SLIP;
  give BOTH register_poll_fd and register_poll_socket callbacks (config version < 6 calls the old one,
  a NULL one crashed slirp_add_hostfwd). The Quest ST client's own serial protocol (quest repo
  tools/st_bridge.py) is separate and stays.
- STinG in Hatari WORKS (2026-12-14): `tools/setup-linux.sh sting` (1.26 set from TheHulk's repo, pinned +
  SHA-256), `make stingdisk` / `sting-test` (PASS) / `sting-run`. Serial driver = the kit's sting/slip.c
  (SLIP.STX, GPL-2.0+ because it follows TheHulk's CART_NET.STX; rest of the kit MIT). STinG's SERIAL.STX
  does not work here: needs Bconmap (EmuTOS 192k: Bconmap(0) = 44 = unsupported), 01.15 crashes on 256k.
  STinG code is Pure C: build clients/modules with `-mshort -ffixed-d2 -ffixed-a2 -nostdlib`, start file
  sting/init.S (programs) or stxinit.S (modules, basepage at 4(sp), Ptermres). Drivers run in STinG's 200 Hz
  thread: no BIOS traps, call the xcon* vectors (0x51E..), never wait. DEFAULT.CFG needs CR LF.
  STNGTEST waits 30 s then quits: screenshot at ~20 s. The 40-column screen does not wrap: ESC v.
- Never put `rm -rf` lines into heredocs in a shell command: the safety check refuses the whole
  command. Write such files with the editor.
- **MCP (2026-12-09):** tools/st_mcp.py (stdio, stdlib only, `.mcp.json` name `atari-st`) talks to
  tools/st_ctl.py (`make mcp`), which runs Hatari with stdin/stdout/stderr as pipes - no Hatari
  patch. Debugger answers come on **stderr**; its `> ` prompt and the echo of commands typed on
  stdin on **stdout**, with the `--conout 2` console text. While running, debugger commands go
  through the FIFO (`hatari-debug CMD`), ended by `hatari-debug e $5EA1B0D` as a marker. Stopped =
  stdout ends with `> ` and stderr has a `CPU=$...` line (a program's own `> ` prompt must not
  count). The FIFO is not read while the debugger is stopped (keys/screenshots refused then).
  Pause = `b pc > 0 :once`; program start = `b pc = TEXT && TEXT < $e00000 :once` + warm reset
  (TEXT also follows EmuTOS's own ROM programs). `c N` steps N instructions.
- Symbols: Hatari auto-loads a program's own symbol table (not after strip). NAME.sym next to the
  program is auto-loaded with **code symbols only**; `symbols FILE TEXT` with `gst2ascii` output
  (all addresses relative to TEXT) loads data/BSS too. nm's lower-case types are skipped by Hatari.
- `hatari-event keypress X`: letters and digits as characters (upper case gets Shift), 2-3 digit
  numbers are scan codes (one digit = that character: send `01` for Esc); other symbols give
  nothing - st_mcp.py sends their UK scan codes (+ keydown/keyup 42 for Shift).
- Breakpoint conditions: memory reads `(a0).w`, `($44c).b`, no arithmetic inside; a quoted
  "expression" is evaluated once when set.
- `breakpoint` watch `write:ADDR` (2026-12-29) = the form of the Atari XL and C64 kits, for the workbench's inspector: Hatari's `(ADDR).l ! (ADDR).l`,
  which stops after the value has changed; no reads. 4 bytes by default: GCC's int is big-endian, its low byte is the last one.
- `chips`, `set_register` (2026-12-30): tools/st_chips.py reads Hatari's `info ym`, `info mfp`, `info video` and `m $ff8200`/`$ff8240` (Hatari's own memory, no bus read, no patch).
  The MFP's timer data there is the start value. `r d0=$..`, also `sr` and `pc`, works while stopped. Watches in the chips: 1 byte, a colour 2. The sound chip (R0-R15) needs two conditions a
  register: `($ff8800).b` becomes n, and `($ff8802).b` changes while it is n, in this order: Hatari compares with the value it last saw at that part. Several conditions are set with the
  ST paused (else the first stops it and the rest waits in the FIFO until the next continue: 3 of 40). `watch` in a stop's answer comes from "condition(s) matched". Test: the workbench's
  `RWB_INSPECT=chips_st tools/itest.sh`. Machine `st` only: no STE registers.
- `retrokit.json` (2026-12-17) describes the kit for tools that drive several kits (format 0.1, see README):
  keep it in step when targets, variables, ports, outputs, key commands or the MCP server change.
- Hatari's `r` prints the PC line in lower-case hex: `registers` missed `PC` until 2026-12-28.
- `make new` (2026-12-22): `template/core/` is a copy of the Retro Workbench's `template/core/` (its `tools/sync-template.sh` writes it, its unit test checks it): change it there, not here. `template/platforms/*/` is this kit's own. Its Makefile writes `build/NAME.lbl` with nm before the strip (2026-12-28; every C name, relative to TEXT): the workbench's inspector reads it.
- `make new` layer, colours/own characters/sound (2026-12-28, from the example game Solder Bugs): `rp_colour`,
  `rp_shape`, `rp_tone`. Test: the workbench's `platform/test/show.c` (and `layer.c`) as core/main.c. The key click (conterm $484 bit 0) is off while
  a program runs: it plays on the sound chip's channel A too.
- st_ctl.py `debug` on a running ST: Hatari drops a command that arrives on the FIFO right behind another one. The end mark is sent when the command's echo is back, repeated if lost, with a new number each time (before 2026-12-28 every answer took the 10 s timeout).

## macOS (2026-12-26)

- `tools/setup-macos.sh`: Homebrew bison (on PATH: macOS's is too old for GCC), gmp/mpfr/libmpc via
  --with-gmp etc. (no download_prerequisites), --without-isl, --with-system-zlib for binutils and GCC
  (bundled zlib: `#define fdopen(fd,mode) NULL` breaks the SDK's _stdio.h), `shasum -a 256 -c`.
- stshot.sh and st_ctl.py set SDL_VIDEO_EXTERNAL_CONTEXT=1 on macOS: otherwise Hatari's offscreen window
  fails ("Could not initialize OpenGL / GLES library") and stshot.sh hangs writing to the fifo.

- `make new` network (2026-12-29): `core/rp_net.h/.c/.mk`; `rp_net.mk` sets NETWORK when a core file includes rp_net.h and rewrites `build/network` when that changes. Test: the workbench's `platform/test/net.c` as core/main.c with `net_server.py`.
- `freeze`/`restore` (2026-12-31): Hatari's debugger `statesave`/`stateload` in a file of our own (mark, JSON line, sha256). `statesave` asks before it
  overwrites and then hangs: always a fresh file name. `stateload` drops the breakpoints (put back) and runs ONE instruction: frozen with a `JMP pc` at $10000
  (below $800 only supervisor mode may read) and interrupts masked, `back()` undoes it. A watch's stop names the instruction (`history`). `read_memory` up to 64 KB.
  Test: the workbench's `RWB_INSPECT=investigate_st` and `freeze_st tools/itest.sh`.

## Reference library (local, never in git)

- Before stating registers, addresses, timings or ROM/BIOS/OS calls, search the private reference
  library first: `cd ../reference && _tools/find.sh PATTERN atari-st` (16 Atari ST books). Name the source with book
  and PDF page (e.g. "Programmierlexikon für den Atari ST p.90"). The text is OCR: check hex values
  and tables on the PDF page itself. If the library is missing (another computer) or has nothing,
  say so instead of guessing.
