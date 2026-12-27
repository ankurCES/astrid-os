#!/bin/bash
# Copies what this device has collected to the same private GitHub repository as the phone, on a branch of its own ("zero", on the uConsole "uconsole"), and fetches the other branches, so that the big screen shows both.
# Says one word: ok, off (not set up), public (stopped: anyone could read that repository), offline or failed. The key opens this one repository and nothing else.
# Only these folders are ever added. Pictures, videos, Wi-Fi passwords and settings are elsewhere (Photos holds a list, not the pictures).
set -u; WHAT="Sound Drives Memory Photos Captures Flares"; ALL="$WHAT Words maps/streets"; H=${ASTRID_HOME:-/astrid}; V=$H/own; B=$H/sync; G=$B/repo.git; R=$(head -1 "$B/repo" 2>/dev/null); REMOTE=${REMOTE:-}; BRANCH=${ASTRID_BRANCH:-zero}; NAME=${ASTRID_NAME:-CardputerZero}
export HOME=$B GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -i $B/key -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/opt/astrid/github"
g() { git --git-dir="$G" --work-tree="$V" "$@"; }
[ -n "$R" ] && { [ -f "$B/key" ] || [ -n "$REMOTE" ]; } || { echo off; exit; }; umask 027; renice -n 10 $$ >/dev/null
if [ -z "$REMOTE" ]; then REMOTE=git@github.com:$R.git # never to a repository that anyone can read: only "not found" to a stranger will do
  case "$(curl -s -m 20 -o /dev/null -w '%{http_code}' -A AstridOS/1.0 "https://api.github.com/repos/$R")" in 404) ;; 200) echo public; exit ;; *) echo offline; exit ;; esac; fi
# a card pulled out at the wrong moment can leave git's own files empty: such a copy is put aside under the time it happened, and a new one carries on from the backup
if [ -d "$G" ] && { [ -n "$(find "$G/objects" "$G/refs" "$G/index" -type f -size 0 2>/dev/null)" ] || { g rev-parse -q --verify HEAD && ! g cat-file -e 'HEAD^{tree}'; } >/dev/null 2>&1; }; then mv "$G" "$G.damaged-$(date +%s)"; fi
[ -d "$G" ] || { git init -q --template= --bare -b $BRANCH "$G" && g config core.bare false && g config user.name "Astrid $NAME" && g config user.email $BRANCH@astrid.invalid && g config core.quotepath false && g config gc.autoDetach false && g config core.fsync committed && g config pack.windowMemory 24m && g config pack.threads 1; } || { echo failed; exit; }
find "${G:?}" -name '*.lock' -type f -delete # nothing else uses this copy, so a lock is left from a crash
g fetch -q "$REMOTE" '+refs/heads/*:refs/remotes/origin/*' 2>"$B/log" || { echo offline; exit; }
g rev-parse -q --verify HEAD >/dev/null || ! g rev-parse -q --verify origin/$BRANCH >/dev/null || g reset -q origin/$BRANCH # a new card carries on from the backup
cd "$V" || { echo failed; exit; }; for d in $WHAT; do [ -z "$(ls "$d" 2>/dev/null)" ] || g add --ignore-removal -- "$d"; done 2>>"$B/log" # what was deleted here stays in the backup
h=$(printf '# Collected by an Astrid %s\n\nIts drives, sound levels, moments and the list of its photos. The phone is on the main branch. Astrid Deck reads both.\n' "$NAME" | g hash-object -w --stdin) && g update-index --add --cacheinfo "100644,$h,README.md"
g diff --cached --quiet || g commit -q -m "Backup of $(date -u '+%Y-%m-%d %H:%M') UTC" 2>>"$B/log" || { echo failed; exit; }
[ "$(g rev-parse HEAD)" = "$(g rev-parse -q --verify origin/$BRANCH)" ] || g push -q "$REMOTE" HEAD:refs/heads/$BRANCH 2>>"$B/log" || { echo offline; exit; }
# what the other devices have collected, each in a folder of its own that only the big screen reads
for b in $(g for-each-ref --format='%(refname:lstrip=3)' refs/remotes/origin | grep -vx -e $BRANCH -e HEAD | grep -xE '[A-Za-z0-9_-]+'); do
  s=$(g rev-parse "origin/$b"); o=$H/others/$b; [ "$(cat "$o.is" 2>/dev/null)" != "$s" ] || continue; mkdir -p "$o"; have=$(for d in $ALL; do ! g cat-file -e "origin/$b:$d" 2>/dev/null || echo "$d"; done)
  [ -z "$have" ] || g archive "origin/$b" $have | tar -x -C "$o" || { echo failed; exit; }; echo "$s" > "$o.is"; done
echo "ok $(date +%s) $(g ls-files | wc -l)"
