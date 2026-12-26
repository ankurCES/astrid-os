# Backs up what the phone has collected to one private GitHub repository, and brings it back. usage: now | back
# git works on the very files the screens read, at the same paths, so a copy of the repository is all the screens need. The phone's own key opens this repository and nothing else.
# Only these five folders are ever added. Keys, passwords, chats, pictures and settings are elsewhere (Photos holds a list, not the pictures), and are also shut out by the list of exclusions below.
WHAT="Sound Drives Memory Photos Words maps/streets"; V=${VAULT:-/var/vault}; B=$V/Backup; G=$B/repo.git; R=$(cat $B/repo /etc/vela/backup-repo 2>/dev/null | head -1)
export HOME=$B PATH=/usr/bin:/bin:/usr/sbin:/sbin:/run/backup/bin LD_LIBRARY_PATH=/run/backup/lib GIT_CONFIG_NOSYSTEM=1 GIT_SSH_COMMAND="dbclient -i $B/key -o BatchMode=yes" GIT_TERMINAL_PROMPT=0
g() { git --git-dir=$G --work-tree=$V "$@"; }
[ -n "$R" ] && [ -f $B/key ] && command -v git >/dev/null || { echo off; exit; }
if [ -z "$REMOTE" ]; then REMOTE=git@github.com:$R.git # never to a repository that anyone can read: only "not found" to a stranger will do
  a=$(busybox wget -q -T 20 -S -O /dev/null --header "user-agent: AstridOS/1.0" https://api.github.com/repos/$R 2>&1); case "$a" in *" 404"*) ;; *" 200"*) echo public; exit ;; *) echo offline; exit ;; esac; fi
# a crash can leave git's own files empty, and then every try fails: such a copy is put aside, and a new one carries on from the backup
if [ -d $G ] && { [ -n "$(find $G/objects $G/refs $G/index -type f -size 0 2>/dev/null)" ] || { g rev-parse -q --verify HEAD && ! g cat-file -e 'HEAD^{tree}'; } >/dev/null 2>&1; }; then rm -rf $G.damaged; mv $G $G.damaged; fi
[ -d $G ] || { git init -q --template= --bare -b main $G && g config core.bare false && g config user.name "Astrid phone" && g config user.email phone@astrid.invalid && g config core.quotepath false && g config gc.autoDetach false && g config core.fsync committed || { echo failed; exit; }; }
mkdir -p $G/info; printf '/*\n!/Sound/\n!/Drives/\n!/Memory/\n!/Photos/\n!/Words/\n!/maps/\n/maps/*\n!/maps/streets/\n*.new\n' > $G/info/exclude
g fetch -q $REMOTE main:refs/remotes/origin/main 2>$B/log; g rev-parse -q --verify HEAD >/dev/null || if g rev-parse -q --verify origin/main >/dev/null; then g reset -q origin/main; else grep -q "find remote ref" $B/log || { echo offline; exit; }; fi # a new or emptied phone carries on from the backup; only an empty repository gets a first commit
case "$1" in
now)
  cd $V; for d in $WHAT; do [ -d $d ] && g add --ignore-removal -- $d; done 2>>$B/log # what was deleted here stays in the backup
  h=$(g hash-object -w --stdin < $B/README.md) && g update-index --add --cacheinfo 100644,$h,README.md; n=$(g diff --cached --name-only | wc -l)
  [ $n -eq 0 ] || g commit -q -m "Backup of $(date -u '+%Y-%m-%d %H:%M') UTC" 2>>$B/log || { echo failed; exit; }
  if [ "$(g rev-parse HEAD)" != "$(g rev-parse -q --verify origin/main)" ]; then g push -q $REMOTE HEAD:refs/heads/main 2>>$B/log && g update-ref refs/remotes/origin/main HEAD || { echo offline; exit; }; fi
  echo "ok $(date +%s) $(g ls-files | wc -l) $(g ls-files -z -- $WHAT | (cd $V; xargs -0 stat -c %s 2>/dev/null) | awk '{s+=$1} END {print s+0}')" | tee $B/last ;;
back)
  cd $V; n=$(g ls-files -d -- $WHAT | wc -l); g ls-files -d -z -- $WHAT | g checkout-index -z --stdin 2>>$B/log && echo back $n || echo failed ;;
esac
