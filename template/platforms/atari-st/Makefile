# @NAME@ - Atari ST (GCC m68k-atari-mintelf), made with `make new` of development-kit-atari-st-and-sting.
#
#   make           build/NAME.TOS (@NAME@ in capitals, at most 8 characters): the C files in
#                  ../../core/ together with platform.c
#   make run       the kit's Hatari with the program (on its drive C)
#   make shot      a run without a window in the kit: build/shot.png + build/shot.txt
#                  (SHOT_MS=12000, KEYS='wait 8000ms; type AB; key RETURN')
#   make disk      @NAME@.st, a 720 KB floppy with the program (the kit's make disk)
#   make program   prints the program's path (for tools)
#   make clean
#
# The kit is looked for in ../../devkits/ and next to the project folder; or make DEV=/path/to/kit.

KIT     := development-kit-atari-st-and-sting
NAME    := @NAME@
TOP     := $(abspath ../..)
DEV     ?= $(firstword $(wildcard $(TOP)/devkits/$(KIT) $(abspath $(TOP)/../$(KIT))))
ifeq ($(DEV),)
$(error the Atari ST kit $(KIT) is neither in $(TOP)/devkits/ nor next to $(TOP): make DEV=/path/to/kit)
endif
CC      := $(DEV)/opt/cross/bin/m68k-atari-mintelf-gcc
OBJDUMP := $(DEV)/opt/cross/bin/m68k-atari-mintelf-objdump
STRIP   := $(DEV)/opt/cross/bin/m68k-atari-mintelf-strip
NM      := $(DEV)/opt/cross/bin/m68k-atari-mintelf-nm
SHOT_MS ?= 12000
KEYS    ?=

# the network, when a C file in core/ includes rp_net.h
include ../../core/rp_net.mk
ifneq ($(NETWORK),)
NET     := $(DEV)/lib/fujinet/network_sting.c $(DEV)/lib/fujinet/stcall.S
NETINC  := -I$(DEV)/lib/fujinet -DRP_NET -DRP_NET_SHUTDOWN
endif
CORE    := $(wildcard ../../core/*.c)
HDRS    := $(wildcard ../../core/*.h) platform.h build/network
PROG    := build/$(shell printf %s '$(NAME)' | tr a-z A-Z | cut -c1-8).TOS
# -g: which C line is where, for the Retro Workbench's inspector (stripped off again: the program is the same without it)
CFLAGS  := -O2 -g -Wall -m68000 -I. -I../../core $(NETINC)

.PHONY: all run shot disk program clean
.DELETE_ON_ERROR:
all: $(PROG)

$(PROG): $(CORE) platform.c $(HDRS)
	mkdir -p build
	$(CC) $(CFLAGS) -Wl,-Map,build/$(NAME).map -o $@ $(CORE) platform.c $(NET)
	# every C name, static ones too, before they are stripped: for the Retro Workbench's inspector
	$(NM) $@ | awk '$$2 ~ /^[TtDdBb]$$/ && $$3 ~ /^[A-Za-z_][A-Za-z0-9_]*$$/ { print "al " $$1 " ._" $$3 }' > build/$(NAME).lbl
	@python3 -I $(DEV)/tools/clines.py gcc build/$(NAME).lines $(OBJDUMP) $@ $(CORE) platform.c || true
	$(STRIP) $@

ifneq ($(NETWORK),)
# with the network: STinG on drive C and the kit's SLIP bridge on the ST's serial port
DISK    := build/disk
LINE    := $(CURDIR)/build/st-serial
STNET   := STDISK=$(CURDIR)/$(DISK) HATARI_EXTRA="--rs232-in $(LINE) --rs232-out $(LINE)"
SECONDS ?= $(shell echo $$(( ($(SHOT_MS) + 999) / 1000 )))
netdisk: $(PROG)
	$(MAKE) -C $(DEV) --no-print-directory stingdisk slip > /dev/null
	mkdir -p $(DISK) && cp -r $(DEV)/build/stingdisk/. $(DISK)/ && cp $(PROG) $(DISK)/
.PHONY: netdisk

run: netdisk
	@$(DEV)/build/slipbridge --pty $(LINE) > build/bridge.log 2>&1 & bridge=$$!; sleep 1; \
	 export $(STNET) HATARI_SOUND="--sound 44100" HOME=$(DEV)/build/hatari/home XDG_CONFIG_HOME=$(DEV)/build/hatari/home/.config; \
	 hatari $$($(DEV)/tools/hatari-opts.sh) --auto 'C:\$(notdir $(PROG))'; kill $$bridge

shot: netdisk
	@$(DEV)/build/slipbridge --pty $(LINE) -v > build/bridge.log 2>&1 & bridge=$$!; sleep 1; \
	 $(STNET) $(DEV)/tools/stshot.sh $(notdir $(PROG)) $(SECONDS) $(CURDIR)/build/shot.png "$(KEYS)"; kill $$bridge
else
run: $(PROG)
	HATARI_SOUND="--sound 44100" $(MAKE) -C $(DEV) run PROGRAM=$(CURDIR)/$(PROG)

shot: $(PROG)
	$(MAKE) -C $(DEV) shot PROGRAM=$(CURDIR)/$(PROG) SHOT_MS=$(SHOT_MS) KEYS='$(KEYS)'
	mkdir -p build && cp $(DEV)/build/shot.png $(DEV)/build/shot.txt build/
endif

disk: $(PROG)
	$(MAKE) -C $(DEV) disk PROGRAM=$(CURDIR)/$(PROG) IMAGE=$(CURDIR)/$(NAME).st

program:
	@echo $(CURDIR)/$(PROG)

clean:
	rm -rf build $(NAME).st
