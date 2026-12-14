# STinG in the kit (steps 1-3 done: STinG 1.26 runs in Hatari, 2026-12-14)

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
2. **A small bridge without root (chosen, done: `tools/slipbridge.c`, `make slip-test`):** a program that reads SLIP frames from the pty and
   passes the IP packets to **libslirp** (the user-space network stack QEMU uses: NAT, DHCP-free
   fixed addresses, DNS forwarding). No network interface, no root, works the same on macOS.
   Needs libslirp-dev (4.9.1 here; macOS: `brew install libslirp`).

With libslirp the ST would get the usual "user mode" addresses: ST 10.0.2.15, gateway 10.0.2.2,
DNS 10.0.2.3 - and reach the LAN and the internet through the PC, like a QEMU guest.

## Decisions made (STinG's original author no longer maintains it)

- **STinG 1.26** (kernel 01.26, UDP 01.46, RESOLVE 01.08) with **TCP.STX 01.41** by Christian Zietz,
  taken unpacked from TheHulk's repository at a pinned commit, checked by SHA-256 (`tools/setup-linux.sh
  sting`). Freeware ("for use and distribution, but not as Public Domain"): downloaded, not in git.
- **Not SERIAL.STX:** it needs `Bconmap` (TOS 2+, or HSModem on TOS 1). EmuTOS 192k returns 44 (= not
  supported) and the driver installs no port; on EmuTOS 256k (STE) the last binary 01.15 crashes with an
  address error while setting up its ports. 01.21 (the 1.26 release) exists only as Pure C source.
- **The kit's own SLIP.STX** (`sting/slip.c`, gcc, `-mshort`): SLIP over BIOS device 1 through the
  vectors xconstat/xconin/xcostat/xconout (0x51E-0x59E). STinG polls drivers from its 200 Hz timer
  thread (supervisor, interrupt level of the interrupted code < 4): no BIOS traps there, and sending
  never waits - a datagram that does not fit into the serial send buffer continues at the next poll.
  It replaces TOS's 256-byte serial buffers with 8 KB in / 2 KB out (Iorec, interrupts off): with
  256 bytes, full-size datagrams (the Quest server's map, 5 x 1480 bytes) were lost whenever an
  application kept STinG busy inside its API and the 200 Hz thread skipped polls.
  At load it reads SLIP_IP / SLIP_MTU / SLIP_BAUD from DEFAULT.CFG, calls Rsconf and `on_port`: no
  STNGPORT.CPX / XControl needed (EmuTOS has none). Port name "Modem 1" (as in standard ROUTE.TABs).
- **SLIP**, 19200 baud, no handshake. PPP would need PPP in the bridge and the driver.
- **DEFAULT.CFG / ROUTE.TAB** in `sting/`, written with CR LF by `make stingdisk` (STinG 1.26 skips the
  line after every setting in LF-only files - TheHulk's finding). One default route: Modem 1, 0.0.0.0.
- **Client programs**: `sting/stingapi.h` (our own, from TRANSPRT.H's layout), no C library,
  `-mshort` (STinG passes 16-bit ints) and `-ffixed-d2 -ffixed-a2` (Pure C functions may change d2/a2,
  gcc assumes they are kept). STinG's cdecl functions return pointers in d0, where gcc reads them.

## Other ways onto the network: TheHulk

[TheHulk](https://retroloft.net/projects/atari-st/thehulk) ([GitHub](https://github.com/RetroLoft/thehulk),
GPL-3, pre-release v0.1.0 in December 2026): a cartridge-port board (iCE40UP5K FPGA + ESP32-S3) for
ST/STE/TT/Falcon with WiFi, TNFS and SD drives, floppy and cartridge emulation. Its network side
installs **STinG 1.26** with its own driver `CART_NET.STX` (plus Christian Zietz's TCP.STX). Not
FujiNet, not in Hatari. For the kit this means: programs written against the STinG API run over the
serial line (Hatari, real ST) and over TheHulk alike - only the driver under STinG differs.

## Steps

1. Hatari's serial port over a pty: works (also used by the Quest of the Four ST client, with its own
   protocol and `tools/st_bridge.py` in that repo - not STinG, it stays as it is).
2. The SLIP bridge with libslirp: done, `make slip-test` (ping, UDP, TCP both ways, DNS).
3. **STinG in Hatari: done** (2026-12-14). `make sting-test`: EmuTOS 192k boots STinG 1.26 + SLIP.STX,
   STNGTEST.TOS resolves example.org through 10.0.2.3 and exchanges a line with `tools/sting_echo.py`
   over TCP. PASS in three runs in a row.
4. A sample program: STNGTEST.TOS is the first one (DNS + TCP client). The Quest of the Four ST
   client also runs over STinG (`make NET=sting` in that repo, 2026-12-14). Next: something useful, e.g. a
   small telnet or HTTP client, and UDP.
5. Real ST: the same drive C over a USB-serial cable (`slipbridge --tty`). Not tested yet. On a real ST
   at 19200 baud, check that no bytes are lost (the ST's 256-byte serial receive buffer, polled every
   few milliseconds by STinG).
