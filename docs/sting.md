# STinG in the kit - plan (step 2, not started)

STinG is the TCP/IP stack for TOS. Its usual link is a serial line: SLIP or PPP over the ST's
RS-232 port (MFP) to a computer or modem that routes into the network.

## The emulated serial line

```
 Hatari (ST + EmuTOS + STinG)                     this computer
 --rs232-in/--rs232-out  <->  pseudo terminal  <->  SLIP/PPP partner  <->  network
```

Hatari connects the ST's RS-232 port to files or devices (`--rs232-in`, `--rs232-out`). A pseudo
terminal (pty) pair turns that into a "serial cable" on the PC.

The partner on the PC side, two ways:

1. **slattach / pppd** - the classic way. Needs root (a network interface `sl0`/`ppp0` and routing),
   so it would be a step the user does by hand, like the firewall.
2. **A small bridge without root (preferred):** a program that reads SLIP frames from the pty and
   passes the IP packets to **libslirp** (the user-space network stack QEMU uses: NAT, DHCP-free
   fixed addresses, DNS forwarding). No network interface, no root, works the same on macOS.
   libslirp0 is installed here (4.9.1); the headers (libslirp-dev) can be fetched without root
   (`apt download` + extract) or built from source.

With libslirp the ST would get the usual "user mode" addresses: ST 10.0.2.15, gateway 10.0.2.2,
DNS 10.0.2.3 - and reach the LAN and the internet through the PC, like a QEMU guest.

## Open questions (for STinG's author)

- Which STinG version and which modules should the kit use (e.g. SERIAL.STX, TCP.STX, UDP.STX,
  RESOLVE.STX)? Where is the reference download?
- May STinG be put on the kit's test disk, or should the setup script download it?
- SLIP or PPP - which works best with STinG over the MFP port, and at which speed (19200 / 38400 with
  a hardware handshake)? Is there a known-good DEFAULT.CFG / ROUTE.TAB for a SLIP link?
- Is there a test tool or a small client (e.g. a ping or a telnet) to check the link first?
- Programming: the STinG client API (the TPL "transport layer" calls via the cookie `STiK`) - is
  there a current header (TRANSPRT.H) we may include?

## Other ways onto the network: TheHulk

[TheHulk](https://retroloft.net/projects/atari-st/thehulk) ([GitHub](https://github.com/RetroLoft/thehulk),
GPL-3, pre-release v0.1.0 in December 2026): a cartridge-port board (iCE40UP5K FPGA + ESP32-S3) for
ST/STE/TT/Falcon with WiFi, TNFS and SD drives, floppy and cartridge emulation. Its network side
installs **STinG 1.26** with its own driver `CART_NET.STX` (plus Christian Zietz's TCP.STX). Not
FujiNet, not in Hatari. For the kit this means: programs written against the STinG API run over the
serial line (Hatari, real ST) and over TheHulk alike - only the driver under STinG differs.

## Steps

1. Hatari: RS-232 to a pty, check bytes both ways with a terminal program on the ST.
2. The SLIP bridge with libslirp (small C program, `tools/`), test with a Linux SLIP client first.
3. STinG in Hatari: ping 10.0.2.2, then a TCP connection to a server on the PC.
4. A sample program for the kit (TCP client in C with the STinG API).
5. Real ST: the same STinG setup over a USB-serial cable to the PC running the bridge.
