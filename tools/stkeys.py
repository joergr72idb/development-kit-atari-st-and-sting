#!/usr/bin/env python3
"""Plays a key script into a running Hatari through its command FIFO (make shot, tools/stshot.sh).

    stkeys.py FIFO SECONDS 'SCRIPT'

From Hatari's start: the script's commands one after the other, then nothing until SECONDS have
passed since the start (the screenshot is taken after that). SCRIPT: commands separated by ';'
(`\\;` = a ';' in the text) - the key script core every kit understands:

    wait Nms      wait N milliseconds (also 'wait N': the ST counts in ms; EmuTOS boots in ~5 s)
    type TEXT     types TEXT on the UK keyboard (\\n = Return)
    key NAME      one key: RETURN ENTER SPACE ESC TAB BACKSPACE UP DOWN LEFT RIGHT F1-F10 HELP UNDO
                  DELETE INSERT HOME, a character, a scan code (2-3 digits) or MOD+KEY (shift ctrl alt)
    joy DIR       Hatari's FIFO has no joystick events: up down left right tap the cursor keys,
                  fire = Space

Keys go through `hatari-event` like the MCP server's (tools/st_mcp.py: its key table is used).
"""
import importlib.util
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)            # python3 -I leaves this folder out, and st_mcp.py needs st_chips.py
spec = importlib.util.spec_from_file_location("st_mcp", os.path.join(HERE, "st_mcp.py"))
st_mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st_mcp)

JOY = {"up": "up", "down": "down", "left": "left", "right": "right", "fire": "space"}


def key_cmds(key):
    try:
        return st_mcp.Session.key_cmds(None, key)
    except st_mcp.Error as e:
        sys.exit(f"stkeys: {e}")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    fifo, secs, script = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    start = time.monotonic()
    steps = []                                  # check the whole script before the first key
    for part in script.replace("\\;", "\0").split(";"):
        word, _, arg = part.strip().partition(" ")
        arg = arg.strip().replace("\0", ";")
        if not word:
            continue
        if word == "wait":
            ms = arg[:-2] if arg.endswith("ms") else arg
            if not ms.isdigit():
                sys.exit(f"stkeys: wait Nms, not {part.strip()!r}")
            steps.append(("wait", int(ms)))
        elif word == "type":
            steps += [("key", key_cmds(c)) for c in arg.replace("\\n", "\n")]
        elif word == "key":
            steps.append(("key", key_cmds(arg.lower() if len(arg) > 1 else arg)))
        elif word == "joy":
            if arg.lower() not in JOY:
                sys.exit(f"stkeys: joy up, down, left, right or fire, not {arg!r}")
            steps.append(("key", key_cmds(JOY[arg.lower()])))
        else:
            sys.exit(f"stkeys: unknown command {word!r} (wait, type, key, joy)")
    with open(fifo, "w") as f:
        for kind, what in steps:
            if kind == "wait":
                time.sleep(what / 1000)
                continue
            for c in what:                      # as tools/st_mcp.py sends them
                f.write(c + "\n")
                f.flush()
                time.sleep(0.04)
            time.sleep(0.1)
    rest = secs - (time.monotonic() - start)
    if rest < 0:
        print(f"stkeys: the script took {secs - rest:.1f} s, longer than the run ({secs:g} s)", file=sys.stderr)
    time.sleep(max(0, rest))


if __name__ == "__main__":
    main()
