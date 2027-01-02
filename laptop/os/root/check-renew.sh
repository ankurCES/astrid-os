#!/bin/bash
# Tries root/renew with a server of its own, keys made for this and a desktop that only leaves a mark: what is not signed, older, or not what was signed never gets in. On a laptop with Astrid OS, or as root in a container: bash root/check-renew.sh
set -euo pipefail; cd "$(dirname "$0")"; W='' T=$(mktemp -d); trap 'kill $W 2>/dev/null || true; rm -rf "${T:?}"' EXIT; no() { echo "FAILED: $*"; exit 1; }
mkdir -p "$T"/{root,www,p/os,usr}; sed "s#/usr/share/astrid/version#$T/usr/version#; s#^  systemd-run .*#  echo later >> $T/log;;#" renew > "$T/root/renew"; grep -q "$T/log" "$T/root/renew" || no 'the check does not fit root/renew any more'
for k in ours other; do ssh-keygen -qt ed25519 -N '' -C t -f "$T/$k"; done
python3 -m http.server -d "$T/www" -b 127.0.0.1 8097 >/dev/null 2>&1 & W=$!; export ASTRID_RELEASES=http://127.0.0.1:8097; for _ in {1..50}; do curl -s $ASTRID_RELEASES >/dev/null && break; sleep .1; done
look() { c=0; o=$(bash "$T/root/renew" look 2>&1) || c=$?; }
give() { printf 'astrid-desktop %s\nsum %s\nsize 9\nNew: a tour\n' "$1" "$(sha256sum < "$T/www/astrid-desktop.tar.zst" | cut -c1-64)" > "$T/www/astrid-desktop.txt"; rm -f "$T/www/astrid-desktop.txt.sig"; ssh-keygen -qY sign -f "$T/${2:-ours}" -n "${3:-astrid-os-desktop}" "$T/www/astrid-desktop.txt" 2>/dev/null; }
printf '#!/bin/bash\necho "installed $SYSTEM $LATER $HOME" >> %s/log\n' "$T" > "$T/p/os/install"; tar -C "$T/p" --zstd -cf "$T/www/astrid-desktop.tar.zst" .
give 202701020000; look; [ "$c$o" = 0 ] || no "without keys it asks somebody: $o"
echo "astrid-os namespaces=\"astrid-os-desktop\" $(cut -d' ' -f1,2 "$T/ours.pub")" > "$T/root/signers"; look; [ $c = 0 ] && [ "$(head -1 <<< "$o")" = 'astrid-desktop 202701020000' ] && grep -q '^New: a tour$' <<< "$o" || no "a good one: $c $o"
echo 202701020000 > "$T/usr/version"; look; [ "$c$o" = 0 ] || no "the same again: $o"; echo 202701030000 > "$T/usr/version"; look; [ "$c$o" = 0 ] || no "an older one: $o"; echo 202612310000 > "$T/usr/version"
give 202701020000 other; look; [ $c = 1 ] && grep -q 'not from who makes it' <<< "$o" || no "signed by somebody else: $c $o"
give 202701020000 ours git; look; [ $c = 1 ] || no 'our key, for something else'; give 202701020000; sed -i 's/a tour/a toll/' "$T/www/astrid-desktop.txt"; look; [ $c = 1 ] || no 'changed after it was signed'
give 202701020000; sum=$(sed -n 's/^sum //p' "$T/www/astrid-desktop.txt"); bash "$T/root/renew" put "$sum" >/dev/null && [ "$(cat "$T/log")" = "installed 1 1 /root
later" ] || no "it is not put in place: $(cat "$T/log")"
rm "$T/log"; echo x >> "$T/www/astrid-desktop.tar.zst"; ! bash "$T/root/renew" put "$sum" > "$T/o" && grep -q 'not what was signed' "$T/o" && [ ! -e "$T/log" ] || no 'something else than what was signed gets in'
rm "$T"/www/*; look; [ "$c$o" = 0 ] || no "nothing was given out yet: $c $o"; kill $W; sleep .3; look; [ $c = 1 ] && grep -q 'does not answer' <<< "$o" || no "nobody answers: $c $o"
! ls /var/tmp/astrid-new.* >/dev/null 2>&1 || no 'it leaves something behind'; echo 'New versions of the desktop: all good'
