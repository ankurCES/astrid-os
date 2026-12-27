#!/bin/bash
# Writes build/zero/astrid-zero.img to a memory card and puts your settings on it. Everything on that card is erased.
#   cardputer-zero/write-card.sh          shows the cards that are plugged in
#   cardputer-zero/write-card.sh disk4    writes to that one (macOS; on Linux: sdb or mmcblk0)
#   cardputer-zero/write-card.sh disk4 settings    erases nothing: only puts your settings on a card that has Astrid already
# From .env, or from the environment, all optional: WIFI_SSID and WIFI_PASSWORD (or join on the device), SSH_PUBLIC_KEY (a file; without it nobody can log in), BACKUP_REPO (you/repository: a key of its own is made for it)
set -eu; cd "$(dirname "$0")/.."; I=${IMAGE:-build/zero/astrid-zero.img} NAME=${DEVICE:-CardputerZero} HERE=${FOLDER:-cardputer-zero}; MAC=$([ "$(uname)" = Darwin ] && echo 1 || echo); umask 077
conf() { local v; v=$(printenv "$1" || true); [ -n "$v" ] || [ ! -f .env ] || v=$(sed -n "s/^$1=//p" .env | tail -1); printf %s "$v"; }
if [ -z "${1:-}" ]; then if [ -n "$MAC" ]; then diskutil list physical; else lsblk -d -o NAME,SIZE,MODEL,TRAN,RM; fi; echo "Name the card: $HERE/write-card.sh disk4"; exit; fi
N=${1#/dev/}; D=/dev/$N; [ -f "$I" ] || { echo "Build the image first: $HERE/build.sh"; exit 1; }; S=$(wc -c < "$I" | tr -d ' ')
if [ -n "$MAC" ]; then
  field() { diskutil info "$D" | sed -n "s/^ *$1: *//p"; }; [[ $N =~ ^disk[0-9]+$ ]] && [ "$(field Whole)" = Yes ] || { echo "$N is not a whole disk"; exit 1; }
  [[ $(field 'Removable Media') = Removable ]] || { echo "$N is not a memory card"; exit 1; }; size=$(field 'Disk Size' | sed 's/.*(\([0-9]*\) Bytes.*/\1/'); RAW=/dev/r$N; FAT=${D}s1; diskutil list "$D"
else
  [ "$(lsblk -dno TYPE "$D")" = disk ] && { [ "$(lsblk -dno RM "$D" | tr -d ' ')" = 1 ] || [[ $N = mmcblk* ]]; } || { echo "$N is not a memory card"; exit 1; }; [ "$(findmnt -no SOURCE / | grep -c "$D")" = 0 ] || { echo "This computer runs from $N"; exit 1; }
  size=$(lsblk -bdno SIZE "$D"); RAW=$D; [[ $N = *[0-9] ]] && FAT=${D}p1 || FAT=${D}1; lsblk "$D"
fi
if [ "${2:-}" != settings ]; then
[ "$size" -ge "$S" ] && [ "$size" -le 2100000000000 ] || { echo "$N has $size bytes: that is not a card this fits on"; exit 1; }
read -r -p "Erase everything on $N ($((size / 1000000000)) GB)? Type erase: " a; [ "$a" = erase ] || { echo "Nothing was changed."; exit 1; }
echo "Writing needs the password of this computer."; sudo -v; if [ -n "$MAC" ]; then diskutil quiet unmountDisk "$D"; else sudo umount "$D"* 2>/dev/null || true; fi
# the card stays open for writing until it was read back: otherwise macOS mounts it in between and changes it
sudo bash -c 'set -eu; exec 3> "$2"; echo "Writing, some minutes"; dd if="$1" bs=4194304 status=progress >&3; sync; echo; echo "Reading it back"; e=$(mktemp)
  [ "$(dd if="$2" bs=4194304 count="$3" 2> "$e" | openssl dgst -sha256 -r | cut -c1-64)" != "$(openssl dgst -sha256 -r "$1" | cut -c1-64)" ] || exit 0
  grep -v " records \\| bytes " "$e" || true; echo "It is not the same. Looking where, up to ten minutes. Ctrl+C ends it"
  dd if="$2" bs=4194304 count="$3" 2> /dev/null | { cmp -l - "$1" 2>&1 || true; } | head -1000000 | awk "/EOF/ { print \"The card stopped answering before the end\"; z = 1; next } { n++; b = int((\$1 - 1) / 4194304); if (!(b in s)) { s[b] = 1; k++; if (k <= 12) w = w \" \" b } } END { if (n) print n (n >= 1000000 ? \" or more\" : \"\") \" wrong bytes in \" k \" of $3 pieces of 4 MB, the first in:\" w; else if (!z) print \"This time every byte was right: the card or its contacts are not reliable\" }"; exit 1' - "$I" "$RAW" $((S / 4194304)) || { echo "The card does not hold what was written. Clean its contacts, push it in again and repeat, or take another card."; exit 1; }
fi

if [ -n "$MAC" ]; then diskutil quiet mount "$FAT" 2>/dev/null || { sleep 3; diskutil quiet mountDisk "$D" || true; }; M=$(diskutil info "$FAT" | sed -n 's/^ *Mount Point: *//p'); else sudo partprobe "$D"; sleep 2; M=$(mktemp -d); sudo mount -o "uid=$(id -u),umask=077" "$FAT" "$M"; fi
[ -n "$M" ] && [ -f "$M/cmdline.txt" ] || { echo "Written, but the card did not open for the settings. Take it out, put it in again and run this once more."; exit 1; }
A=$M/astrid; mkdir -p "$A"; made=(); if [ -n "$MAC" ]; then readlink /etc/localtime | sed 's/.*zoneinfo\///' > "$A/timezone"; else timedatectl show -p Timezone --value > "$A/timezone"; fi
w=$(conf WIFI_SSID) p=$(conf WIFI_PASSWORD)
if [ -n "$w" ] && [ "$w" != "Your network" ]; then esc() { printf %s "$1" | sed 's/\\/\\\\/g; s/^ /\\s/'; } # the way NetworkManager reads its files; the name itself goes in as numbers
  { printf '[connection]\nid=%s\ntype=wifi\n\n[wifi]\nmode=infrastructure\nssid=%s\n\n' "$(esc "$w")" "$(printf %s "$w" | od -An -v -tu1 | tr -s ' \n' ';' | sed 's/^;//')"; [ -z "$p" ] || printf '[wifi-security]\nkey-mgmt=wpa-psk\npsk=%s\n\n' "$(esc "$p")"; printf '[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n'; } > "$A/home.nmconnection"; made+=("Wi-Fi"); fi
k=$(conf SSH_PUBLIC_KEY); k=${k/#\~/$HOME}; if [ -n "$k" ]; then if grep -qE '^(ssh|ecdsa|sk)-' "$k" 2>/dev/null; then cp "$k" "$A/authorized_keys"; made+=("your SSH key"); else echo "SSH_PUBLIC_KEY should name a public key file. Going on without."; fi; fi
r=$(conf BACKUP_REPO); if [ -n "$r" ]; then [[ $r =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "BACKUP_REPO should look like you/repository"; exit 1; }
  T=$(mktemp -d); ssh-keygen -q -t ed25519 -N '' -C "Astrid $NAME" -f "$T/key"; cp "$T/key" "$A/key"; echo "$r" > "$A/repo"
  if command -v gh > /dev/null && gh repo deploy-key add "$T/key.pub" --repo "$r" --title "Astrid $NAME" --allow-write > /dev/null; then made+=("the key for $r"); else echo; echo "Add this line at https://github.com/$r/settings/keys and tick Allow write access:"; cat "$T/key.pub"; echo; fi; rm -P "$T/key" 2>/dev/null || shred -u "$T/key" 2>/dev/null || true; rm -rf "${T:?}"; fi
if [ "$NAME" = uConsole ]; then # the assistant's model: from .envllm (BASE_URL, API_KEY), the same as on the phone. Or type them in on the device
  llm() { [ ! -f .envllm ] || sed -n "s/^$1=//p" .envllm | tail -1 | tr -d "\"' \r"; }; u=$(llm BASE_URL) q=$(llm API_KEY); u=${u/\/anthropic/} # the phone speaks to MiniMax in another of its two languages
  if [[ $u =~ ^https://[A-Za-z0-9./_-]+$ && $q =~ ^[A-Za-z0-9._-]+$ ]]; then printf '{"url": "%s", "key": "%s"}' "$u" "$q" > "$A/settings.json"; made+=("the assistant's key"); else echo "No key for the assistant in .envllm: enter it on the device under System, Assistant."; fi; fi
sync; if [ -n "$MAC" ]; then diskutil quiet eject "$D"; else sudo umount "$M"; rmdir "$M"; fi; l=Astrid; for i in "${made[@]:-}"; do [ -z "$i" ] || l="$l, $i"; done; echo "Done. On the card: $l. Put it into the $NAME and switch it on; the first start takes about a minute."
