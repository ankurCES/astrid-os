#!/bin/bash
# Mac or Linux: sends the desktop to a laptop with Astrid OS and puts it in place there
#   laptop/update.sh NAME                      NAME: how ssh reaches it, such as you@astrid
#   CORE=~/Lumi-Astrid laptop/update.sh NAME   also builds the assistant from its own folder. Needs uv
#   SYSTEM=1 laptop/update.sh NAME             also updates everything from Arch. It says so when it needs that
set -euo pipefail; cd "$(dirname "$0")"; SSH=${SSH:-ssh ${1:?Which computer? For example: laptop/update.sh you@astrid}}
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT; ./pack "$T"
COPYFILE_DISABLE=1 tar $(tar --version | grep -q bsdtar && echo --no-xattrs) -C "$T" -cf - . | $SSH 'set -e; d=$(mktemp -d); trap "rm -rf $d" EXIT; tar -xmf - -C $d; trap - EXIT  # as a service, it goes on to its end also when Escape is held there meanwhile, which ends this connection
  sudo systemd-run -q --collect --pipe --wait -E HOME=/root -E SYSTEM='${SYSTEM:+1}' bash -o pipefail -c "bash $d/os/install 2>&1 | { cat; cat >/dev/null; }; e=\$?; rm -rf $d; exit \$e"
  bash /usr/lib/astrid/renewed'
