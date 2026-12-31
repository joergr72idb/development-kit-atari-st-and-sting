#!/usr/bin/env python3
"""st_mcp.py - an MCP server (stdio, Python standard library only) for the Atari ST in Hatari.

An AI agent (Claude Code: the kit's .mcp.json) drives the emulated ST and debugs a program in it:
console text and screenshots, keys, registers, memory, disassembly, breakpoints, stepping,
symbols. It talks to tools/st_ctl.py (make mcp), which runs Hatari with its debugger on pipes and
the command FIFO; st_ctl.py has to be running first.

Addresses: $FC0000, 0xFC0000, 16515072, a symbol (main, after load_symbols or from the program)
or a Hatari expression such as "a7+4" or "TEXT+$110".
"""
import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time

import st_chips

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(KIT, "build", "hatari", "mcp")
SOCK = os.path.join(DIR, "ctl.sock")
PROTO = "2025-06-18"

# ST scan codes (EmuTOS UK keyboard). Hatari's 'keypress <c>' handles letters and digits itself
# (upper case with Shift); the other characters are sent as scan code, with Shift where needed.
KEYS = {"esc": 1, "escape": 1, "backspace": 14, "tab": 15, "return": 28, "enter": 28, "space": 57,
        "capslock": 58, "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64, "f7": 65,
        "f8": 66, "f9": 67, "f10": 68, "home": 71, "clrhome": 71, "up": 72, "left": 75,
        "right": 77, "down": 80, "insert": 82, "delete": 83, "del": 83, "undo": 97, "help": 98,
        "kpenter": 114}
MODS = {"shift": 42, "rshift": 54, "ctrl": 29, "control": 29, "alt": 56, "alternate": 56}
PLAIN = {"-": 12, "=": 13, "[": 26, "]": 27, ";": 39, "'": 40, "`": 41, "#": 43, ",": 51,
         ".": 52, "/": 53, "\\": 96, " ": 57, "\n": 28, "\r": 28, "\t": 15}
SHIFTED = {"!": 2, '"': 3, "£": 4, "$": 5, "%": 6, "^": 7, "&": 8, "*": 9, "(": 10, ")": 11,
           "_": 12, "+": 13, "{": 26, "}": 27, ":": 39, "@": 40, "~": 43, "<": 51, ">": 52,
           "?": 53, "|": 96}


class Error(Exception):
    pass


def code(n):
    """a scan code for 'keypress': one digit would be taken as that character"""
    return f"{n:02d}"


def addr_expr(a):
    """an address in Hatari's syntax"""
    a = str(a).strip()
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", a):
        return "$" + a[2:]
    if re.fullmatch(r"[0-9a-fA-F]+[hH]", a):
        return "$" + a[:-1]
    if re.fullmatch(r"[$#%]?[0-9A-Za-z_.]+", a) or a.startswith('"'):
        return a                        # a number, symbol or register
    return f'"{a}"'                     # an expression: Hatari evaluates it in quotes


class Vt52:
    """enough of the ST's VT-52 console to rebuild the text screen from --conout output"""

    def __init__(self, cols, rows=25):
        self.cols, self.rows = cols, rows
        self.clear()

    def clear(self):
        self.s = [[" "] * self.cols for _ in range(self.rows)]
        self.x = self.y = 0
        self.saved = (0, 0)

    def scroll(self):
        self.s.pop(0)
        self.s.append([" "] * self.cols)

    def feed(self, text):
        i = 0
        while i < len(text):
            c = text[i]
            i += 1
            if c == "\x1b" and i < len(text):
                e = text[i]
                i += 1
                if e == "Y" and i + 1 < len(text):
                    self.y = min(max(ord(text[i]) - 32, 0), self.rows - 1)
                    self.x = min(max(ord(text[i + 1]) - 32, 0), self.cols - 1)
                    i += 2
                elif e in "bc":
                    i += 1                      # colours: one argument
                elif e == "E":
                    self.clear()
                elif e == "H":
                    self.x = self.y = 0
                elif e == "A":
                    self.y = max(self.y - 1, 0)
                elif e == "B":
                    self.y = min(self.y + 1, self.rows - 1)
                elif e == "C":
                    self.x = min(self.x + 1, self.cols - 1)
                elif e == "D":
                    self.x = max(self.x - 1, 0)
                elif e == "I":
                    if self.y:
                        self.y -= 1
                    else:
                        self.s.insert(0, [" "] * self.cols)
                        self.s.pop()
                elif e == "J":
                    self.s[self.y][self.x:] = [" "] * (self.cols - self.x)
                    for r in range(self.y + 1, self.rows):
                        self.s[r] = [" "] * self.cols
                elif e == "K":
                    self.s[self.y][self.x:] = [" "] * (self.cols - self.x)
                elif e == "d":
                    for r in range(self.y):
                        self.s[r] = [" "] * self.cols
                    self.s[self.y][:self.x + 1] = [" "] * (self.x + 1)
                elif e == "l":
                    self.s[self.y] = [" "] * self.cols
                    self.x = 0
                elif e == "o":
                    self.s[self.y][:self.x + 1] = [" "] * (self.x + 1)
                elif e == "L":
                    self.s.insert(self.y, [" "] * self.cols)
                    self.s.pop()
                    self.x = 0
                elif e == "M":
                    self.s.pop(self.y)
                    self.s.append([" "] * self.cols)
                    self.x = 0
                elif e == "j":
                    self.saved = (self.x, self.y)
                elif e == "k":
                    self.x, self.y = self.saved
                continue                         # p q e f v w: no effect on the text
            if c == "\r":
                self.x = 0
            elif c == "\n":
                if i < 2 or text[i - 2] != "\r":       # Hatari writes ESC Y as a line break and blanks up to the column; the row is lost
                    self.x = 0
                if self.y == self.rows - 1:
                    self.scroll()
                else:
                    self.y += 1
            elif c == "\b":
                self.x = max(self.x - 1, 0)
            elif c == "\x07":
                pass
            elif c >= " ":
                if self.x >= self.cols:
                    self.x = 0
                    if self.y == self.rows - 1:
                        self.scroll()
                    else:
                        self.y += 1
                self.s[self.y][self.x] = c
                self.x += 1

    def text(self):
        lines = ["".join(r).rstrip() for r in self.s]
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines)


class Session:
    def __init__(self):
        self.sock = None
        self.f = None
        self.syms = []                  # (address, name), code symbols, sorted
        self.sym_file = None
        self.watched = {}               # a watch as Hatari shows it, without spaces: what a stop there means

    # ---- st_ctl.py -------------------------------------------------------------------------

    def ctl(self, **req):
        for attempt in (0, 1):
            if self.f is None:
                if not os.path.exists(SOCK):
                    raise Error("Hatari is not running for MCP: start it with 'make mcp' in the kit "
                                f"({KIT})")
                self.sock = socket.socket(socket.AF_UNIX)
                self.sock.connect(SOCK)
                self.f = self.sock.makefile("rw", encoding="latin1")
            try:
                self.f.write(json.dumps(req) + "\n")
                self.f.flush()
                line = self.f.readline()
                if not line:
                    raise OSError("closed")
                ans = json.loads(line)
                if not ans.get("ok"):
                    raise Error(ans.get("error", "failed"))
                return ans
            except OSError:
                self.f = None
                if attempt or req.get("op") == "quit":
                    raise Error("the connection to st_ctl.py is gone (Hatari ended?)")

    def debug(self, cmd, timeout=10):
        return self.ctl(op="debug", cmd=cmd, timeout=timeout)["out"]

    def need_running(self):
        if self.ctl(op="status")["state"] != "running":
            raise Error("the ST is stopped at a breakpoint: 'continue' first")

    def fifo(self, cmd):
        self.ctl(op="fifo", cmd=cmd)

    # ---- symbols -----------------------------------------------------------------------------

    def label(self, a):
        best = None
        for v, n in self.syms:
            if v > a:
                break
            best = (v, n)
        if best and a - best[0] < 0x4000:
            return best[1] + (f"+${a - best[0]:x}" if a != best[0] else "")
        return ""

    @staticmethod
    def plain(condition):
        return re.sub(r"\s", "", condition).lower()

    def stop_report(self, st):
        out = {"state": st["state"]}
        if st["state"] == "stopped":
            pc = int(st["pc"], 16)
            out["pc"] = f"${pc:06X}"
            if self.label(pc):
                out["at"] = self.label(pc)
            lines = [l for l in st.get("stop", "").splitlines() if re.match(r"[0-9A-Fa-f]{8} ", l)]
            if lines:
                out["instruction"] = lines[-1]
            hit = [self.plain(c) for c in re.findall(r"condition\(s\) matched \d+ times\.\s*\n\s*(.+)", st.get("stop", ""))]
            texts = [text for w, text in self.watched.items() if w in hit]
            if texts:                       # both of a sound register's: selected and written by one instruction
                by = re.findall(r"^([0-9a-f]{8}) ", self.debug("history 1"), re.M)      # what ran last; t_breakpoint switched it on
                out["watch"] = f"{texts[-1]}, by the instruction " + (f"at ${int(by[-1], 16):06X}" if by else f"before ${pc:06X}")
        return out

    # ---- tools -------------------------------------------------------------------------------

    def t_status(self):
        st = self.ctl(op="status")
        out = self.stop_report(st)
        out["breakpoints"] = self.debug("b")
        out["symbols"] = self.sym_file
        return json.dumps(out, indent=1)

    def resolution(self):
        m = re.search(r"0000044C: ([0-9a-f]{2})", self.debug("m $44c 1"))
        return int(m.group(1), 16) if m else 0

    def t_screen_text(self):
        res = self.resolution()
        v = Vt52(40 if res == 0 else 80)
        v.feed(self.ctl(op="console")["text"])
        text = v.text()
        return (text or "(no console text)") + ("\n\n(the console of TOS programs, rebuilt from their "
                                                 "VT-52 output; GEM windows and graphics only in a screenshot)")

    def t_console_log(self, clear=False, tail=2000):
        t = self.ctl(op="console", clear=clear)["text"]
        t = re.sub(r"\x1b(Y..|[bc].|.)", "", t, flags=re.S).replace("\r", "")
        t = re.sub(r"\n{3,}", "\n\n", t)
        return t[-tail:] or "(empty)"

    def t_screenshot(self, path=None):
        p = self.ctl(op="screenshot")["path"]
        if path:
            path = os.path.abspath(path)
            shutil.move(p, path)
            p = path
        with open(p, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return [{"type": "image", "data": data, "mimeType": "image/png"},
                {"type": "text", "text": f"saved as {p}"}]

    def key_cmds(self, key):
        """the FIFO commands for one key, e.g. 'a', 'A', 'return', 'ctrl+c', 'shift+f1', '57'"""
        parts = key.split("+") if len(key) > 1 and key != "++" else [key]
        if key.endswith("++"):
            parts = key[:-2].split("+") + ["+"]
        mods, k = [p.lower() for p in parts[:-1]], parts[-1]
        for m in mods:
            if m not in MODS:
                raise Error(f"unknown modifier {m!r} (shift, ctrl, alt)")
        down = [MODS[m] for m in mods]
        if k.lower() in KEYS and len(k) > 1:
            press = code(KEYS[k.lower()])
        elif re.fullmatch(r"\d{2,3}", k):
            press = k                                   # a scan code
        elif len(k) == 1 and (k.isalnum() and k.isascii()):
            press = k
        elif k in PLAIN:
            press = code(PLAIN[k])
        elif k in SHIFTED:
            press = code(SHIFTED[k])
            down.append(42)
        else:
            raise Error(f"unknown key {k!r}")
        return ([f"hatari-event keydown {code(m)}" for m in down] + [f"hatari-event keypress {press}"] +
                [f"hatari-event keyup {code(m)}" for m in reversed(down)])

    def send_keys(self, cmds_list):
        self.need_running()
        for cmds in cmds_list:
            for c in cmds:
                self.fifo(c)
                time.sleep(0.04)
            time.sleep(0.1)

    def t_press_key(self, key):
        self.send_keys([self.key_cmds(key)])
        return f"pressed {key}"

    def t_type_text(self, text):
        self.send_keys([self.key_cmds(c) for c in text])
        return f"typed {len(text)} characters"

    def t_wait(self, ms=1000):
        time.sleep(max(0, min(ms, 60000)) / 1000)
        return json.dumps(self.stop_report(self.ctl(op="status")))

    def t_registers(self):
        out = self.debug("r")
        regs = {k: v for k, v in re.findall(r"\b([DA][0-7]|USP|ISP|SSP|SR)[ =]+([0-9A-Fa-f]{4,8})\b", out)}
        m = re.search(r"^([0-9A-Fa-f]{8}) ", out, re.M)
        if m:
            pc = int(m.group(1), 16)
            regs["PC"] = f"{pc:08X}"
            if self.label(pc):
                regs["at"] = self.label(pc)
        regs["text"] = out
        return json.dumps(regs, indent=1)

    def t_read_memory(self, addr, length=64):
        length = max(1, min(int(length), 65536))
        if length <= 4096:
            return self.debug(f"m {addr_expr(addr)} {length}")
        a, tmp = self.address(addr) & 0xFFFFFF, self.scratch("memory.bin")
        self.debug(f"savebin {tmp} ${a:x} {length}")             # Hatari's own list of so much takes much longer
        try:
            with open(os.path.join(KIT, tmp), "rb") as f:
                d = f.read()
            os.unlink(os.path.join(KIT, tmp))
        except OSError:
            d = b""
        if len(d) != length:
            raise Error(f"${a:X}: not {length} bytes of memory there")
        return "\n".join(f"{a + i:08X}: {d[i:i + 16].hex(' '):<47}   " + "".join(chr(b) if 32 <= b < 127 else "." for b in d[i:i + 16])
                         for i in range(0, length, 16))

    # ---- freeze and restore --------------------------------------------------------------------
    # Hatari's debugger saves and loads its state, with three habits: it asks before it overwrites a file (nobody answers), its
    # load drops the breakpoints, and it takes effect when the ST runs on: one instruction is executed before the debugger can
    # stop it again. For that one the frozen ST gets a jump to its real pc, with the interrupts off; restore takes both back.
    # The file: a line of JSON (what the jump covers, the console's text), Hatari's state, its checksum.
    WHOLE = b"RETROWORKBENCH-ST-STATE 1\n"
    JUMP = 0x10000                      # any RAM from $800 on (below, a bus error in user mode): what is there comes back

    @staticmethod
    def scratch(name):
        """a file for the debugger, relative to the kit (Hatari's folder): its commands take no blanks"""
        path = os.path.join("build", "hatari", "mcp", name)
        if os.path.exists(os.path.join(KIT, path)):
            os.unlink(os.path.join(KIT, path))
        return path

    def state_file(self, path):
        path = os.path.abspath(os.path.expanduser(str(path))) if path else os.path.join(DIR, "freeze.ststate")
        if not os.path.isdir(os.path.dirname(path)):
            raise Error(f"the folder {os.path.dirname(path)} does not exist")
        if os.path.isdir(path):
            raise Error(f"{path} is a folder")
        return path

    def standing(self, do):
        """do() while the ST stands still; it runs on afterwards if it did before"""
        ran = self.ctl(op="status")["state"] == "running"
        if ran and self.ctl(op="pause")["state"] != "stopped":
            raise Error("the ST did not stop")
        try:
            do()
        finally:
            if ran:
                self.ctl(op="resume", cmd="c", wait=0)
        return self.stop_report(self.ctl(op="status"))

    def poke(self, a, data):
        self.debug(f"w ${a:x} " + " ".join(f"${b:02x}" for b in data))

    def peek(self, a, n):
        got = re.findall(r"^[0-9A-Fa-f]{8}: ((?:[0-9a-f]{2} ?)+)", self.debug(f"m ${a:x} {n}"), re.M)
        return bytes.fromhex("".join(got))[:n]

    def t_freeze(self, path=None):
        path, tmp = self.state_file(path), self.scratch("save.sav")
        head = {"console": self.ctl(op="console")["text"]}

        def save():
            text = self.debug("r")
            regs = json.loads(self.t_registers())
            if re.search(r"\bSTP=1", text):                 # in a STOP: the one instruction only waits on
                self.debug(f"statesave {tmp}", timeout=20)
                return
            pc, sr, old = int(regs["PC"], 16), int(regs["SR"], 16), self.peek(self.JUMP, 6)
            head.update(pc=pc, sr=sr, old=old.hex())
            try:
                self.poke(self.JUMP, b"\x4e\xf9" + pc.to_bytes(4, "big"))
                self.debug(f"r sr=${sr | 0x700:x}")
                self.debug(f"r pc=${self.JUMP:x}")
                self.debug(f"statesave {tmp}", timeout=20)
            finally:
                self.back(pc, sr, old)
        st = self.standing(save)
        try:
            with open(os.path.join(KIT, tmp), "rb") as f:
                d = f.read()
            os.unlink(os.path.join(KIT, tmp))
        except OSError:
            d = b""
        if len(d) < 10000:
            raise Error("Hatari could not save its state")
        d = self.WHOLE + json.dumps(head).encode() + b"\n" + d
        with open(path + ".tmp", "wb") as f:
            f.write(d + hashlib.sha256(d).digest())
        os.replace(path + ".tmp", path)
        return json.dumps(dict(st, saved=path, bytes=os.path.getsize(path)))

    def back(self, pc, sr, old):
        """takes the jump back: the memory, the interrupts, the pc"""
        self.poke(self.JUMP, old)
        self.debug(f"r sr=${sr:x}")
        self.debug(f"r pc=${pc:x}")

    def t_restore(self, path=None):
        path, tmp = self.state_file(path), self.scratch("load.sav")
        try:
            with open(path, "rb") as f:
                d = f.read()
        except OSError:
            raise Error(f"{path} is no file: freeze first")
        if not d.startswith(self.WHOLE) or hashlib.sha256(d[:-32]).digest() != d[-32:]:
            raise Error(f"{path} is no whole state file of this kit's ST")
        line, state = d[len(self.WHOLE):-32].split(b"\n", 1)
        head = json.loads(line)
        with open(os.path.join(KIT, tmp), "wb") as f:
            f.write(state)

        def load():
            breaks = re.findall(r"^\s*\d+:\s*(\S.*?)\s*$", self.debug("b"), re.M)
            self.debug("b all")
            self.debug(f"stateload {tmp}", timeout=20)
            self.ctl(op="resume", cmd="c 1", wait=5)
            if self.ctl(op="status")["state"] != "stopped":
                raise Error("Hatari did not take the state")
            if "pc" in head:
                if self.address("pc") != head["pc"]:
                    raise Error(f"Hatari did not take the state: the ST stands at ${self.address('pc'):X}, not at ${head['pc']:X}")
                self.back(head["pc"], head["sr"], bytes.fromhex(head["old"]))
            for b in breaks:
                self.debug("b " + b)
        try:
            st = self.standing(load)
        finally:
            os.unlink(os.path.join(KIT, tmp))
        self.ctl(op="console", set=head["console"])
        return json.dumps(dict(st, restored=path))

    def t_write_memory(self, addr, data):
        bs = bytes.fromhex(data.replace(" ", ""))
        if not bs:
            raise Error("no bytes")
        out = self.debug(f"w {addr_expr(addr)} " + " ".join(f"${b:02x}" for b in bs))
        return out or f"{len(bs)} bytes written"

    def t_disassemble(self, addr="pc", count=12):
        count = max(1, min(int(count), 200))
        a = addr_expr(addr).strip('"')
        out = self.debug(f'd "{a}"-"{a}+{count * 10}"')
        lines, n = [], 0
        for l in out.splitlines():
            lines.append(l)
            if re.match(r"[0-9A-F]{8} ", l):
                n += 1
                if n == count:
                    break
        return "\n".join(lines)

    def address(self, a):
        """an address as a number; what is no plain number, Hatari evaluates"""
        a = str(a).strip()
        for pattern, base in ((r"(?:\$|0[xX])([0-9a-fA-F]+)", 16), (r"#?([0-9]+)", 10)):
            m = re.fullmatch(pattern, a)
            if m:
                return int(m[1], base)
        m = re.search(r"\$([0-9a-fA-F]+)", self.debug("e " + addr_expr(a).strip('"')))
        if not m:
            raise Error(f"unknown address {a!r}")
        return int(m[1], 16)

    def watch_exprs(self, watch, size):
        """Hatari's conditions for a value in memory that changes (the same value on both sides of "!"). Without a size 4 bytes, an
        int of GCC, at an odd address and in the chips 1, a colour 2. Hatari takes no reads, and no symbols in ( )."""
        m = re.match(r"\s*(?:(read|write|access)\s*:)?\s*(.+?)\s*$", str(watch), re.I)
        if not m or (m[1] or "write").lower() != "write":
            raise Error("the ST stops only when a value in memory changes, not when it is read: watch write:ADDR")
        n = int(size) if size is not None else None
        if n not in (None, 1, 2, 4):
            raise Error("size: 1, 2 or 4 bytes, at an odd address only 1")
        ends = re.fullmatch(r"(\S+?)-(\$[0-9A-Fa-f]+|[Rr]\d+)", m[2])
        ends = [ends[1], ends[2]] if ends else [m[2], None]
        if not re.fullmatch(r"[Rr]\d+", ends[0]):
            ends = [e and self.address(e) & 0xFFFFFF for e in ends]
            if n and n > 1 and ends[0] & 1:
                raise Error("size: 1, 2 or 4 bytes, at an odd address only 1")
        try:
            return st_chips.watches(*ends, n)
        except ValueError as e:
            raise Error(str(e))

    def t_breakpoint(self, action="list", addr=None, condition=None, once=False, index=None, watch=None, size=None):
        if action == "list":
            return self.debug("b")
        if action == "clear":
            return self.debug("b all") or "no breakpoints"
        if action == "remove":
            if index is None:
                raise Error("remove needs index (from list)")
            return self.debug(f"b {int(index)}")
        if action == "add":
            conds, watched = [], [("", "")]
            if addr is not None:
                conds.append(f"pc = {addr_expr(addr)}")
            if watch is not None:
                watched = self.watch_exprs(watch, size)
                self.debug("history cpu")
            if condition:
                conds.append(condition)
            if not conds and watch is None:
                raise Error("add needs addr, watch and/or condition")
            # several: while the ST runs, the first could stop it, and the others would wait in the FIFO until the next continue
            hold = len(watched) > 1 and self.ctl(op="status")["state"] == "running" and self.ctl(op="pause")["state"] == "stopped"
            out = "\n".join(self.debug("b " + " && ".join([c for c in [w] if c] + conds) + (" :once" if once else "")) for w, _ in watched)
            self.watched.update({self.plain(w): text for w, text in watched if text})
            out += "\n\n" + self.debug("b")
            if hold:
                self.ctl(op="resume", cmd="c", wait=0)
            return out
        raise Error("action: add, remove, clear or list")

    def t_wait_for_stop(self, timeout_ms=5000):
        st = self.ctl(op="wait_stop", timeout=max(0, min(int(timeout_ms), 120000)))
        return json.dumps(self.stop_report(st), indent=1)

    def t_continue(self):
        return json.dumps(self.stop_report(self.ctl(op="resume", cmd="c", wait=0.3)))

    def t_pause(self):
        return json.dumps(self.stop_report(self.ctl(op="pause")), indent=1)

    def t_step(self, count=1, over=False):
        if over:
            st = None
            for _ in range(max(1, min(int(count), 100))):
                st = self.ctl(op="resume", cmd="n", wait=5)
                if st["state"] != "stopped":
                    break
        else:
            st = self.ctl(op="resume", cmd=f"c {max(1, min(int(count), 100000))}", wait=5)
        return json.dumps(self.stop_report(st), indent=1)

    def t_load_symbols(self, path):
        path = os.path.abspath(path)
        if not os.path.exists(path):
            raise Error(f"no {path}")
        if not path.lower().endswith(".sym"):
            out = subprocess.run(["gst2ascii", path], capture_output=True, text=True)
            if not out.stdout.strip():
                raise Error(f"gst2ascii found no symbols in {path} (stripped? use the unstripped program)")
            sym = os.path.join(DIR, os.path.splitext(os.path.basename(path))[0] + ".sym")
            with open(sym, "w") as f:
                f.write(out.stdout)
            path = sym
        text_m = re.search(r"\$([0-9a-f]+) \(hex\)", self.debug("e TEXT"))
        if not text_m or int(text_m.group(1), 16) >= 0xE00000:
            raise Error("no program of drive C is running (TEXT is not set): start it first, or use "
                        "start_program")
        text = int(text_m.group(1), 16)
        out = self.debug(f"symbols {path} TEXT")
        self.syms = []
        with open(path) as f:
            for line in f:
                p = line.split()
                if len(p) == 3 and p[1] in "TW" and re.fullmatch(r"(0x)?[0-9a-fA-F]+", p[0]):
                    self.syms.append((int(p[0], 16) + text, p[2]))
        self.syms.sort()
        self.sym_file = path
        return f"TEXT = ${text:06X}\n" + out

    def t_start_program(self, symbols=None, break_at="main", timeout_ms=20000):
        """warm reset: the --auto program of make mcp starts again; stop at its start or break_at"""
        st = self.ctl(op="status")
        if st["state"] == "stopped":
            self.ctl(op="resume", cmd="c", wait=0.3)
        self.debug("b pc = TEXT && TEXT < $e00000 :once")
        self.ctl(op="console", clear=True)         # a reset starts a new screen
        self.fifo("hatari-shortcut warmreset")
        st = self.ctl(op="wait_stop", timeout=timeout_ms)
        if st["state"] != "stopped":
            self.debug("b all")
            raise Error("no program started (make mcp PRG=NAME.TOS starts one after each reset)")
        notes = [f"stopped at the program's first instruction ${int(st['pc'], 16):06X} (TEXT)"]
        if symbols:
            notes.append(self.t_load_symbols(symbols).splitlines()[-1])
        if break_at and break_at != "start":
            self.debug(f"b pc = {addr_expr(break_at)} :once")
            st = self.ctl(op="resume", cmd="c", wait=timeout_ms / 1000)
            if st["state"] != "stopped":
                notes.append(f"{break_at} was not reached within {timeout_ms} ms (the ST runs)")
        out = self.stop_report(st)
        out["notes"] = notes
        return json.dumps(out, indent=1)

    def t_debug(self, command):
        if re.match(r"\s*(c|cont|s|step|n|next|q|quit)\b", command):
            raise Error("use continue / step / quit for that")
        return self.debug(command, 30) or "(no output)"

    SETTABLE = [f"{b}{i}" for b in "da" for i in range(8)] + ["pc", "sr"]
    FLAGS = {"C": 0, "V": 1, "Z": 2, "N": 3, "X": 4}

    def t_set_register(self, name, value):
        n = str(name).lower()
        flag = self.FLAGS.get(n.upper())
        if flag is None and n not in self.SETTABLE:
            raise Error(f"registers: {', '.join(self.SETTABLE)}, flags: {', '.join(self.FLAGS)}")
        if self.ctl(op="status")["state"] != "stopped":
            raise Error("the ST is running: pause first (or set a breakpoint)")
        v = self.address(value)
        if flag is not None:
            if v not in (0, 1):
                raise Error("a flag is 0 or 1")
            sr = int(json.loads(self.t_registers())["SR"], 16)
            n, v = "sr", sr & ~(1 << flag) | v << flag
        elif v > (0xFFFF if n == "sr" else 0xFFFFFFFF):
            raise Error(f"{n} takes {'16' if n == 'sr' else '32'} bits")
        elif n == "pc" and v & 1:
            raise Error("pc: an instruction has an even address")
        out = self.debug(f"r {n}=${v:x}")
        got = json.loads(self.t_registers())
        if int(got[n.upper()], 16) != v:
            raise Error(f"Hatari did not take it: {out}")
        return json.dumps(got, indent=1)

    def t_chips(self):
        state = self.ctl(op="status")["state"]
        return json.dumps({"state": state, "chips": st_chips.chips(self.debug)})

    def t_reset(self, cold=False):
        self.need_running()
        self.ctl(op="console", clear=True)
        self.fifo("hatari-shortcut " + ("coldreset" if cold else "warmreset"))
        return "reset"

    def t_quit(self):
        self.ctl(op="quit")
        self.f = None
        return "Hatari is closing"


ADDR = {"type": "string", "description": "$FC0000, 0xFC0000, decimal, a symbol (main) or a Hatari expression (a7+4)"}
TOOLS = [
    ("status", "State (running or stopped at ...), breakpoints, loaded symbols.", {}),
    ("screen_text", "The text screen of TOS programs, rebuilt from their console (VT-52) output. "
     "GEM and graphics: use screenshot.", {}),
    ("console_log", "Everything TOS programs wrote to the console, as plain text (escape codes removed).",
     {"clear": {"type": "boolean", "description": "empty the log afterwards"},
      "tail": {"type": "integer", "description": "only the last N characters (2000)"}}),
    ("screenshot", "A PNG of the ST screen (with border). Only while running.",
     {"path": {"type": "string", "description": "also save it here"}}),
    ("type_text", "Type text on the ST keyboard (UK layout; \\n = Return). Only while running.",
     {"text": {"type": "string"}}, ["text"]),
    ("press_key", "Press one key: a character, a name (return space esc backspace tab delete insert "
     "home undo help up down left right f1-f10) or a scan code (2-3 digits), with modifiers "
     "shift+ ctrl+ alt+ (e.g. ctrl+c, alt+x). Only while running.",
     {"key": {"type": "string"}}, ["key"]),
    ("wait", "Let the ST run for some real time (Hatari runs at the speed of a real ST).",
     {"ms": {"type": "integer", "description": "milliseconds, up to 60000 (1000)"}}),
    ("registers", "The 68000 registers (D0-D7, A0-A7, USP/ISP, SR, PC) and the next instruction.", {}),
    ("set_register", "Set a register or a flag (0 or 1) while stopped. With pc the program goes on somewhere else, e.g. behind an "
     "instruction to leave it out once; the stack stays as it is.",
     {"name": {"type": "string", "enum": Session.SETTABLE + list(Session.FLAGS)}, "value": ADDR}, ["name", "value"]),
    ("chips", "What is in the video registers and the palette, the YM2149 and the MFP, with its meaning (JSON); the MFP timers' start "
     "values too, which an ST does not give back. Nothing is read through the bus.", {}),
    ("read_memory", "A hex dump.", {"addr": ADDR, "length": {"type": "integer", "description": "bytes (64), at most 65536"}}, ["addr"]),
    ("write_memory", "Write bytes.", {"addr": ADDR, "data": {"type": "string", "description": "hex, e.g. '4e71 4e71'"}}, ["addr", "data"]),
    ("freeze", "Save the whole ST in a file: memory, registers, chips, the picture's position. It stays running or stopped as it is. "
     "Not in it: the files on drive C.", {"path": {"type": "string", "description": "full path (default: the kit's build/hatari/mcp/freeze.ststate)"}}),
    ("restore", "Bring back what freeze saved, also in a Hatari started later. Breakpoints stay as they are now.",
     {"path": {"type": "string", "description": "the file freeze wrote"}}),
    ("disassemble", "Disassemble from an address (default the PC), with symbol names.",
     {"addr": ADDR, "count": {"type": "integer", "description": "instructions (12)"}}),
    ("breakpoint", "Add/remove/clear/list breakpoints. add: addr and/or condition in Hatari's syntax, "
     "checked at every instruction: 'd0 = 1', 'a0 > $10000', '(a0).w = $4e75', '($44c).b = 0' - "
     "memory in ( ) takes a register or number, no arithmetic; a quoted \"expression\" is evaluated "
     "once when the breakpoint is set. once = remove after the first hit. watch: write:ADDR stops after an "
     "instruction has changed the value there (size 1, 2 or 4 bytes, default 4, at an odd address and in the chips 1, a colour 2; "
     "or write:FIRST-LAST). write:R8 (R0 to R15) = a register of the sound chip: it stops when the register is selected and when it is written.",
     {"action": {"type": "string", "enum": ["add", "remove", "clear", "list"]}, "addr": ADDR,
      "condition": {"type": "string"}, "once": {"type": "boolean"}, "watch": {"type": "string", "description": "write:ADDR"},
      "size": {"type": "integer"},
      "index": {"type": "integer", "description": "for remove: the number from list"}}, ["action"]),
    ("wait_for_stop", "Wait until a breakpoint stops the ST.", {"timeout_ms": {"type": "integer"}}),
    ("continue", "Let the stopped ST run on.", {}),
    ("pause", "Stop the ST where it is.", {}),
    ("step", "Execute instructions while stopped (over = step over subroutine calls, bsr/jsr).",
     {"count": {"type": "integer"}, "over": {"type": "boolean"}}),
    ("load_symbols", "Load symbol names for the running program from drive C: an unstripped program "
     "(converted with gst2ascii) or a .sym file of gst2ascii. The kit's make writes build/NAME.sym.",
     {"path": {"type": "string"}}, ["path"]),
    ("start_program", "Restart the program that make mcp PRG=... starts (warm reset), stop at its "
     "first instruction, load symbols (optional) and run to break_at (default main; 'start' = stay "
     "at the first instruction).",
     {"symbols": {"type": "string", "description": "a .sym file or the unstripped program"},
      "break_at": {"type": "string"}, "timeout_ms": {"type": "integer"}}),
    ("debug", "Any command of Hatari's debugger (e.g. 'info gemdos', 'info basepage', 'symbols name x', "
     "'e d0+4', 'm a0 32'). See 'help'.", {"command": {"type": "string"}}, ["command"]),
    ("reset", "Warm (or cold) reset of the ST. Only while running.", {"cold": {"type": "boolean"}}),
    ("quit", "Close Hatari.", {}),
]


def tool_list():
    out = []
    for t in TOOLS:
        name, desc, props = t[0], t[1], t[2]
        schema = {"type": "object", "properties": props}
        if len(t) > 3:
            schema["required"] = t[3]
        out.append({"name": name, "description": desc, "inputSchema": schema})
    return out


def main():
    s = Session()
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        mid, method = msg.get("id"), msg.get("method")
        if mid is None:
            continue
        if method == "initialize":
            res = {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTO),
                   "capabilities": {"tools": {}},
                   "serverInfo": {"name": "atari-st", "version": "0.1"},
                   "instructions": "Atari ST in Hatari (EmuTOS, drive C = the kit's stdisk/). "
                                   "Start Hatari first: make mcp [PRG=NAME.TOS] in the kit."}
        elif method == "tools/list":
            res = {"tools": tool_list()}
        elif method == "tools/call":
            p = msg.get("params", {})
            fn = getattr(s, "t_" + p.get("name", ""), None)
            try:
                if fn is None:
                    raise Error(f"unknown tool {p.get('name')}")
                r = fn(**(p.get("arguments") or {}))
                content = r if isinstance(r, list) else [{"type": "text", "text": r}]
                res = {"content": content}
            except Error as e:
                res = {"content": [{"type": "text", "text": str(e)}], "isError": True}
            except Exception as e:      # a tool must not end the server
                res = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
        elif method == "ping":
            res = {}
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": method}}), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}), flush=True)


if __name__ == "__main__":
    main()
