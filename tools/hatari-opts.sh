#!/bin/sh
# Hatari options shared by make run and make shot: a plain 1 MB Atari ST (colour, low
# resolution) with EmuTOS and stdisk/ as GEMDOS drive C. MACHINE/MEMSIZE/TOS from the environment.
K="$(cd "$(dirname "$0")/.." && pwd)"
echo --confirm-quit no --machine "${MACHINE:-st}" --memsize "${MEMSIZE:-1024}" \
     --tos "${TOS:-$K/opt/emutos/etos192uk.img}" --vdi off --statusbar off \
     --harddrive "$K/stdisk" --gemdos-case upper --log-level warn ${HATARI_SOUND:---sound off}
