#!/usr/bin/env python3
"""Tests build/slipbridge without Hatari or root: this script plays the ST on the other end of the
bridge's pseudo terminal and speaks SLIP with hand-made IP packets.

    python3 tools/slip_test.py [--bridge build/slipbridge] [-v]

Checks: ping 10.0.2.2 (the bridge itself), UDP and TCP to a test server on this PC's 127.0.0.1
(reached as 10.0.2.2), a TCP connection from this PC into the "ST" through --fwd, and (not
counted as a failure when there is no internet) a DNS question to 10.0.2.3.
"""
import argparse, os, random, select, socket, struct, subprocess, sys, termios, threading, time, tty

ST, GW, DNS = "10.0.2.15", "10.0.2.2", "10.0.2.3"
END, ESC, ESC_END, ESC_ESC = 0xC0, 0xDB, 0xDC, 0xDD


def csum(data):
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def ip_packet(proto, src, dst, payload, ident=[1]):
    ident[0] += 1
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), ident[0], 0, 64, proto, 0,
                    socket.inet_aton(src), socket.inet_aton(dst))
    return h[:10] + struct.pack("!H", csum(h)) + h[12:] + payload


def l4_csum(proto, src, dst, seg):
    pseudo = socket.inet_aton(src) + socket.inet_aton(dst) + struct.pack("!BBH", 0, proto, len(seg))
    return csum(pseudo + seg)


def udp(src, sport, dst, dport, data):
    seg = struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data
    c = l4_csum(17, src, dst, seg) or 0xFFFF
    return ip_packet(17, src, dst, seg[:6] + struct.pack("!H", c) + seg[8:])


def tcp(src, sport, dst, dport, seq, ack, flags, data=b"", mss=False):
    opts = struct.pack("!BBH", 2, 4, 1400) if mss else b""
    off = (20 + len(opts)) // 4
    seg = struct.pack("!HHIIBBHHH", sport, dport, seq, ack, off << 4, flags, 8192, 0, 0) + opts + data
    c = l4_csum(6, src, dst, seg)
    return ip_packet(6, src, dst, seg[:16] + struct.pack("!H", c) + seg[18:])


FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16


class Line:
    """The ST's end of the serial line: SLIP in and out."""
    def __init__(self, path, verbose):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        self.buf, self.esc, self.verbose = bytearray(), False, verbose
        self.queue = []

    def send(self, pkt):
        out = bytearray([END])
        for b in pkt:
            out += bytes([ESC, ESC_END]) if b == END else bytes([ESC, ESC_ESC]) if b == ESC else bytes([b])
        out.append(END)
        os.write(self.fd, out)

    def recv(self, timeout=3.0):
        end = time.time() + timeout
        while not self.queue:
            left = end - time.time()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                return None
            for b in os.read(self.fd, 4096):
                if b == END:
                    if self.buf:
                        self.queue.append(bytes(self.buf))
                    self.buf = bytearray()
                elif b == ESC:
                    self.esc = True
                else:
                    if self.esc:
                        b = END if b == ESC_END else ESC if b == ESC_ESC else b
                        self.esc = False
                    self.buf.append(b)
        return self.queue.pop(0)

    def wait_for(self, match, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            p = self.recv(end - time.time())
            if p is None:
                break
            if csum(p[:(p[0] & 15) * 4]) != 0:
                raise AssertionError("IP header checksum wrong in a packet from the bridge")
            if match(p):
                return p
        return None


def payload(p):
    return p[(p[0] & 15) * 4:]


def tcp_fields(p):
    t = payload(p)
    sport, dport, seq, ack, off, flags = struct.unpack("!HHIIBB", t[:14])
    return sport, dport, seq, ack, flags, t[(off >> 4) * 4:]


def test_ping(line):
    line.send(icmp_echo())
    p = line.wait_for(lambda p: p[9] == 1 and payload(p)[0] == 0)
    return p is not None and payload(p)[8:] == b"PING FROM THE ST"


def icmp_echo():
    body = struct.pack("!BBHHH", 8, 0, 0, 0x5354, 1) + b"PING FROM THE ST"
    return ip_packet(1, ST, GW, body[:2] + struct.pack("!H", csum(body)) + body[4:])


def test_udp(line):
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]

    def echo():
        data, addr = srv.recvfrom(2048)
        srv.sendto(data.upper(), addr)
    threading.Thread(target=echo, daemon=True).start()
    line.send(udp(ST, 4000, GW, port, b"hello over slip"))
    p = line.wait_for(lambda p: p[9] == 17 and struct.unpack("!H", payload(p)[2:4])[0] == 4000)
    srv.close()
    return p is not None and payload(p)[8:] == b"HELLO OVER SLIP"


def test_dns(line):
    q = struct.pack("!HHHHHH", 0x5354, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(x)]) + x.encode() for x in "example.org".split(".")) + b"\0"
    q += struct.pack("!HH", 1, 1)
    line.send(udp(ST, 4001, DNS, 53, q))
    p = line.wait_for(lambda p: p[9] == 17 and struct.unpack("!H", payload(p)[2:4])[0] == 4001, 6)
    if p is None:
        return None
    r = payload(p)[8:]
    return struct.unpack("!H", r[6:8])[0] > 0       # answers in the reply


def test_tcp_out(line):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    got = []

    def echo():
        c, _ = srv.accept()
        data = c.recv(1024)
        got.append(data)
        c.sendall(b"ECHO: " + data)
        c.close()
    threading.Thread(target=echo, daemon=True).start()

    sp, seq = 4100, random.randrange(1 << 31)
    line.send(tcp(ST, sp, GW, port, seq, 0, SYN, mss=True))
    p = line.wait_for(lambda p: p[9] == 6 and tcp_fields(p)[1] == sp and tcp_fields(p)[4] & SYN)
    if p is None:
        return False
    _, _, rseq, rack, _, _ = tcp_fields(p)
    seq += 1
    ack = rseq + 1
    line.send(tcp(ST, sp, GW, port, seq, ack, ACK))
    msg = b"GET / HTTP/1.0 from the ST"
    line.send(tcp(ST, sp, GW, port, seq, ack, PSH | ACK, msg))
    seq += len(msg)
    data = b""
    end = time.time() + 5
    while time.time() < end and not data.endswith(msg):
        p = line.wait_for(lambda p: p[9] == 6 and tcp_fields(p)[1] == sp, end - time.time())
        if p is None:
            break
        _, _, s, _, fl, d = tcp_fields(p)
        if d:
            data += d
            ack = s + len(d)
            line.send(tcp(ST, sp, GW, port, seq, ack, ACK))
    line.send(tcp(ST, sp, GW, port, seq, ack, FIN | ACK))
    srv.close()
    return got == [msg] and data == b"ECHO: " + msg


def test_tcp_in(line, fwd_port):
    """This PC connects to 127.0.0.1:fwd_port; the bridge forwards it to the ST's port 23."""
    result = {}

    def client():
        try:
            c = socket.create_connection(("127.0.0.1", fwd_port), timeout=5)
            c.sendall(b"hello ST")
            result["reply"] = c.recv(1024)
            c.close()
        except OSError as e:
            result["error"] = e
    threading.Thread(target=client, daemon=True).start()

    p = line.wait_for(lambda p: p[9] == 6 and tcp_fields(p)[1] == 23 and tcp_fields(p)[4] & SYN)
    if p is None:
        return False
    src = socket.inet_ntoa(p[12:16])
    sport, _, rseq, _, _, _ = tcp_fields(p)
    seq, ack = 77000, rseq + 1
    line.send(tcp(ST, 23, src, sport, seq, ack, SYN | ACK, mss=True))
    seq += 1
    data = b""
    end = time.time() + 5
    while time.time() < end and data != b"hello ST":
        p = line.wait_for(lambda p: p[9] == 6 and tcp_fields(p)[0] == sport, end - time.time())
        if p is None:
            break
        _, _, s, _, _, d = tcp_fields(p)
        if d:
            data += d
            ack = s + len(d)
    reply = b"ST says hi"
    line.send(tcp(ST, 23, src, sport, seq, ack, PSH | ACK, reply))
    time.sleep(1)
    line.send(tcp(ST, 23, src, sport, seq + len(reply), ack, FIN | ACK))
    return data == b"hello ST" and result.get("reply") == reply


def main():
    ap = argparse.ArgumentParser()
    kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--bridge", default=os.path.join(kit, "build", "slipbridge"))
    ap.add_argument("-v", action="store_true", help="show the bridge's packet log")
    a = ap.parse_args()

    link = os.path.join(kit, "build", "slip-test.tty")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    fwd_port = s.getsockname()[1]
    s.close()
    cmd = [a.bridge, "--pty", link, "--fwd", "tcp:%d:23" % fwd_port] + (["-v"] if a.v else [])
    bridge = subprocess.Popen(cmd, stderr=None if a.v else subprocess.DEVNULL)
    try:
        for _ in range(50):
            if os.path.exists(link):
                break
            time.sleep(0.1)
        line = Line(link, a.v)
        results = [("ping 10.0.2.2", test_ping(line)),
                   ("UDP to this PC", test_udp(line)),
                   ("TCP to this PC", test_tcp_out(line)),
                   ("TCP from this PC into the ST (--fwd)", test_tcp_in(line, fwd_port)),
                   ("DNS via 10.0.2.3 (needs internet)", test_dns(line))]
    finally:
        bridge.terminate()
        bridge.wait()
    fails = 0
    for name, ok in results:
        print("%-40s %s" % (name, "PASS" if ok else "skipped (no answer)" if ok is None else "FAIL"))
        fails += ok is False
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
