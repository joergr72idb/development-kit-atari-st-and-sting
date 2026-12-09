# Development kit for the Atari ST (and STinG): cross compiler + Hatari with EmuTOS.
#   tools/setup-linux.sh          build the toolchain into opt/ (once)
#   make                          the samples -> build/*.TOS, copied to stdisk/ (= drive C in Hatari)
#   make run [PRG=HELLO.TOS]      Hatari in a window; PRG starts by itself after boot (- = desktop)
#   make shot [PRG=..] [SECONDS=8] [KEYS='57']   headless: screenshot after SECONDS -> build/shot.png
#   make LIBC=cmini               the same with libcmini: ~10 KB programs instead of ~100 KB
#   make mcp [PRG=..] [MCP_HIDDEN=1]   Hatari for an AI agent (tools/st_mcp.py, .mcp.json): keys,
#                                 screen, memory, breakpoints; MCP_HIDDEN=1: no window
#   make ver                      compiler and emulator versions
# A program of your own: see README ("Your own program").

K       := $(abspath .)
X       := $(K)/opt/cross/bin
CC      := $(X)/m68k-atari-mintelf-gcc
STRIP   := $(X)/m68k-atari-mintelf-strip
CFLAGS  ?= -O2 -Wall -m68000
PRG     ?= HELLO.TOS
SECONDS ?= 8
KEYS    ?=
LIBC    ?= mintlib
CM      := $(K)/opt/libcmini
ifeq ($(LIBC),cmini)
# libcmini instead of mintlib: own start code, no standard libraries (libgcc for the 68000's
# missing 32 bit multiply/divide)
CFLAGS  += -I$(CM)/include -nostdlib
CRT     := $(CM)/crt0.o
LIBS    := -L$(CM) -lcmini -lgcc
endif
HATARI_ENV := HOME=$(K)/build/hatari/home XDG_CONFIG_HOME=$(K)/build/hatari/home/.config

SAMPLES := build/HELLO.TOS
# a new LIBC builds again
LIBC_ID := $(LIBC) $(CFLAGS)
ifneq ($(shell cat build/libc.txt 2>/dev/null),$(LIBC_ID))
$(shell mkdir -p build && echo "$(LIBC_ID)" > build/libc.txt && rm -f build/*.TOS)
endif

.PHONY: all run shot mcp ver clean

all: $(SAMPLES)
	@mkdir -p stdisk && cp $(SAMPLES) stdisk/

build/HELLO.TOS: samples/hello.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(CRT) $< $(LIBS)
	gst2ascii $@ > $(@:.TOS=.sym) 2>/dev/null   # the names for Hatari's debugger (make mcp)
	$(STRIP) $@

run: all
	@mkdir -p build/hatari/home
	$(HATARI_ENV) hatari $$(tools/hatari-opts.sh) $(if $(filter -,$(PRG)),,--auto 'C:\$(PRG)')

shot: all
	tools/stshot.sh $(PRG) $(SECONDS) $(K)/build/shot.png "$(KEYS)"

MCP_HIDDEN ?=
mcp: all
	python3 tools/st_ctl.py $(if $(MCP_HIDDEN),--hidden) $(if $(filter -,$(PRG)),,$(PRG))

ver:
	@$(CC) --version | head -1; hatari --version 2>/dev/null | head -1; ls opt/emutos/*uk.img

clean:
	rm -f build/*.TOS build/*.sym build/shot.png
