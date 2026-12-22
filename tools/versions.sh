#!/bin/sh
# What this kit has actually built on this computer, one "name: version" line per part:
#   tools/versions.sh [NAME=COMMAND ...]          (make versions calls it)
# - kit: the kit's own commit (tag once there is one)
# - every git checkout in src/: its tag or commit; "(patched)" = the kit's patch is applied
# - src/<name>-<version> folders and downloads in src/dl with a version in the file name
# - each NAME=COMMAND: the first version number COMMAND prints (tools from apt or Homebrew,
#   libraries unpacked from a release)
# The same file in every kit (the Retro Workbench's kits/tools/versions.sh; a test compares the
# copies). Shown under each shot in the workbench, and good for bug reports.
cd "$(dirname "$0")/.." || exit 1
seen=' '
line() { case $seen in *" $1 "*) return ;; esac; seen="$seen$1 "; printf '%s: %s\n' "$1" "$2"; }
num() { grep -oE '[0-9]+\.[0-9]+[a-z]?(\.[0-9]+)?' | head -1; }

if [ -e .git ]; then line kit "$(git describe --tags --always --dirty=' (changed)' 2>/dev/null)"; fi
for d in src/*/; do
    [ -d "$d" ] || continue
    d=${d%/}; n=${d#src/}
    [ "$n" = dl ] && continue
    if [ -e "$d/.git" ]; then
        v=$(git -C "$d" describe --tags --always --exclude '*latest*' 2>/dev/null) || continue   # moving tags say nothing
        git -C "$d" diff --quiet HEAD 2>/dev/null || v="$v (patched)"
        line "$n" "$v"
    else
        case $n in *-[0-9]*) line "${n%%-[0-9]*}" "${n#"${n%%-[0-9]*}"-}" ;; esac
    fi
done
for f in src/dl/*; do
    [ -f "$f" ] || continue
    n=$(basename "$f"); n=${n%.tar.gz}; n=${n%.tar.xz}; n=${n%.tgz}; n=${n%.zip}; n=${n%.lha}; n=${n%.tap}
    case $n in *-[0-9]*) b=${n%%-[0-9]*}; line "${b%-src}" "${n#"$b"-}" ;; esac
done
for a in "$@"; do
    name=${a%%=*}; cmd=${a#*=}
    v=$(sh -c "$cmd" 2>&1 </dev/null | num)
    line "$name" "${v:-not found}"
done
