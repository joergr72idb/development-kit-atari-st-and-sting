#!/bin/sh
# Builds the toolchain into opt/ (sources in src/, logs in build/logs/). Linux (Debian/Ubuntu x86_64).
#   tools/setup-linux.sh                 build everything that is missing
#   tools/setup-linux.sh gcc emutos ...  (re)build only the named parts:
#                                        binutils sysroot gcc libcmini emutos sting
# The cross compiler is built from source (FreeMiNT's mintelf branches); the target libraries
# (mintlib, fdlibm, gemlib = 68000 code for the ST, never run on this computer) are Thorsten Otto's
# -dev packages. Hatari comes from apt.
set -e
# not as root (or with sudo): everything made here would belong to root, and every later run as
# your own user fails with "Permission denied". RETRO_ALLOW_ROOT=1: a container with only root.
if [ "$(id -u)" = 0 ] && [ "${RETRO_ALLOW_ROOT:-}" != 1 ]; then
    echo "Please run this as your normal user, not as root or with sudo: files made as root block" >&2
    echo "every later run. Only the sudo lines this script prints (packages) need sudo." >&2
    echo "(A container that only has root: RETRO_ALLOW_ROOT=1.)" >&2
    exit 1
fi

K="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$K/src"; OPT="$K/opt"; LOG="$K/build/logs"; DL="$SRC/dl"
X="$OPT/cross"; TARGET=m68k-atari-mintelf; SYSROOT="$X/$TARGET/sys-root"
JOBS="$(nproc)"

# pinned versions (as tested 2026-12-07)
BINUTILS_BRANCH=binutils-2_42-mintelf
BINUTILS_REV=d60f917679fd2acdd0de0baed39801a79dabf5a7   # the branch moves: this commit (2026-09-23) is the tested one
GCC_BRANCH=gcc-13-mintelf
GCC_REV=5e5494e8fe4fc131c3ccc4e71cb3b8a1aefc926e        # GCC 13.5, commit of 2026-11-03
MINTLIB=mintlib-0.60.1-mintelf-20240718-dev.tar.xz
FDLIBM=fdlibm-20240425-mintelf-dev.tar.xz
GEMLIB=gemlib-0.44.0-mintelf-20240425-dev.tar.xz
LIBCMINI_REV=d4f4e0e             # master 2026-11-17: the tag v0.54 fails with GCC 13 (isblank)
EMUTOS_VER=1.4
EMUTOS_TAG=VERSION_1_4           # only when the download fails: the same version's source on GitHub
EMUTOS_REV=978e37569bff95841e42675d11fcc6799aad8483
# STinG 1.26 (freeware, Peter Rottengatter / Ronald Andersson; TCP.STX 01.41 Christian Zietz), as
# TheHulk's repository has it unpacked - pinned commit + checksums. The serial port driver is the
# kit's own sting/slip.c (SERIAL.STX needs Bconmap, which TOS 1 and EmuTOS 192k do not have).
STING_HULK=https://raw.githubusercontent.com/RetroLoft/thehulk/32cc015fad64dffc8f01f8ed1349b60d56ba66db/atari/stingins/sting

mkdir -p "$SRC" "$OPT" "$LOG" "$DL"

apt_need() {  # no sudo from here - print the apt line and stop
    missing=""
    for p in "$@"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || missing="$missing $p"
    done
    [ -z "$missing" ] || { echo "missing packages:$missing"; echo "  sudo apt install$missing"; exit 1; }
}
step() { echo "==> $1 (log: build/logs/$2.log)"; }
try_fetch() {  # try_fetch <url> <file>: once, into src/dl; three attempts, a server can be away for a moment
    for n in 1 2 3; do
        [ ! -s "$DL/$2" ] || return 0
        [ $n = 1 ] || { echo "no answer, trying again in 10 seconds: $2"; sleep 10; }
        # given up after 30 seconds without a connection or a minute with next to nothing coming in
        if curl -sfL --connect-timeout 30 -Y 1000 -y 60 -o "$DL/$2.part" "$1" && [ -s "$DL/$2.part" ]; then
            mv -f "$DL/$2.part" "$DL/$2"
        else
            rm -f "$DL/$2.part"
        fi
    done
    [ -s "$DL/$2" ]
}
fetch() { try_fetch "$1" "$2" || { echo "download failed: $1"; exit 1; }; }
clone() {  # clone <github repo> <dir> <branch> <commit>: shallow (the repositories are big), at exactly that commit
    [ -d "$SRC/$2/.git" ] || git -c advice.detachedHead=false clone -q --depth 1 --branch "$3" "https://github.com/$1.git" "$SRC/$2"
    [ "$(git -C "$SRC/$2" rev-parse HEAD)" = "$4" ] && return
    git -C "$SRC/$2" fetch -q --depth 1 origin "$4" && git -C "$SRC/$2" checkout -q "$4"
}

prereqs() {
    apt_need build-essential git curl bison flex texinfo unzip hatari libslirp-dev pkg-config
}

build_binutils() {
    step binutils binutils
    clone freemint/m68k-atari-mint-binutils-gdb binutils "$BINUTILS_BRANCH" "$BINUTILS_REV"
    rm -rf "$K/build/binutils" && mkdir -p "$K/build/binutils"
    ( cd "$K/build/binutils" && "$SRC/binutils/configure" --target=$TARGET --prefix="$X" \
        --disable-nls --disable-werror --disable-gdb --disable-gdbserver --disable-sim \
        --disable-readline --disable-libdecnumber && make -j"$JOBS" && make install ) \
        >"$LOG/binutils.log" 2>&1
    "$X/bin/$TARGET-as" --version | head -1
}

build_sysroot() {   # headers + libraries for the ST: mintlib (libc), fdlibm (libm), gemlib (GEM)
    step sysroot sysroot
    for f in "$MINTLIB" "$FDLIBM" "$GEMLIB"; do
        fetch "https://tho-otto.de/download/mint/$f" "$f"
        tar xJf "$DL/$f" -C "$X" --strip-components=1
    done >"$LOG/sysroot.log" 2>&1
    ls "$SYSROOT/usr/lib/libc.a" "$SYSROOT/usr/lib/libm.a" "$SYSROOT/usr/lib/libgem.a"
}

build_gcc() {
    step gcc gcc
    clone freemint/m68k-atari-mint-gcc gcc "$GCC_BRANCH" "$GCC_REV"
    # gmp/mpfr/mpc/isl inside the gcc tree: no -dev packages needed
    [ -e "$SRC/gcc/gmp" ] || ( cd "$SRC/gcc" && ./contrib/download_prerequisites ) >"$LOG/gcc-prereq.log" 2>&1
    rm -rf "$K/build/gcc" && mkdir -p "$K/build/gcc"
    ( cd "$K/build/gcc" && PATH="$X/bin:$PATH" "$SRC/gcc/configure" --target=$TARGET --prefix="$X" \
        --with-sysroot="$SYSROOT" --enable-languages=c --disable-nls --disable-threads \
        --disable-libgomp --disable-libssp --disable-libquadmath --disable-libcc1 \
        --disable-libatomic --disable-lto ) >"$LOG/gcc.log" 2>&1
    ( cd "$K/build/gcc" && PATH="$X/bin:$PATH" make -j"$JOBS" && PATH="$X/bin:$PATH" make install ) \
        >>"$LOG/gcc.log" 2>&1
    "$X/bin/$TARGET-gcc" --version | head -1
}

build_libcmini() {  # small libc for small TOS programs (make LIBC=cmini): ~10 KB instead of ~100 KB
    step libcmini libcmini
    [ -d "$SRC/libcmini/.git" ] || git clone -q https://github.com/freemint/libcmini.git "$SRC/libcmini"
    git -C "$SRC/libcmini" fetch -q && git -C "$SRC/libcmini" checkout -q "$LIBCMINI_REV"
    ( cd "$SRC/libcmini" && PATH="$X/bin:$PATH" make -j"$JOBS" CROSSPREFIX=$TARGET- ONLY_68K=Y ) \
        >"$LOG/libcmini.log" 2>&1
    mkdir -p "$OPT/libcmini"
    cp -r "$SRC/libcmini/include" "$OPT/libcmini/"
    cp "$SRC/libcmini/build/libcmini.a" "$SRC/libcmini/build/libiiomini.a" \
       "$SRC/libcmini/build/objs/crt0.o" "$OPT/libcmini/"
    ls "$OPT/libcmini"
}

build_emutos() {    # free TOS (GPL): the ST's operating system in Hatari, no Atari ROM needed
    step emutos emutos
    f=emutos-192k-$EMUTOS_VER.zip
    rm -rf "$OPT/emutos" && mkdir -p "$OPT/emutos"
    if try_fetch "https://sourceforge.net/projects/emutos/files/emutos/$EMUTOS_VER/$f/download" "$f" &&
       unzip -q -o "$DL/$f" -d "$OPT/emutos" >"$LOG/emutos.log" 2>&1; then
        mv "$OPT/emutos/emutos-192k-$EMUTOS_VER"/* "$OPT/emutos/" && rmdir "$OPT/emutos/emutos-192k-$EMUTOS_VER"
    else
        rm -rf "$DL/$f" "$OPT/emutos"     # whatever came was not the ZIP
        emutos_from_source
    fi
    ls "$OPT/emutos/etos192uk.img"
}
emutos_from_source() {  # SourceForge does not answer: EmuTOS built with the kit's own compiler (15 seconds)
    echo "EmuTOS cannot be downloaded from SourceForge: building it from its source on GitHub"
    [ -x "$X/bin/$TARGET-gcc" ] || { echo "that needs the compiler first: tools/$(basename "$0") gcc"; exit 1; }
    clone emutos/emutos emutos "$EMUTOS_TAG" "$EMUTOS_REV" || { echo "download failed: https://github.com/emutos/emutos"; exit 1; }
    ( cd "$SRC/emutos" && PATH="$X/bin:$PATH" && export PATH && make clean &&
        make ELF=1 TOOLCHAIN_PREFIX=$TARGET- UNIQUE=uk 192 ) >"$LOG/emutos.log" 2>&1 ||
        { echo "EmuTOS could not be built: see build/logs/emutos.log"; exit 1; }
    mkdir -p "$OPT/emutos"
    cp "$SRC/emutos/doc/license.txt" "$SRC/emutos/etos192uk.img" "$OPT/emutos/"
}

build_sting() {     # STinG's binaries for drive C (make stingdisk); 68000 code, never run on this computer
    step sting sting
    mkdir -p "$DL/sting" "$OPT/sting"
    for f in STING.PRG TCP.STX UDP.STX RESOLVE.STX PING.PRG PING.RSC; do
        fetch "$STING_HULK/$f" "sting/$f"
    done
    (cd "$DL/sting" && sha256sum -c >"$LOG/sting.log" 2>&1 <<'SUMS'
6c6f5843798adc20d0fb7216eb3d5f6a0609cd2e0d4b2673460fe476a13142c8  STING.PRG
1a33fb5a88601134902636bf19cf6fd64a80d7c96bdef98963f31cef6eb93f90  TCP.STX
b862158b76b3558e71399bb235adba3e6f32c737f279bf2586b7ac2ebf66b613  UDP.STX
5df20be52cd9cdb81113138ef8582bdee445474905b76b611ef165bcabfbeba2  RESOLVE.STX
3b760536b09eca3dca39557e28ffdb19e797a9246956f6774b9f7077858d561c  PING.PRG
cf1093dab441717f5c6b35bbf4dac03b22ed44a5c052d89a218b977da08e9c59  PING.RSC
SUMS
    ) || { cat "$LOG/sting.log"; echo "STinG files: checksum mismatch"; exit 1; }
    rm -f "$DL/sting/SERIAL.STX"
    cp "$DL/sting/"* "$OPT/sting/"
    ls "$OPT/sting"
}

need() {  # need <part> <file that shows it is built>: always when named, else only when missing
    [ -n "$NAMED" ] || [ ! -e "$2" ]
}
NAMED="$*"
[ -n "$NAMED" ] || prereqs
for p in ${NAMED:-binutils sysroot gcc libcmini emutos sting}; do
    case "$p" in
        binutils) if need binutils "$X/bin/$TARGET-as"; then build_binutils; fi ;;
        sysroot)  if need sysroot "$SYSROOT/usr/lib/libc.a"; then build_sysroot; fi ;;
        gcc)      if need gcc "$X/bin/$TARGET-gcc"; then build_gcc; fi ;;
        libcmini) if need libcmini "$OPT/libcmini"; then build_libcmini; fi ;;
        emutos)   if need emutos "$OPT/emutos/etos192uk.img"; then build_emutos; fi ;;
        sting)    if need sting "$OPT/sting/STING.PRG"; then build_sting; fi ;;
        *) echo "unknown part: $p"; exit 1 ;;
    esac
done
echo "==> done"
