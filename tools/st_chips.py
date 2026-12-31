"""What is in the ST's video chips, the YM2149 and the MFP, with its meaning (st_mcp.py's tool "chips").

Everything comes from Hatari's debugger ("info ym", "info mfp", "info video", and "m" for the video registers): nothing is read
through the bus. An ST gives the sound registers back only one at a time, after selecting them, and its timers' data registers
give the running counter, not the value written.
Bits: Peel, The Concise Atari ST 68000 Programmer's Reference Guide PDF p.44-46 (MFP), 64-65 (picture), 70-71 (sound); Louis-Guerin,
Atari ST FD/HD Programming p.12 (port A), 14-15 (MFP)."""
import math
import re

YM_CLOCK, MFP_CLOCK = 2000000, 2457600
SELECT, DATA = 0xFF8800, 0xFF8802
NOTES = "C C# D D# E F F# G G# A A# B".split()
SHAPES = {8: "falls again and again", 9: "falls, then silent", 10: "falls and rises again and again", 11: "falls, then loud", 12: "rises again and again",
          13: "rises, then loud", 14: "rises and falls again and again", 15: "rises, then silent"}
INT_A = ["timer B", "serial: send error", "serial: ready to send", "serial: receive error", "serial: byte received", "timer A", "ring indicator",
         "monochrome monitor"]
INT_B = ["printer busy", "serial: DCD", "serial: CTS", "blitter", "timer D", "timer C (200 Hz clock)", "keyboard and MIDI", "disk"]
DIVIDE = (0, 4, 10, 16, 50, 64, 100, 200)


def names(v, texts, none="none"):
    return ", ".join(texts[i] for i in range(7, -1, -1) if v >> i & 1) or none


def row(name, address, value, means, digits=2, **more):
    """address: a number, a register of the sound chip ("R7"), or (first, last)"""
    first, last = address if isinstance(address, tuple) else (address, None)
    text = lambda a: a if isinstance(a, str) else f"${a:06X}"
    return {"name": name, "address": text(first), **({"last": text(last)} if last is not None else {}), "value": f"${value:0{digits}X}",
            "means": means, **more}


def hertz(f):
    return f"{f:.0f} Hz" if f >= 100 else f"{f:.3g} Hz"


def note(f):
    n = round(12 * math.log2(f / 440)) + 69
    return f"{NOTES[n % 12]}{n // 12 - 1}" if 12 <= n <= 119 else ""


def video(d, info):
    """d: address -> byte, from Hatari's memory dump"""
    base, sync, res = d[0xFF8201] << 16 | d[0xFF8203] << 8, d[0xFF820A] & 3, d[0xFF8260] & 3
    m = re.search(r"HBL line\s*:\s*(\d+)", info)
    out = [row("VBASE", (0xFF8201, 0xFF8203), base, f"the picture is at ${base:06X}, always at a multiple of 256", 6,
               title="two registers: the address without its last byte"),
           row("RES", 0xFF8260, res, ("low: 320 x 200, 16 colours", "medium: 640 x 200, 4 colours", "high: 640 x 400, black and white", "not a valid mode")[res]),
           row("SYNC", 0xFF820A, sync, ("50 Hz" if sync & 2 else "60 Hz") + (", clock from outside" if sync & 1 else ""))]
    if m:
        out.append(row("LINE", 0xFF8209, int(m[1]), f"the beam draws line {m[1]}", 3, read=True, title="where the beam is now, as Hatari counts; the ST has only the address counter $FF8205-$FF8209"))
    for i in range(16):
        v = (d[0xFF8240 + 2 * i] << 8 | d[0xFF8241 + 2 * i]) & 0x777
        r, g, b = v >> 8, v >> 4 & 7, v & 7
        if res == 2:
            used = "paper white, ink black" if i == 0 and v & 1 else "paper black, ink white" if i == 0 else "not used in high resolution"
        else:
            used = "background and border: " if i == 0 else "" if res == 0 or i < 4 else "not used in medium resolution: "
            used += f"red {r}, green {g}, blue {b} of 7"
        out.append(row(f"COLOR{i}", 0xFF8240 + 2 * i, v, used, 3, colour="#" + "".join(f"{x * 255 // 7:02X}" for x in (r, g, b))))
    return out


def sound(info):
    r = [0] * 16
    for n, v in re.findall(r"Reg \$([0-9A-Fa-f]{2}) : \$([0-9A-Fa-f]{2})", info):
        r[int(n, 16)] = int(v, 16)
    period = r[11] | r[12] << 8
    cycle = YM_CLOCK / (256 * max(period, 1))
    out = []
    for i, c in enumerate("ABC"):
        t = r[2 * i] | (r[2 * i + 1] & 15) << 8
        f = YM_CLOCK / (16 * max(t, 1))
        on, noise, level = not r[7] >> i & 1, not r[7] >> i + 3 & 1, r[8 + i] & 31
        out.append(row(f"TONE {c}", (f"R{2 * i}", f"R{2 * i + 1}"), t, hertz(f) + (f", about {note(f)}" if note(f) else "") +
                       ("" if on and level else " - not heard: " + ("its level is 0" if on else "off in the mixer")), 3))
        out.append(row(f"LEVEL {c}", f"R{8 + i}", level, ("the envelope sets it" if level & 16 else f"{level} of 15" if level else "0: silent") +
                       ("" if not level or on or noise else " - neither tone nor noise: only clicks when it changes")))
    f = YM_CLOCK / (16 * max(r[6] & 31, 1))
    out.append(row("NOISE", "R6", r[6] & 31, f"{f / 1000:.3g} kHz" + ("" if ~r[7] & 0x38 else " - on in no channel")))
    tone, noise = ("".join(c for i, c in enumerate("ABC") if not r[7] >> i + k & 1) or "none" for k in (0, 3))
    ports = [f"port {p} is an {'output' if r[7] >> b & 1 else 'input'}" for p, b in (("A", 6), ("B", 7))]
    out.append(row("MIXER", "R7", r[7], f"tone: {tone}; noise: {noise}; " + ", ".join(ports), title="a 0 bit switches a channel on"))
    used = any(r[8 + i] & 16 for i in range(3))
    shape = r[13] & 15
    out.append(row("ENVELOPE", ("R11", "R12"), period, f"one ramp takes {1000 / cycle:.3g} ms" + ("" if used else " - no channel uses it"), 4))
    out.append(row("SHAPE", "R13", shape, SHAPES[9 if shape < 4 else 15 if shape < 8 else shape], 1, title="writing it starts the envelope again, also with the same value"))
    a = r[14]
    out.append(row("PORT A", "R14", a, "; ".join(["disk drive " + ("A" if not a & 2 else "B" if not a & 4 else "none") + f", side {0 if a & 1 else 1}",
                   f"RTS {'off' if a & 8 else 'on'}, DTR {'off' if a & 16 else 'on'}", f"printer strobe {'high' if a & 32 else 'low'}", f"GPO {a >> 6 & 1}"]),
                   title="no sound: the disk drives and the serial port hang on it"))
    out.append(row("PORT B", "R15", r[15], "the printer's data"))
    return out


def mfp(info):
    def g(name):
        m = re.search("^" + re.escape(name) + r":\s*0x([0-9a-f]+)", info, re.M | re.I)
        if not m:
            raise ValueError(f"Hatari's 'info mfp' has no {name}")
        return int(m[1], 16)
    ea, eb, ma, mb, vec, pins = (g(n) for n in ("Interrupt A Enable", "Interrupt B Enable", "Interrupt A Mask", "Interrupt B Mask", "Vector", "General Purpose Pins"))
    out = [row("GPIP", 0xFFFA01, pins, "; ".join(["colour monitor" if pins & 128 else "monochrome monitor", "disk: " + ("quiet" if pins & 32 else "has finished"),
                                                  "keyboard, MIDI: " + ("quiet" if pins & 16 else "a byte is there"), "printer " + ("busy or none" if pins & 1 else "ready")]), read=True),
           row("AER", 0xFFFA03, g("Active Edge"), "interrupt when the line goes up: " + names(g("Active Edge"), ["printer busy", "DCD", "CTS", "blitter", "keyboard and MIDI", "disk", "ring", "monochrome monitor"])),
           row("IERA", 0xFFFA07, ea, "on: " + names(ea, INT_A)), row("IERB", 0xFFFA09, eb, "on: " + names(eb, INT_B)),
           row("IMRA", 0xFFFA13, ma, "let through: " + names(ma, INT_A)), row("IMRB", 0xFFFA15, mb, "let through: " + names(mb, INT_B)),
           row("VR", 0xFFFA17, vec, f"vectors ${(vec & 0xF0) * 4:03X}-${(vec & 0xF0) * 4 + 60:03X}; the end of an interrupt is " + ("told by the program" if vec & 8 else "automatic"))]
    cd = g("Timer C/D Control")
    for t, control, address, cshare, daddress in (("A", g("Timer A Control") & 15, 0xFFFA19, "", 0xFFFA1F), ("B", g("Timer B Control") & 15, 0xFFFA1B, "", 0xFFFA21),
                                                  ("C", cd >> 4 & 7, 0xFFFA1D, "the high half of the register", 0xFFFA23), ("D", cd & 7, 0xFFFA1D, "the low half of the register", 0xFFFA25)):
        start = g(f"Timer {t} Data") or 256
        what = {"A": "the printer's busy line", "B": "the picture's lines"}.get(t)
        divide = DIVIDE[control & 7]
        if not control:
            mode, rate = "stands still", "the timer stands still"
        elif control == 8:
            mode, rate = f"counts {what}", f"an interrupt every {start} " + ("lines" if t == "B" else "times")
        else:
            f = MFP_CLOCK / divide / start
            mode = f"2.4576 MHz / {divide}" + (f", only while {what} is high" if control > 8 else "")
            rate = hertz(f) + (f", for {f / 32:.0f} baud" if t == "D" and g("USART Control") & 128 else "")
        out.append(row(f"T{t}CR", address, control, mode, 1, **({"title": cshare} if cshare else {})))
        out.append(row(f"T{t}DR", daddress, start & 255, f"start value {start}: {rate}", title="written: reading this address gives the running counter"))
    u = g("USART Control")
    out.append(row("UCR", 0xFFFA29, u, "serial port: " + (f"{8 - (u >> 5 & 3)} data bits, " + ("no parity, " if not u & 4 else "even parity, " if u & 2 else "odd parity, ") +
                   ("synchronous", "1 stop bit", "1.5 stop bits", "2 stop bits")[u >> 3 & 3] if u else "not set up")))
    return out


def watches(first, last=None, size=None):
    """Hatari's conditions for "something is written there": [(condition, what a stop there means)]. Hatari sees a value that changes.
    A sound register: when it is selected, and when the data register changes while it is selected."""
    m = [re.fullmatch(r"[Rr](\d+)", str(x).strip()) if x is not None else None for x in (first, last)]
    if m[0]:
        a, b = int(m[0][1]), int((m[1] or m[0])[1])
        if not 0 <= a <= b <= 15:
            raise ValueError("the sound chip has the registers R0 to R15")
        out = []
        for n in range(a, b + 1):
            chosen = f"(${SELECT:x}).b"
            out.append((f"{chosen} ! {chosen} && {chosen} = {n}", f"R{n} of the sound chip is selected: what is written to $FF8802 next goes into it"))
            # in this order: Hatari compares with the value it saw when it last came to this part
            out.append((f"(${DATA:x}).b ! (${DATA:x}).b && {chosen} = {n}", f"R{n} of the sound chip is written"))
        return out
    n = size or (last - first + 1 if last is not None else 2 if 0xFF8240 <= first < 0xFF8260 and not first & 1 else 1 if first >= 0xFF8000 or first & 1 else 4)
    if not 0 < n <= 4:
        raise ValueError("a range of 1 to 4 bytes")
    whole = n in (1, 2, 4) and (n == 1 or not first & 1)
    parts = [(first, n)] if whole else [(first + i, 1) for i in range(n)]
    out = []
    for a, k in parts:
        v = f"(${a:x}).{ {1: 'b', 2: 'w', 4: 'l'}[k] }"
        out.append((f"{v} ! {v}", f"${a:06X} {'is written' if a >= 0xFF8000 else 'has changed'}"))
    return out


def chips(debug):
    """debug: runs a command of Hatari's debugger and returns its answer"""
    d = {}
    for m in re.finditer(r"^([0-9A-F]{8}): ((?:[0-9a-f]{2} )+)", debug("m $ff8200 16") + "\n" + debug("m $ff8240 34"), re.M):
        for i, b in enumerate(m[2].split()):
            d[int(m[1], 16) + i] = int(b, 16)
    return [{"name": "Video", "does": "picture and colours", "registers": video(d, debug("info video"))},
            {"name": "YM2149", "does": "sound, and two ports", "registers": sound(debug("info ym"))},
            {"name": "MFP", "does": "interrupts, timers, serial port", "registers": mfp(debug("info mfp"))}]
