#!/bin/sh
# Headless Hatari run: boots EmuTOS with stdisk/ as drive C, starts a program, takes a screenshot
# and reads the text screen from it (tools/sttext.py: <out>.txt next to <out.png>).
#   tools/stshot.sh <PRG on drive C, a path with a drive (A:\GAME.TOS), or -> <seconds> <out.png> [keys]
# keys: a key script (tools/stkeys.py: wait Nms; type TEXT; key NAME; joy DIR - the core every kit
#       understands), played from Hatari's start. The older form still works: single characters or ST
#       scan codes (57 = space, 28 = Return, 1 = Esc), e.g. "57" or "y 28", sent one by one after half
#       of the time. No window, no sound.
set -e
# macOS: SDL3 (behind sdl2-compat) gives every window OpenGL by default, which SDL's offscreen
# driver cannot create - SDL_VIDEO_EXTERNAL_CONTEXT=1 turns that default off
if [ "$(uname -s)" = Darwin ]; then export SDL_VIDEO_EXTERNAL_CONTEXT=1; fi
K="$(cd "$(dirname "$0")/.." && pwd)"
PRG="$1"; SECS="${2:-10}"; OUT="${3:-$K/build/shot.png}"; KEYS="${4:-}"
TXT="${OUT%.png}.txt"
B="$K/build/hatari"; mkdir -p "$B/home" "$B/shot"; rm -f "$B/fifo" "$B/shot"/*.png "$TXT"
AUTO=""; [ "$PRG" = "-" ] || AUTO="--auto C:\\$PRG"
case "$PRG" in *:*) AUTO="--auto $PRG";; esac     # with a drive (A:\GAME.TOS from a floppy: HATARI_EXTRA="--disk-a x.st")
HOME="$B/home" XDG_CONFIG_HOME="$B/home/.config" SDL_VIDEODRIVER=offscreen SDL_AUDIODRIVER=dummy \
    timeout $((SECS + 30)) hatari $("$K/tools/hatari-opts.sh") --screenshot-dir "$B/shot" \
    --cmd-fifo "$B/fifo" $AUTO >"$B/shot.log" 2>&1 &
pid=$!
i=0; while [ ! -p "$B/fifo" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i + 1)); done
[ -p "$B/fifo" ] || { echo "Hatari did not start, see $B/shot.log"; exit 1; }
case "$KEYS" in
    *";"*|wait\ *|type\ *|key\ *|joy\ *) SCRIPT=1 ;;
    *) SCRIPT= ;;
esac
if [ -n "$SCRIPT" ]; then
    python3 -I "$K/tools/stkeys.py" "$B/fifo" "$SECS" "$KEYS" || { echo "hatari-shortcut quit" > "$B/fifo"; exit 1; }
elif [ -n "$KEYS" ]; then
    sleep $((SECS / 2))
    for k in $KEYS; do echo "hatari-event keypress $k" > "$B/fifo"; sleep 0.3; done
    sleep $((SECS - SECS / 2))
else
    sleep "$SECS"
fi
echo "hatari-shortcut screenshot" > "$B/fifo"; sleep 1
echo "hatari-shortcut quit" > "$B/fifo"
wait $pid 2>/dev/null || true
f=$(ls "$B/shot"/*.png 2>/dev/null | head -1)
[ -n "$f" ] || { echo "no screenshot, see $B/shot.log"; exit 1; }
mv "$f" "$OUT"; echo "screenshot: $OUT"
python3 -I "$K/tools/sttext.py" "$OUT" "${TOS:-$K/opt/emutos/etos192uk.img}" "$TXT" && echo "text screen: $TXT"
