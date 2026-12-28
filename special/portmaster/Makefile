# Special solution: Atari STs in the LAN through a Livingston PortMaster (SLIP), see README.md.
# Separate from the kit: it uses the kit's compiler, STinG and SLIP.STX and changes nothing in it.
#   cp config.mk.example config.mk   your addresses (edit it)
#   make commands     the PortMaster's settings for your addresses, to type in at its Command> prompt
#   make client       the Quest of the Four client for your server -> build/QUEST.TOS
#   make disk         720 KB floppy with STinG, its settings and QUEST.TOS -> build/PMQUEST.ST
#   make run          Hatari boots that floppy, its serial port on TTY= (a cable to the PortMaster)
#   make shot [SECONDS=60] [KEYS='77 77']   the same without a window -> build/shot.png
# Values can also be given on the command line: make disk ST_IP=192.168.1.202 NAME=ATARI2

-include config.mk
KIT     := $(abspath ../..)
QUEST   ?= $(KIT)/../quest-of-the-four
PORT    ?= 6540
NAME    ?= ATARIST
PM_PORT ?= s1
TTY     ?= /dev/ttyUSB0
SECONDS ?= 60
KEYS    ?=
# the most ComOS allows for SLIP; the TCP segment size is 40 less
MTU     := 1006
MSS     := 966
# what a server may send before the ST answers: one segment. With more, the server often gives up waiting
# for the slow line and sends the Quest map twice (measured 2026-12-28, README.md)
RCV_WND ?= 966
B       := $(abspath build)
IMAGE   ?= $(B)/PMQUEST.ST

.PHONY: all commands client disk run shot clean config
all: disk

config:
	@[ -n '$(ST_IP)' ] && [ -n '$(SERVER)' ] && [ -n '$(NAMESERVER)' ] || { \
	  echo 'your addresses are missing: cp config.mk.example config.mk, then edit config.mk'; exit 1; }

commands: config
	@printf '%s\n' 'set $(PM_PORT) network hardwired' 'set $(PM_PORT) protocol slip' \
	  'set $(PM_PORT) destination $(ST_IP) 255.255.255.255' 'set $(PM_PORT) mtu $(MTU)' \
	  'set $(PM_PORT) speed 19200' 'set $(PM_PORT) xon/xoff off' 'set $(PM_PORT) compression off' \
	  'set $(PM_PORT) routing off' 'save all' 'reset $(PM_PORT)'

# built by the Quest repo's own Makefile, but into build/quest here (OBJ=)
client: config
	@[ -f '$(QUEST)/clients/atarist/Makefile' ] || { echo 'Quest of the Four is missing: clone it next to the kit, or QUEST=path'; exit 1; }
	@mkdir -p $(B)/quest
	$(MAKE) --no-print-directory -C $(QUEST)/clients/atarist NET=sting DEV=$(KIT) OBJ=$(B)/quest \
	  SERVER=$(SERVER) PORT=$(PORT) NAME=$(NAME)
	cp $(B)/quest/QUEST.TOS $(B)/QUEST.TOS

$(KIT)/build/SLIP.STX: $(KIT)/sting/slip.c
	$(MAKE) --no-print-directory -C $(KIT) build/SLIP.STX

disk: client $(KIT)/build/SLIP.STX
	@[ -f $(KIT)/opt/sting/STING.PRG ] || { echo 'STinG is missing: tools/setup-linux.sh sting in the kit'; exit 1; }
	@command -v mformat >/dev/null || { echo 'mtools are missing: sudo apt install mtools'; exit 1; }
	@rm -rf $(B)/a && mkdir -p $(B)/a/AUTO $(B)/a/STING
	@cp $(KIT)/opt/sting/STING.PRG $(B)/a/AUTO/
	@printf 'A:\\STING\\\r\n' > $(B)/a/AUTO/STING.INF
	@cp $(addprefix $(KIT)/opt/sting/,TCP.STX UDP.STX RESOLVE.STX) $(KIT)/build/SLIP.STX $(B)/a/STING/
	@sed -e 's/^SLIP_IP .*/SLIP_IP     = $(ST_IP)/' -e 's/^SLIP_MTU .*/SLIP_MTU    = $(MTU)/' \
	  -e 's/^MSS .*/MSS         = $(MSS)/' -e 's/^RCV_WND .*/RCV_WND     = $(RCV_WND)/' \
	  -e 's/^NAMESERVER .*/NAMESERVER  = $(NAMESERVER)/' -e '/^TEST_/d' \
	  -e 's/^#  STNGTEST.TOS/#  (no test settings on this disk)/' \
	  -e "s/^#  DNS: .*/#  DNS: the LAN's server/" \
	  -e 's/^# to tools.slipbridge.c\./# to a PortMaster./' \
	  -e 's/$$/\r/' $(KIT)/sting/DEFAULT.CFG > $(B)/a/STING/DEFAULT.CFG
	@sed 's/$$/\r/' $(KIT)/sting/ROUTE.TAB > $(B)/a/STING/ROUTE.TAB
	@cp $(B)/QUEST.TOS $(KIT)/opt/sting/PING.PRG $(KIT)/opt/sting/PING.RSC $(B)/a/
	@rm -f '$(IMAGE)' && mformat -C -f 720 -v PMQUEST -i '$(IMAGE)' :: && \
	  mcopy -s -i '$(IMAGE)' $(B)/a/AUTO $(B)/a/STING $(B)/a/QUEST.TOS $(B)/a/PING.PRG $(B)/a/PING.RSC ::
	@echo "disk image: $(IMAGE) (ST $(ST_IP), server $(SERVER):$(PORT))"

# Hatari with the floppy in A: and no hard disk; ttyrelay.py connects its serial port (@LINE@) with TTY=
OPTS  = --harddrive none --disk-a $(IMAGE) --rs232-in @LINE@ --rs232-out @LINE@ --joystick 1
RELAY = python3 ttyrelay.py $(TTY)
run: disk
	@mkdir -p $(KIT)/build/hatari/home
	HOME=$(KIT)/build/hatari/home XDG_CONFIG_HOME=$(KIT)/build/hatari/home/.config \
	  HATARI_EXTRA='$(OPTS)' $(RELAY) sh -c 'hatari $$($(KIT)/tools/hatari-opts.sh) --auto "A:\\QUEST.TOS"'

shot: disk
	HATARI_EXTRA='$(OPTS)' $(RELAY) $(KIT)/tools/stshot.sh 'A:\QUEST.TOS' $(SECONDS) $(B)/shot.png "$(KEYS)"

clean:
	rm -rf build
