#!/bin/bash
# Mac or Linux: sends the desktop to a laptop with Astrid OS and puts it in place there
#   laptop/update.sh NAME                      NAME: how ssh reaches it, such as you@astrid
#   CORE=~/Lumi-Astrid laptop/update.sh NAME   also builds the assistant from its own folder. Needs uv
#   SYSTEM=1 laptop/update.sh NAME             also updates everything from Arch. It says so when it needs that
set -euo pipefail; cd "$(dirname "$0")"; SSH=${SSH:-ssh ${1:?Which computer? For example: laptop/update.sh you@astrid}}
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT; ./pack "$T"
COPYFILE_DISABLE=1 tar $(tar --version | grep -q bsdtar && echo --no-xattrs) -C "$T" -cf - . | $SSH 'set -e; d=$(mktemp -d); trap "rm -rf $d" EXIT; tar -xmf - -C $d; trap - EXIT  # as a service, it goes on to its end also when Escape is held there meanwhile, which ends this connection
  sudo systemd-run -q --collect --pipe --wait -E HOME=/root -E SYSTEM='${SYSTEM:+1}' bash -o pipefail -c "bash $d/os/install 2>&1 | { cat; cat >/dev/null; }; e=\$?; rm -rf $d; exit \$e"
  systemctl --user daemon-reload; for u in astrid astrid-shell astrid-wallpaper astrid-lock astrid-guest.path astrid-idle astrid-flares; do systemctl --user is-active -q graphical-session.target && systemctl --user restart $u; done
  systemctl --user try-restart astrid-pieces-view astrid-sheets; sleep 1; systemctl --user try-restart astrid-pieces; ! systemctl --user is-active -q astrid-sheets-view || echo "Open windows for mail, files, notes and code stay the old ones until the last of them is closed"
  p=$(pgrep -o -u $(id -u) -f "^niri --session") && case $(readlink /proc/$p/exe) in *deleted\)) for i in 1 2 3 4 5; do /usr/lib/astrid/line say "Astrid OS is new. Sign out and in when it suits you" >/dev/null && break; sleep 1; done;; esac; true'  # one after the other: each card knows from the other which are open, and what reads for the sheets hears that from their window. The last words are for whoever sits there
