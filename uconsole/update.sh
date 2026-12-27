#!/bin/bash
# Brings a uConsole that runs already to what is in this folder, over the network. What it has collected, your keys and your settings stay. update.sh [HOST] (default astrid-uconsole.local; it needs your ssh key on the card, see write-card.sh)
set -eu; HERE=$(cd "$(dirname "$0")" && pwd); H=pi@${1:-astrid-uconsole.local}; W=$(dirname "$HERE")/build/uconsole; go() { ssh ${SSH_OPTIONS:-} -o BatchMode=yes "$H" "$@"; }
go true; "$HERE/build.sh" files; want=$(grep -v '^#' "$HERE/stage/00-astrid/00-packages-nr" | tr '\n' ' ')
rsync -rlptz --delete --rsync-path='sudo rsync' -e "ssh ${SSH_OPTIONS:-} -o BatchMode=yes" "$W/files/" "$H:/var/lib/astrid-update/" # stays there, so that the next time only what has changed goes over
go "sudo want='$want' bash -s" <<'R'
set -eu; export DEBIAN_FRONTEND=noninteractive; N=/opt/astrid.new; A=/opt/astrid; rm -rf "${N:?}"; cp -R /var/lib/astrid-update $N
miss=$(for p in $want; do dpkg-query -Wf '${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || echo "$p"; done)
if [ -n "$miss" ]; then echo "Installing: "$miss; printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod 755 /usr/sbin/policy-rc.d; trap 'rm -f /usr/sbin/policy-rc.d' EXIT; apt-get -qq update; apt-get -qq install -y --no-install-recommends $miss > /var/log/astrid-update.log 2>&1 || { tail -5 /var/log/astrid-update.log; exit 1; }; rm -f /usr/sbin/policy-rc.d; fi
chown -R root:root $N; chmod -R u=rwX,go=rX $N; [ ! -d $A/freefall ] || mv $A/freefall $N/opt/astrid/freefall; same=$(for f in deck.sh light.sh; do cmp -s $A/$f $N/opt/astrid/$f || echo no; done; cmp -s /etc/systemd/system/astrid-screen.service $N/units/astrid-screen.service || echo no)
mv $A $A.old; mv $N/opt/astrid $A; cp -R $N/etc/. /etc/; install -m 644 $N/units/*.service /etc/systemd/system/; rm -rf "${N:?}"
bash $A/setup.sh; rm -rf "${A:?}.old"; systemctl daemon-reload; udevadm control --reload; systemd-tmpfiles --create /etc/tmpfiles.d/astrid.conf; sync; systemctl restart astrid-harness astrid
if [ -n "$same" ]; then systemctl restart astrid-screen; else pkill -u pi -f '^python3 app.py' || true; fi # the open programs stay when only the Deck is new
nft -f $A/local.nft; for s in /run/user/1000/sway-ipc.1000.$(pgrep -f '^/usr/bin/sway --config /opt/astrid' | head -1).sock; do [ ! -S "$s" ] || runuser -u pi -- swaymsg -q -s "$s" reload || true; done # keys and rules, without closing a program
sleep 6; systemctl is-active astrid astrid-harness astrid-screen
R
echo 'Updated.'
