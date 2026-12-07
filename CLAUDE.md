# CLAUDE.md - Development kit for the Atari ST and STinG

Toolchain only - real programs live in their own project folders and point to this kit.

- `tools/setup-linux.sh` builds into `opt/` (sources `src/`, downloads `src/dl/`, logs `build/logs/`).
  The cross compiler (m68k-atari-mintelf, GCC 13 + binutils 2.42, FreeMiNT branches) is built from
  source - Thorsten Otto's prebuilt compiler binaries were not used (2026-12-07: running a downloaded
  host binary was refused by the safety check while the user was away). His -dev packages (mintlib,
  fdlibm, gemlib) are 68000 code only and unpacked into the sysroot.
- Hatari is the apt package (2.6.1 here). Always run it with its own HOME/XDG_CONFIG_HOME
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
