#!/usr/bin/env python3
"""TCP server for STNGTEST.TOS: answers each line from the ST.

    python3 tools/sting_echo.py [--port 7777] [--once]

Listens on 127.0.0.1 only: the ST reaches it as 10.0.2.2 through the SLIP bridge.
Prints what arrived; with --once it exits after the first connection (exit 0 = the ST's line came).
"""
import argparse, socket, sys

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=7777)
ap.add_argument("--once", action="store_true")
a = ap.parse_args()

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", a.port))
srv.listen(1)
print("sting_echo: waiting on 127.0.0.1:%d" % a.port, flush=True)
while True:
    c, addr = srv.accept()
    c.settimeout(20)
    data = b""
    try:
        while not data.endswith(b"\n"):
            d = c.recv(256)
            if not d:
                break
            data += d
        print("sting_echo: from the ST: %r" % data, flush=True)
        c.sendall(b"HELLO ATARI, THIS IS THE PC\r\n")
    except OSError as e:
        print("sting_echo: %s" % e, flush=True)
    c.close()
    if a.once:
        sys.exit(0 if data.startswith(b"HELLO FROM STING") else 1)
