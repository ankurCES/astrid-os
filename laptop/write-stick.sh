#!/bin/bash
# Mac: writes the image to a USB stick and reads it back. Everything on the stick is erased, after you typed its name
#   laptop/write-stick.sh              shows the sticks
#   laptop/write-stick.sh disk5
set -euo pipefail; cd "$(dirname "$0")"; die() { echo "$*" >&2; exit 1; }
I=$(ls -t out/astrid-os-*.iso 2>/dev/null | head -1 || true); [ -n "$I" ] || die 'There is no image in laptop/out. Build one with laptop/build.sh.'
[ $# = 1 ] || { diskutil list external physical; die "Which one? For example: laptop/write-stick.sh disk5"; }
D=$1; [[ $D =~ ^disk[0-9]+$ ]] || die 'A name like disk5, please.'; info=$(diskutil info "$D") || die "There is no $D."
is() { grep -qE "^ *$1: +$2" <<< "$info" || die "$D is not a USB stick ($1), so it is left alone."; }; is 'Device Location' External; is Virtual No; is Protocol USB; is 'Removable Media' Removable
N=$(stat -f %z "$I"); [ "$(sed -n 's/^ *Disk Size:.*(\([0-9]*\) Bytes).*/\1/p' <<< "$info")" -ge "$N" ] || die 'The stick is too small.'
(cd out && shasum -a 256 -c "$(basename "$I").sha256" >/dev/null) || die 'The image is damaged. Copy or build it again.'
echo "Everything on this stick will be gone:"; diskutil list "$D"; read -rp "Type $D to go on: " x; [ "$x" = "$D" ] || die 'Nothing was changed.'
echo 'Your password is needed to write to it.'; sudo -v; diskutil unmountDisk "$D" >/dev/null
echo "Writing $((N / 1000000)) MB. Control+T shows how far it is."; sudo dd if="$I" of="/dev/r$D" bs=4m conv=sync 2>/dev/null; sync
echo 'Reading it back.'; diskutil unmountDisk "$D" >/dev/null 2>&1 || true
[ "$(sudo dd if="/dev/r$D" bs=4m count=$((N / 4194304 + 1)) 2>/dev/null | head -c "$N" | shasum -a 256 | cut -c1-64)" = "$(cut -c1-64 "$I.sha256")" ] || die 'The stick does not hold what was written. Try again, or take another stick.'
diskutil eject "$D" >/dev/null || true; echo 'Done. The stick is right, and you can take it out.'
