#!/bin/bash
# Mac or Linux: makes a new version of the desktop for everybody who has Astrid OS, into out/release. "os-sys update" offers it there once it is published, which this does not do
#   laptop/release.sh NOTES      a text file with one line for each thing that is new, 1 to 10 of them
# It is signed with a key of its own (KEY=, or ~/.config/astrid-os/release). Whoever has that key can put software on all these computers, so it stays in one place, with a phrase, and never in the repository
set -euo pipefail; cd "$(dirname "$0")"; die() { echo "$*" >&2; exit 1; }; N=$(realpath "${1:?A file with what is new}"); KEY=${KEY:-~/.config/astrid-os/release} S=os/root/signers O=out/release; unset CORE  # the assistant is not given out
[ -s "$KEY" ] || die "There is no key to sign with. Make one with a phrase, and keep a copy of it somewhere safe:
  mkdir -p ${KEY%/*} && ssh-keygen -t ed25519 -C astrid-os -f $KEY"
p=$(cut -d' ' -f1,2 "$KEY.pub"); grep -qsF "$p" $S || die "This key does not count on any computer yet. Put it in, then build the image and update your own laptop:
  echo 'astrid-os namespaces=\"astrid-os-desktop\" $p' >> laptop/$S"
n=$(grep -c . "$N" || true); [ "$n" -ge 1 ] && [ "$n" -le 10 ] && ! grep -qE '.{121}' "$N" && ! LC_ALL=C grep -q '[[:cntrl:]]' "$N" || die 'What is new: 1 to 10 lines, each at most 120 letters'
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT; ./pack "$T"; mkdir -p $O; rm -f $O/astrid-desktop.*
COPYFILE_DISABLE=1 tar $(tar --version | grep -q bsdtar && echo --no-xattrs) --zstd -C "$T" -cf $O/astrid-desktop.tar.zst .
{ echo "astrid-desktop $(cat "$T/version")"; shasum -a 256 < $O/astrid-desktop.tar.zst | sed 's/^/sum /; s/ *-$//'; echo "size $(wc -c < $O/astrid-desktop.tar.zst | tr -d ' ')"; grep . "$N"; } > $O/astrid-desktop.txt
ssh-keygen -qY sign -f "$KEY" -n astrid-os-desktop $O/astrid-desktop.txt; cat $O/astrid-desktop.txt; echo "
It is in laptop/$O. To publish it for everybody:
  gh release create desktop-$(cat "$T/version") laptop/$O/astrid-desktop.* --title 'Astrid OS desktop' --notes-file '$N'"
