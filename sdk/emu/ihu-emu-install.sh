#!/bin/sh
# OpenIHU SDK - copy files into the OpenIHU QEMU emulator's disk image.
# Usage: emu/ihu-emu-install.sh DISK.img FILE... [-- SLOT.exe]
#   FILEs go to \SD2\APL\OpenIHU\ (autostart.txt included).
#   "-- AMM.exe" also copies ihuboot.exe over \SD2\APL\AMM.exe in the image, so the
#   emulator's boot table starts ihuboot directly (only do this on a COPY of the image).
# Needs mtools. The \SD2 partition starts at sector 526336 in the kit's image.
# by X119 / OpenIHU
set -e
IMG=$1; shift
OFF=${IHU_SD2_OFFSET:-269484032}
export MTOOLSRC=$(mktemp); echo "drive t: file=\"$IMG\" offset=$OFF" > "$MTOOLSRC"
mmd -D s t:/APL/OpenIHU 2>/dev/null || true
SLOT=
while [ $# -gt 0 ]; do
  if [ "$1" = "--" ]; then SLOT=$2; break; fi
  mcopy -o "$1" "t:/APL/OpenIHU/$(basename "$1")"; echo "  -> \\SD2\\APL\\OpenIHU\\$(basename "$1")"; shift
done
if [ -n "$SLOT" ]; then
  mcopy -o "$(dirname "$0")/../runtime/ihuboot/ihuboot.exe" "t:/APL/$SLOT"; echo "  ihuboot -> \\SD2\\APL\\$SLOT"
fi
rm -f "$MTOOLSRC"
