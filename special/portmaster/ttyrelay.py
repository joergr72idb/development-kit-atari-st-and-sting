#!/usr/bin/env python3
"""Relay between Hatari and a real serial port (make run / make shot).

    python3 ttyrelay.py /dev/ttyUSB0 COMMAND [ARG ...]

Runs COMMAND with a pseudo terminal for Hatari's --rs232-in/--rs232-out: the word @LINE@ in the
environment variable HATARI_EXTRA becomes its name. The bytes go to and from the real port at 19200
8N1 without handshake, until COMMAND ends. Why not give Hatari the port itself? It reads the port's
signal lines all the time while a floppy is being accessed; with a USB adapter each read takes so
long that the emulated ST crawls (2026-12-28). A real ST needs no relay.
"""
import os, select, subprocess, sys, termios, tty

if len(sys.argv) < 3:
    sys.exit("usage: ttyrelay.py PORT COMMAND [ARG ...]")
try:
    dev = os.open(sys.argv[1], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)     # does not wait for a carrier
except OSError as e:
    sys.exit("ttyrelay: %s" % e)
tty.setraw(dev)
a = termios.tcgetattr(dev)
a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
a[4] = a[5] = termios.B19200
termios.tcsetattr(dev, termios.TCSAFLUSH, a)

master, slave = os.openpty()                    # the slave stays open here: Hatari may open it late
tty.setraw(slave)
os.set_blocking(master, False)
env = dict(os.environ)
env["HATARI_EXTRA"] = env.get("HATARI_EXTRA", "").replace("@LINE@", os.ttyname(slave))
child = subprocess.Popen(sys.argv[2:], env=env)

waiting = {dev: b"", master: b""}               # bytes for each side
other = {dev: master, master: dev}
while child.poll() is None:
    readable, writable, _ = select.select([f for f in waiting if len(waiting[other[f]]) < 4096],
                                          [f for f in waiting if waiting[f]], [], 0.2)
    for f in readable:
        data = os.read(f, 4096)
        if not data:
            child.terminate()
            sys.exit("ttyrelay: the serial port is gone")
        waiting[other[f]] += data
    for f in writable:
        try:
            waiting[f] = waiting[f][os.write(f, waiting[f]):]
        except BlockingIOError:
            pass
sys.exit(child.returncode)
