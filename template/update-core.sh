#!/bin/sh
# For make new, when the project exists already: the machine layers of the kits use what the newest
# core/retro_platform.h defines, so an older one in the project is brought up to date first.
#   template/update-core.sh PROJECT/core
# Only a file that nobody changed since a kit wrote it is replaced (the checksums below). Newer calls
# are only added to it, so the project's other machines still build with it.
# Master copy: the Retro Workbench's template/ (its tools/sync-template.sh copies it into the kits).
old=$1/retro_platform.h
new=$(cd "$(dirname "$0")" && pwd)/core/retro_platform.h
[ -f "$old" ] || exit 0
cmp -s "$old" "$new" && exit 0
case $(cksum < "$old") in
"64643959 3250" | "1322609294 5086")    # 2026-12-22, 2026-12-28 (the two versions released before colours and sound)
    cp "$new" "$old" || exit 1
    echo "$old: an older version, now the kit's (more calls, the old ones as before)" ;;
*)
    grep -q 'rp_tone *(' "$old" && exit 0      # it has what the layers need
    echo "NOTE: $old is older than this kit's and was changed by hand: kept." >&2
    echo "      The new machine will not build before you take over the new parts of" >&2
    echo "      $new" >&2 ;;
esac
