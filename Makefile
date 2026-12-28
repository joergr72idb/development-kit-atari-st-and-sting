# Development kit for the Atari ST (and STinG): cross compiler + Hatari with EmuTOS.
#   tools/setup-linux.sh          build the toolchain into opt/ (once)
#   make                          the samples -> build/*.TOS, copied to stdisk/ (= drive C in Hatari)
#   SHOT_MS=ms        how long make shot runs, in milliseconds (the unit every kit understands)
#   make check        is the kit ready? tools, ROMs, system programs: ok / MISSING + the fix
#   make run [PRG=HELLO.TOS]      Hatari in a window; PRG starts by itself after boot (- = desktop)
#   make shot [PRG=..] [SECONDS=8] [KEYS='57']   headless: screenshot after SECONDS -> build/shot.png,
#                     text screen -> build/shot.txt (tools/sttext.py)
#   PROGRAM=path/GAME.TOS         a program of your own (.TOS or .PRG, 8.3 name) for run, shot and mcp:
#                                 copied onto drive C (stdisk/, name in capitals) and started as PRG -
#                                 the name every kit understands
#   make new DIR=../my-game   a new C project from template/: my-game/core/ (the program, shared by the
#                     kits) + my-game/platforms/atari-st/ (this machine's layer + Makefile); NAME=name for the
#                     program (default: the folder's name). Another kit's make new adds its machine.
#   make disk PROGRAM=path/GAME.TOS   a 720 KB floppy image with the program: IMAGE=path (default: beside
#                                 the program, .st); an .st as PROGRAM is copied
#   make LIBC=cmini               the same with libcmini: ~10 KB programs instead of ~100 KB
#   make mcp [PRG=..] [MCP_HIDDEN=1]   Hatari for an AI agent (tools/st_mcp.py, .mcp.json): keys,
#                                 screen, memory, breakpoints; MCP_HIDDEN=1: no window
#   make slip                     the SLIP bridge for STinG -> build/slipbridge (needs libslirp-dev)
#   make slip-test                checks the bridge without Hatari: ping, UDP, TCP both ways, DNS
#   make net                      the bridge for Hatari: link build/st-serial (see docs/sting.md)
#   make stingdisk                drive C with STinG + the kit's SLIP.STX -> build/stingdisk
#   make sting-run                bridge + Hatari in a window, booting STinG (needs tools/setup-linux.sh sting)
#   make sting-test               headless: STNGTEST.TOS (DNS + TCP to tools/sting_echo.py) -> build/sting-test.png
#   make ver                      compiler and emulator versions
# A program of your own: see README ("Your own program").

DARWIN  := $(filter Darwin,$(shell uname -s))
SETUP   := tools/setup-$(if $(DARWIN),macos,linux).sh
APT     := $(if $(DARWIN),brew install,sudo apt install)
K       := $(abspath .)
X       := $(K)/opt/cross/bin
CC      := $(X)/m68k-atari-mintelf-gcc
STRIP   := $(X)/m68k-atari-mintelf-strip
CFLAGS  ?= -O2 -Wall -m68000
PRG     ?= HELLO.TOS
# PROGRAM=file: see above (PRG= still works and wins)
PROGRAM ?=
PROG_FILE := $(shell printf '%s' '$(notdir $(PROGRAM))' | tr a-z A-Z)
ifneq ($(PROGRAM),)
ifeq ($(origin PRG),file)
PRG     := $(PROG_FILE)
endif
endif
SECONDS ?= 8
# SHOT_MS=ms: how long make shot runs, in milliseconds - the unit all kits share; here rounded
# up to whole SECONDS of wall clock (SECONDS= still works and wins)
SHOT_MS ?=
ifneq ($(SHOT_MS),)
ifneq ($(shell printf '%s' '$(SHOT_MS)' | grep -x '[0-9][0-9]*'),$(SHOT_MS))
$(error SHOT_MS=$(SHOT_MS): a number of milliseconds, e.g. SHOT_MS=5000)
endif
ifeq ($(origin SECONDS),file)
SECONDS := $(shell echo $$(( ($(SHOT_MS) + 999) / 1000 )))
endif
endif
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

.PHONY: all run shot mcp ver clean slip slip-test net stingdisk sting-run sting-test program check disk new versions

all: $(SAMPLES)
	@mkdir -p stdisk && cp $(SAMPLES) stdisk/

build/HELLO.TOS: samples/hello.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(CRT) $< $(LIBS)
	gst2ascii $@ > $(@:.TOS=.sym) 2>/dev/null   # the names for Hatari's debugger (make mcp)
	$(STRIP) $@

# PROGRAM=file onto drive C (nothing to do without PROGRAM)
program: all
ifneq ($(PROGRAM),)
	@test -f '$(PROGRAM)' || { echo "PROGRAM=$(PROGRAM): no such file"; exit 1; }
	@case '$(suffix $(PROG_FILE))' in .TOS|.PRG) ;; *) echo "PROGRAM=$(PROGRAM): only .TOS or .PRG files"; exit 1;; esac
	@test $$(printf '%s' '$(basename $(PROG_FILE))' | wc -c) -le 8 || { echo "PROGRAM=$(PROGRAM): GEMDOS names have at most 8 characters"; exit 1; }
	cp '$(PROGRAM)' stdisk/$(PROG_FILE)
endif

run: all program
	@mkdir -p build/hatari/home
	$(HATARI_ENV) hatari $$(tools/hatari-opts.sh) $(if $(filter -,$(PRG)),,--auto 'C:\$(PRG)')

shot: all program
	tools/stshot.sh $(PRG) $(SECONDS) $(K)/build/shot.png "$(KEYS)"

MCP_HIDDEN ?=
mcp: all program
	python3 tools/st_ctl.py $(if $(MCP_HIDDEN),--hidden) $(if $(filter -,$(PRG)),,$(PRG))

# STinG's network: SLIP over the ST's serial port <-> libslirp (no root). FWD e.g. tcp:2323:23
FWD ?=
build/slipbridge: tools/slipbridge.c
	@mkdir -p build
	cc -O2 -Wall -Wextra -o $@ $< $$(pkg-config --cflags --libs slirp)

slip: build/slipbridge

slip-test: build/slipbridge
	python3 tools/slip_test.py

net: build/slipbridge
	build/slipbridge --pty build/st-serial $(foreach f,$(FWD),--fwd $(f)) -v

# STinG client programs: 16-bit int like STinG (Pure C), no C library; d2/a2 kept free because
# Pure C functions may change them (sting/stingapi.h)
SCFLAGS := -m68000 -mshort -O2 -Wall -fomit-frame-pointer -fno-builtin -ffixed-d2 -ffixed-a2
SLIB    := build/sting/init.o build/sting/stinglib.o
build/sting/init.o: sting/init.S
	@mkdir -p build/sting
	$(CC) $(SCFLAGS) -c -o $@ $<
build/sting/%.o: sting/%.c sting/stingapi.h sting/stinglib.h
	@mkdir -p build/sting
	$(CC) $(SCFLAGS) -c -o $@ $<
build/sting/stxinit.o: sting/stxinit.S
	@mkdir -p build/sting
	$(CC) $(SCFLAGS) -c -o $@ $<
build/SLIP.STX: build/sting/stxinit.o build/sting/slip.o
	$(CC) -mshort -nostdlib -o $@ $^ -lgcc -s
build/STNGTEST.TOS: $(SLIB) build/sting/stngtest.o
	$(CC) -mshort -nostdlib -o $@ $^ -lgcc -s

# drive C for STinG: AUTO/STING.PRG loads the modules in STING\ - the kit's SLIP.STX drives the
# serial port and switches it on (settings in DEFAULT.CFG). Config files get CR LF.
SD := build/stingdisk
stingdisk: build/SLIP.STX build/STNGTEST.TOS sting/DEFAULT.CFG sting/ROUTE.TAB
	@[ -f opt/sting/STING.PRG ] || { echo "STinG is missing: $(SETUP) sting"; exit 1; }
	@rm -rf $(SD)
	@mkdir -p $(SD)/AUTO $(SD)/STING
	cp opt/sting/STING.PRG $(SD)/AUTO/
	printf 'C:\\STING\\\r\n' > $(SD)/AUTO/STING.INF
	cp opt/sting/TCP.STX opt/sting/UDP.STX opt/sting/RESOLVE.STX build/SLIP.STX $(SD)/STING/
	sed 's/$$/\r/' sting/DEFAULT.CFG > $(SD)/STING/DEFAULT.CFG
	sed 's/$$/\r/' sting/ROUTE.TAB > $(SD)/STING/ROUTE.TAB
	cp build/STNGTEST.TOS opt/sting/PING.PRG opt/sting/PING.RSC $(SD)/

ST_LINE := --rs232-in $(K)/build/st-serial --rs232-out $(K)/build/st-serial
sting-run: stingdisk build/slipbridge
	@build/slipbridge --pty build/st-serial $(foreach f,$(FWD),--fwd $(f)) > build/slipbridge.log 2>&1 & \
	 bridge=$$!; sleep 0.5; \
	 STDISK=$(K)/$(SD) HATARI_EXTRA="$(ST_LINE)" $(MAKE) --no-print-directory run PRG=$(or $(filter-out HELLO.TOS,$(PRG)),-); \
	 kill $$bridge

sting-test: stingdisk build/slipbridge
	@build/slipbridge --pty build/st-serial -v > build/slipbridge.log 2>&1 & bridge=$$!; \
	 python3 tools/sting_echo.py --once > build/sting-echo.log 2>&1 & echo=$$!; sleep 0.5; \
	 STDISK=$(K)/$(SD) HATARI_EXTRA="$(ST_LINE)" tools/stshot.sh STNGTEST.TOS 20 $(K)/build/sting-test.png; \
	 kill $$bridge 2>/dev/null; sleep 0.5; \
	 if kill -0 $$echo 2>/dev/null; then kill $$echo; echo "sting-test: FAIL (the PC got nothing)"; \
	 elif wait $$echo; then echo "sting-test: PASS"; else echo "sting-test: FAIL"; fi; \
	 cat build/sting-echo.log; grep -c '' build/slipbridge.log | sed 's/^/bridge log lines: /'

ver:
	@$(CC) --version | head -1; hatari --version 2>/dev/null | head -1; ls opt/emutos/*uk.img

# make check: is the kit ready? Every tool, ROM and system program the targets need: ok, MISSING
# (with the command that fixes it) or optional; it fails (make exits non-zero) when something required is missing
# make versions: what this kit has built on this computer, one "name: version" line per part
# (git checkouts in src/, versions in download names, tools from apt/brew) - for bug reports
versions:
	@tools/versions.sh 'Hatari=hatari --version'

check:
	@ok=1; \
	need() { if [ -n "$$1" ] && [ -e "$$1" ]; then printf 'ok        %s\n' "$$2"; else printf 'MISSING   %s - %s\n' "$$2" "$$3"; ok=0; fi; }; \
	cmd()  { if command -v "$$1" >/dev/null 2>&1; then printf 'ok        %s\n' "$$1"; else printf 'MISSING   %s - %s\n' "$$1" "$$2"; ok=0; fi; }; \
	may()  { if [ -e "$$1" ]; then printf 'ok        %s\n' "$$2"; else printf 'optional  %s - %s\n' "$$2" "$$3"; fi; }; \
	need '$(X)/m68k-atari-mintelf-gcc' 'GCC m68k-atari-mintelf' '$(SETUP) gcc'; \
	need '$(K)/opt/emutos/etos192uk.img' 'EmuTOS' '$(SETUP) emutos'; \
	tested() { v=$$($$2 2>/dev/null | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)?' | head -1); [ -n "$$v" ] || return 0; \
	  if [ "$$v" = "$$3" ]; then printf 'ok        %s %s (the tested version)\n' "$$1" "$$v"; \
	  else printf 'note      %s %s here, the kit was tested with %s: builds and shots may differ\n' "$$1" "$$v" "$$3"; fi; }; \
	cmd 'hatari' '$(APT) hatari'; \
	tested 'Hatari' 'hatari --version' '2.6.1'; \
	cmd 'gst2ascii' '$(APT) hatari (gst2ascii comes with it)'; \
	cmd 'python3' '$(if $(DARWIN),xcode-select --install,sudo apt install python3)'; \
	may '$(CM)/libcmini.a' 'libcmini (LIBC=cmini)' 'not there: $(SETUP) libcmini'; \
	may '$(K)/opt/sting' 'STinG (sting-run, sting-test)' 'not there: $(SETUP) sting'; \
	if command -v mformat >/dev/null; then echo 'ok        mtools (make disk)'; else echo 'optional  mtools (make disk) - $(APT) mtools'; fi; \
	if pkg-config --exists slirp 2>/dev/null; then printf 'ok        %s\n' 'libslirp (make slip)'; else printf 'optional  %s - %s\n' 'libslirp (make slip)' 'not there: $(APT) $(if $(DARWIN),libslirp,libslirp-dev)'; fi; \
	if [ $$ok = 1 ]; then echo "the kit is ready"; else echo "the kit is NOT ready: see MISSING above"; exit 1; fi

clean:
	rm -f build/*.TOS build/*.PRG build/*.sym build/shot.png build/shot.txt build/slipbridge
	rm -rf build/sting build/stingdisk

# make new: core/ only where a file is missing (a second kit keeps the project's own program);
# DIR and NAME only from the command line (WSL sets NAME in the environment: the computer's
# name; the QL kit has a DIR of its own)
NEW_MACHINE := atari-st
NEW_NAME     = $(shell printf %s '$(if $(filter command line,$(origin NAME)),$(NAME),$(notdir $(abspath $(DIR))))' | tr A-Z a-z | tr -cd a-z0-9)
new:
	@[ '$(origin DIR)' = 'command line' ] || { echo 'usage: make new DIR=../my-game [NAME=mygame]'; exit 2; }
	@[ ! -e '$(DIR)/platforms/$(NEW_MACHINE)' ] || { echo '$(DIR)/platforms/$(NEW_MACHINE) exists already'; exit 1; }
	@n='$(NEW_NAME)'; n=$${n:-hello}; t='$(DIR)/platforms/$(NEW_MACHINE)'; \
	mkdir -p '$(DIR)/core' "$$t" || exit 1; \
	sh template/update-core.sh '$(DIR)/core' || exit 1; \
	for f in template/core/*; do \
	    if cmp -s "$$f" '$(DIR)/core/'$${f##*/}; then :; \
	    elif [ -e '$(DIR)/core/'$${f##*/} ]; then echo "$(DIR)/core/$${f##*/} is there already: kept"; \
	    else cp "$$f" '$(DIR)/core/' || exit 1; fi; done; \
	for f in template/platforms/$(NEW_MACHINE)/* template/platforms/$(NEW_MACHINE)/.gitignore; do \
	    sed "s/@NAME@/$$n/g" "$$f" > "$$t/$${f##*/}" || exit 1; done; \
	echo "$$t: $$n for the $(NEW_MACHINE) - next: cd $$t && make run"; \
	case '$(abspath $(DIR))' in '$(abspath ..)'/*) ;; *) \
	    echo "(the project is not next to this kit: build there with make DEV=$(CURDIR))";; esac

# make disk: the program alone on a 720 KB double-sided floppy (.st = the raw sectors, what Hatari,
# a Gotek or a FujiNet takes). mtools write the FAT12 file system, which TOS reads; the program sits
# in the root, the user starts it from the desktop (an AUTO folder only takes .PRG files without GEM).
IMAGE   ?= $(basename $(PROGRAM)).st
disk:
	@[ -f '$(PROGRAM)' ] || { echo "make disk: PROGRAM=file is missing or does not exist"; exit 2; }
	@mkdir -p '$(dir $(IMAGE))'
	@if [ '$(suffix $(PROGRAM))' = .st ]; then [ '$(abspath $(PROGRAM))' = '$(abspath $(IMAGE))' ] || cp '$(PROGRAM)' '$(IMAGE)'; else \
	  case '$(suffix $(PROG_FILE))' in .TOS|.PRG|.TTP|.APP|.GTP) ;; *) echo "make disk: only .TOS, .PRG, .TTP, .APP or .GTP files"; exit 2;; esac; \
	  [ $$(printf '%s' '$(basename $(PROG_FILE))' | wc -c) -le 8 ] || { echo "make disk: GEMDOS names have at most 8 characters"; exit 2; }; \
	  command -v mformat >/dev/null || { echo "make disk needs mtools ($(APT) mtools)"; exit 2; }; \
	  rm -f '$(IMAGE)' && mformat -C -f 720 -v '$(basename $(PROG_FILE))' -i '$(IMAGE)' :: && \
	  mcopy -i '$(IMAGE)' '$(PROGRAM)' '::/$(PROG_FILE)'; fi
	@echo "disk image: $(IMAGE)"
