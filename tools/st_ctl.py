#!/usr/bin/env python3
"""st_ctl.py [--hidden] [PRG] - Hatari with a control socket, for tools/st_mcp.py (make mcp).

Starts Hatari (the kit's options, tools/hatari-opts.sh) with its stdin/stdout/stderr as pipes and
offers build/hatari/mcp/ctl.sock (a UNIX socket, owner-only, one client at a time). No Hatari patch:

- Hatari's debugger answers on stderr. While the ST runs, its commands go through the command
  FIFO (hatari-debug CMD); an 'e <marker>' behind each one marks the end of the answer. When a
  breakpoint has stopped the ST, the debugger reads its commands from stdin and prints a '> '
  prompt on stdout once it is ready for the next one.
- --conout 2: what TOS programs write to the console (VT-52) comes on stdout: the console text.
- Keys and screenshots: the FIFO (hatari-event, hatari-shortcut) - only while the ST runs.

Requests and answers are one line of JSON each:
  {"op": "status"}                       state running|stopped, pc (when stopped), breakpoints
  {"op": "debug", "cmd": "r"}            a debugger command; answer "out"
  {"op": "resume", "cmd": "c", "wait": ms}   c / c N / s / n: continue or step; stopped again?
  {"op": "pause"}                        stop where the CPU is (a breakpoint that hits once)
  {"op": "wait_stop", "timeout": ms}     until a breakpoint stops the ST
  {"op": "fifo", "cmd": "hatari-event keypress 28"}   a FIFO command (only while running)
  {"op": "screenshot"}                   PNG, answer "path"
  {"op": "console", "clear": false}      the console text so far; "set": another one, for a restored ST
  {"op": "quit"}
When the client goes, its breakpoints are removed and a stopped ST runs on.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(KIT, "build", "hatari", "mcp")
SOCK = os.path.join(DIR, "ctl.sock")
FIFO = os.path.join(DIR, "fifo")
SHOTS = os.path.join(DIR, "shots")
MARK = 0x5EA1000                        # 'e $5EA1001' answers '... $5ea1001 (hex)'
CONSOLE_MAX = 64 * 1024


class Hatari:
    def __init__(self, hidden, prg):
        os.makedirs(SHOTS, exist_ok=True)
        for f in os.listdir(SHOTS):
            os.unlink(os.path.join(SHOTS, f))
        if os.path.exists(FIFO):
            os.unlink(FIFO)
        home = os.path.join(KIT, "build", "hatari", "home")
        os.makedirs(home, exist_ok=True)
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"))
        if hidden:
            env.update(SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy")
            if sys.platform == "darwin":   # SDL3 would give the window OpenGL, offscreen has none
                env["SDL_VIDEO_EXTERNAL_CONTEXT"] = "1"
        opts = subprocess.check_output([os.path.join(KIT, "tools", "hatari-opts.sh")], text=True).split()
        cmd = ["hatari"] + opts + ["--cmd-fifo", FIFO, "--screenshot-dir", SHOTS, "--conout", "2",
                                   "--log-file", os.path.join(DIR, "hatari.log")]
        if prg and prg != "-":
            cmd += ["--auto", "C:\\" + prg]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env, cwd=KIT)
        self.cv = threading.Condition()
        self.out = ""                   # stdout since the last resume (console text and prompts)
        self.err = ""                   # stderr since the last request (debugger answers)
        self.console = ""
        self.stopped = False
        self.where = ""                 # the 'CPU=$...' line of the last stop
        self.stop_text = ""             # what the debugger said when it stopped
        self.echo = ""                  # the debugger echoes a command that resumes: not console text
        threading.Thread(target=self.reader, args=(self.p.stdout, "out"), daemon=True).start()
        threading.Thread(target=self.reader, args=(self.p.stderr, "err"), daemon=True).start()
        for _ in range(100):
            if os.path.exists(FIFO):
                break
            time.sleep(0.1)

    def reader(self, f, which):
        while True:
            d = os.read(f.fileno(), 4096)
            with self.cv:
                if not d:
                    self.cv.notify_all()
                    return
                t = d.decode("latin1")
                if which == "out":
                    if self.echo:
                        n = len(os.path.commonprefix([t, self.echo]))
                        t, self.echo = t[n:], self.echo[n:]
                    self.out += t
                    if not self.stopped:
                        self.console = (self.console + t)[-CONSOLE_MAX:]
                else:
                    self.err += t
                self.check_stop()
                self.cv.notify_all()

    def check_stop(self):
        """stopped: the debugger's prompt on stdout, after it reported a stop on stderr"""
        if self.stopped or not self.out.endswith("> "):
            return
        m = re.findall(r"^CPU=\$[0-9a-f]+.*$", self.err, re.M)
        if m:
            self.stopped = True
            self.where = m[-1]
            self.stop_text = self.err.strip("\n")[-2000:]
            self.console = self.console[:-2] if self.console.endswith("> ") else self.console

    def alive(self):
        return self.p.poll() is None

    def wait(self, cond, timeout):
        end = time.time() + timeout
        with self.cv:
            while not cond():
                left = end - time.time()
                if left <= 0 or not self.alive():
                    return cond()
                self.cv.wait(min(left, 0.2))
            return True

    def fifo(self, line):
        with open(FIFO, "w") as f:
            f.write(line + "\n")

    def pc(self):
        m = re.match(r"CPU=\$([0-9a-f]+)", self.where)
        return int(m.group(1), 16) if m else None

    # ---- the debugger ----------------------------------------------------------------------

    def debug(self, cmd, timeout=10):
        """one debugger command that does not resume the CPU; its answer"""
        cmd = cmd.replace("\n", " ").strip()
        with self.cv:
            self.err = ""
            self.out = "" if self.stopped else self.out
        if self.stopped:
            self.p.stdin.write((cmd + "\n").encode("latin1"))
            self.p.stdin.flush()
            self.wait(lambda: self.out.endswith("> ") and len(self.out) > len(cmd), timeout)
            time.sleep(0.03)            # stderr may come a moment after the prompt
            with self.cv:
                return self.err.strip("\n")
        # Hatari drops a second command that arrives right behind the first: the mark goes out when the
        # command's echo is back, and again if it was dropped. A new number each time, so that a
        # late mark never ends the next answer.
        self.marks = (getattr(self, "marks", 0) + 1) % 1000
        mark = f"{MARK + self.marks:x}"
        end = time.time() + timeout
        self.fifo("hatari-debug " + cmd)
        self.wait(lambda: "> " + cmd in self.err or self.stopped, min(timeout, 2))
        while time.time() < end and self.alive() and not self.stopped:
            self.fifo(f"hatari-debug e ${mark}")
            if self.wait(lambda: f"${mark} (hex)" in self.err or self.stopped, 0.3):
                break
        with self.cv:
            text = self.err
        i = text.find(f"> e ${mark}")
        text = text[:i] if i >= 0 else text
        return re.sub(r"^> .*\n", "", text, flags=re.M).strip("\n")   # the echoed command

    def resume(self, cmd, wait):
        """c, c N, s, n: the ST runs; stopped again within wait seconds?"""
        if not self.stopped:
            return {"ok": False, "error": "the ST is running"}
        with self.cv:
            self.err = ""
            self.out = ""
            self.stopped = False
            self.where = ""
            self.echo = cmd + "\n"
        self.p.stdin.write((cmd + "\n").encode("latin1"))
        self.p.stdin.flush()
        self.wait(lambda: self.stopped, wait)
        return self.state()

    def pause(self, timeout=5):
        if self.stopped:
            return self.state()
        with self.cv:
            self.err = ""
        self.fifo("hatari-debug b pc > 0 :once")
        self.wait(lambda: self.stopped, timeout)
        return self.state()

    def state(self):
        with self.cv:
            s = {"ok": True, "state": "stopped" if self.stopped else "running"}
            if self.stopped:
                s["pc"] = f"{self.pc():06X}"
                s["stop"] = self.stop_text
        return s

    def screenshot(self):
        if self.stopped:
            return {"ok": False, "error": "the ST is stopped: continue first"}
        before = set(os.listdir(SHOTS))
        self.fifo("hatari-shortcut screenshot")
        for _ in range(50):
            new = [f for f in os.listdir(SHOTS) if f not in before]
            if new:
                path = os.path.join(SHOTS, sorted(new)[-1])
                time.sleep(0.1)         # written completely
                return {"ok": True, "path": path}
            time.sleep(0.05)
        return {"ok": False, "error": "no screenshot"}

    def cleanup(self):
        """the client is gone: no breakpoints left behind, the ST runs on"""
        if not self.alive():
            return
        self.debug("b all")
        if self.stopped:
            self.resume("c", 0.3)

    def quit(self):
        if self.stopped:
            self.p.stdin.write(b"q\n")
            self.p.stdin.flush()
        else:
            self.fifo("hatari-shortcut quit")
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()


def handle(h, req):
    op = req.get("op")
    if op == "status":
        return h.state()
    if op == "debug":
        s = h.state()
        s["out"] = h.debug(req["cmd"], req.get("timeout", 10))
        return s
    if op == "resume":
        return h.resume(req.get("cmd", "c"), req.get("wait", 0.3))
    if op == "pause":
        return h.pause()
    if op == "wait_stop":
        h.wait(lambda: h.stopped, req.get("timeout", 5000) / 1000)
        return h.state()
    if op == "fifo":
        if h.stopped:
            return {"ok": False, "error": "the ST is stopped: continue first"}
        h.fifo(req["cmd"])
        return {"ok": True}
    if op == "screenshot":
        return h.screenshot()
    if op == "console":
        with h.cv:
            text = h.console
            if req.get("clear"):
                h.console = ""
            if "set" in req:            # a restored ST: the text that was on its screen
                h.console = str(req["set"])[-CONSOLE_MAX:]
        return {"ok": True, "text": text}
    if op == "quit":
        h.quit()
        return {"ok": True}
    return {"ok": False, "error": f"unknown op {op!r}"}


def main():
    args = sys.argv[1:]
    hidden = "--hidden" in args
    args = [a for a in args if a != "--hidden"]
    os.makedirs(DIR, exist_ok=True)
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    srv = socket.socket(socket.AF_UNIX)
    old = os.umask(0o177)
    srv.bind(SOCK)
    os.umask(old)
    os.chmod(SOCK, 0o600)
    srv.listen(1)
    srv.settimeout(0.5)
    h = Hatari(hidden, args[0] if args else "")
    print(f"Hatari runs (pid {h.p.pid}); control socket {SOCK}", flush=True)
    try:
        while h.alive():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            f = conn.makefile("rw", encoding="latin1")
            try:
                for line in f:
                    try:
                        ans = handle(h, json.loads(line))
                    except Exception as e:      # a bad request must not end the session
                        ans = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    f.write(json.dumps(ans) + "\n")
                    f.flush()
                    if not h.alive():
                        break
            except (OSError, ValueError):
                pass
            conn.close()
            h.cleanup()
    except KeyboardInterrupt:
        h.quit()
    finally:
        srv.close()
        if os.path.exists(SOCK):
            os.unlink(SOCK)
    print("Hatari has ended", flush=True)


if __name__ == "__main__":
    main()
