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
  go to `--screenshot-dir` as grabNNNN.png. EmuTOS boots to the desktop in about 5 s.
- `--harddrive stdisk` = GEMDOS drive C, `--auto C:\PRG` starts a program after boot.
- EmuTOS 1.4, 192 KB UK image (`etos192uk.img`) - free, no Atari ROM in the kit.
- HELLO.TOS: mintlib 109 KB, `LIBC=cmini` 13 KB; both checked in Hatari 2026-12-07 (text, then
  KEYS=57 back to the desktop). libcmini is pinned to master d4f4e0e: v0.54 fails with GCC 13.
- STinG: docs/sting.md (plan: Hatari RS-232 <-> pty <-> SLIP bridge with libslirp, no root).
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
