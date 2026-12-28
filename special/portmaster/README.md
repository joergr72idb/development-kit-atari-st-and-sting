# Special solution: Atari STs in the LAN through a Livingston PortMaster

A **special solution** for people who own a terminal server from the 1990s. The kit itself does not need it and
does not change with it: the normal way is still the bridge program on the PC (see the kit's
[README](../../README.md#sting) and [`docs/sting.md`](../../docs/sting.md)). Everything for the PortMaster is in this folder.

A PortMaster has up to 30 serial ports on one side and Ethernet on the other, with SLIP built in. Real STs plug
straight into the LAN, with no program on a PC in between, and reach any TCP/IP server there, for example
[Quest of the Four](https://github.com/joergr72idb/quest-of-the-four).

```
 Atari ST (STinG + SLIP.STX)            PortMaster                        LAN
 RS-232, 19200 8N1, no handshake  ====  port s1 (SLIP)  ---  Ethernet  ---  Quest server
 192.168.1.201                          answers for .201                    192.168.1.10:6540
 Atari ST #2                      ====  port s2 (.202)
```

**Status (2026-12-28):** works with a PortMaster PM-2e (ComOS 3.7.2c4, 20 serial ports) and the ST **in Hatari**,
booting the floppy image below, over a USB-serial adapter and a null-modem cable: the Quest client joins, draws the
map and plays, with 1 MB and with 512 KB of memory. **Not tried yet: a real ST**, and more than one ST at a time.

## Quick start

```sh
cp config.mk.example config.mk     # then edit config.mk: your addresses (it stays out of git)
make commands                      # the PortMaster's settings for your addresses
make disk                          # build/PMQUEST.ST: 720 KB floppy with STinG + the Quest client
```

Needed: the kit's compiler and STinG (`tools/setup-linux.sh`, `tools/setup-linux.sh sting`), `mtools`, and a
checkout of quest-of-the-four next to the kit (or `QUEST=path`).

`config.mk` holds the ST's address (`ST_IP`), the Quest server (`SERVER`, `PORT`), the player's name (`NAME`), the DNS
server (`NAMESERVER`), the PortMaster's port (`PM_PORT`) and, for Hatari only, the PC's serial adapter (`TTY`).
`ST_IP` must be free in your LAN and outside the router's DHCP range.

## 1. The PortMaster

Log in as `!root`, over telnet or on the console port s0 (9600 8N1). `make commands` prints these lines with your
addresses; type them in at the `Command>` prompt:

```
set s1 network hardwired
set s1 protocol slip
set s1 destination 192.168.1.201 255.255.255.255
set s1 mtu 1006
set s1 speed 19200
set s1 xon/xoff off
set s1 compression off
set s1 routing off
save all
reset s1
```

- **`mtu 1006`** is the most ComOS allows for SLIP. The ST must use the same value.
- **`xon/xoff off`**: SLIP data contains those two byte values, the PortMaster must not take them for itself.
- **`compression off`**: the kit's SLIP.STX does plain SLIP, without Van Jacobson header compression.
- **`reset s1`** makes the new values active. The port no longer offers a login prompt then.
- `show s1` must say `Netwrk`, `19200` and `Flow Control: None`; after the first packet `Status: ESTABLISHED`.
- The PortMaster answers ARP requests for the ST's address (proxy ARP): the LAN needs no extra route.

Back to a login port at 9600 baud: `set s1 login`, `set s1 speed 9600`, `set s1 xon/xoff on`, `save all`, `reset s1`
(not tried; `set s1 login`: manual p. 6-6).

## 2. The floppy

`make disk` builds the Quest client for your server (with the Quest repo's own Makefile, `NET=sting`, but into
`build/quest` here) and writes `build/PMQUEST.ST`:

| On the disk | |
|---|---|
| `AUTO\STING.PRG`, `STING.INF` | STinG 1.26, starts by itself, looks for its files in `A:\STING\` |
| `STING\*.STX` | TCP, UDP, RESOLVE and the kit's serial driver SLIP.STX |
| `STING\DEFAULT.CFG` | your settings, see below |
| `STING\ROUTE.TAB` | one default route: everything over the serial port |
| `QUEST.TOS` | the Quest client, with the server's address built in |
| `PING.PRG` | STinG's ping |

Different from the kit's own `DEFAULT.CFG`:

| Setting | Bridge on the PC (the kit) | PortMaster |
|---|---|---|
| `SLIP_IP` | 10.0.2.15 | `ST_IP` |
| `NAMESERVER` | 10.0.2.3 | `NAMESERVER` |
| `SLIP_MTU` | 1500 | 1006 |
| `MSS` | 1460 | 966 (MTU - 40) |
| `RCV_WND` | 8000 | 966 (1 segment) |

Why the small window: with 8000 the server sends the whole map (4 KB) at once, the slow line needs more than
2 seconds for it, and the server often sends it again because no answer came in time. Measured when joining:

| `RCV_WND` | Runs | Bytes sent twice |
|---|---|---|
| 8000 | 4 | 243 to 4580 |
| 1932 | 4 | 0, 0, 3864, 4530 |
| 966 | 5 | 0 to 966 |

Joining takes about 5 seconds with each of them. For larger downloads from a distant server a bigger window may be
faster: `make disk RCV_WND=8000`.

**One disk per ST:** each ST needs its own port, address and name, for example
`make disk ST_IP=192.168.1.202 NAME=ATARI2 IMAGE=build/ST2.ST` and
`make commands PM_PORT=s2 ST_IP=192.168.1.202`.

STinG is freeware, "for use and distribution, but not as Public Domain". The image is built on your computer and is
not in git.

## 3. Try it in Hatari

With a USB-serial adapter and a null-modem cable from the PC to the PortMaster's port:

```sh
python3 server/quest_server.py                     # in quest-of-the-four; a firewall must let port 6540 in
make run                                           # here: Hatari boots the floppy, QUEST.TOS starts by itself
make shot SECONDS=46 KEYS='wait 40000ms; key RIGHT'   # the same without a window -> build/shot.png
```

`ttyrelay.py` sits between Hatari and the adapter: with the adapter given to Hatari directly, the emulated ST crawls
while it reads the floppy. A real ST needs no relay.

## 4. A real ST (not tried yet)

1. Write `build/PMQUEST.ST` to a 720 KB (double-sided, DD) disk, or use the image in a Gotek or another floppy
   emulator. The ST needs a double-sided drive: the first 520 STs came with a single-sided one.
2. Connect the ST's serial port (25-pin plug) to the PortMaster's port with a null-modem cable.
3. Start the Quest server, switch the ST on with the disk in drive A: STinG loads, then the desktop appears.
4. First `PING.PRG` to the PortMaster's own address, then `QUEST.TOS`. Low resolution, colour monitor.

Tested: an Iomega 3.5" USB floppy drive (Linux reports it as "CITIZEN X1DE-USB") wrote the 720 KB disk under Linux, and a
real Atari ST could read it. STinG and Quest have not yet been confirmed on a real ST.

To watch: lost bytes at 19200 baud (step 5 in [`docs/sting.md`](../../docs/sting.md)), and STinG with the original TOS (tested
with EmuTOS only).

## Things to know

- **Reconnecting after a reset.** STinG starts with the same local TCP port after every boot. If the ST is reset and
  calls the same server again within a minute, the server may still hold the old connection and the new one fails:
  wait a minute, or change `TCP_PORT` in `STING\DEFAULT.CFG`.
- **Speed.** 19200 baud are about 1.9 KB per second: a small ping takes 0.1 s, joining Quest about 5 s.
- **Security.** ComOS is from the 1990s and telnet sends the password in clear text. Keep the PortMaster in the LAN,
  never reachable from the internet, and use a password that you use nowhere else.
- **RIP.** The PortMaster broadcasts and listens for routes on the Ethernet by default. A home LAN does not need that.
- **Other computers** can use it too if they speak SLIP with a TCP/IP stack of their own. The kits for the other
  machines talk to a FujiNet instead.

## Sources

Livingston, *Configuration Guide for PortMaster Products* (December 1995), p. 6-8: MTU; *Command Line
Administrator's Guide* (November 1996), chapter 6: the port commands. Both are on archive.org.
