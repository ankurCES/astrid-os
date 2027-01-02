#!/bin/bash
# docker exec -u tess astrid-lab bash /laptop/os/door/check-door.sh
# The door in a headless sway, with small fakes for what the container does not have. Everything is copied to a folder of its own first
os=$(dirname "$(readlink -f "$0")")/..; export T=$(mktemp -d /tmp/door-XXXXXX); bad=0; jobs=()
export LANG=C.UTF-8 XDG_RUNTIME_DIR=$T/run XDG_STATE_HOME=$T/state XDG_CONFIG_HOME=$T/config WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 QT_QUICK_BACKEND=software QS_DISABLE_CRASH_HANDLER=1
mkdir -p $T/{door,lib,pam,fake,state,config/astrid,cache,sys/panel/device}; mkdir -m700 $T/run; mkdir -m500 $T/closed; cp -r $os/door/{*.qml,head.png,shaders} $T/door
sed -i 's|new Date()|new Date(2026, 0, 5, 9, 41)|; s|property bool still: false|property bool still: true|' $T/door/Door.qml        # the clock and the diamond stand still, or two pictures would differ when a minute is over between them
trap 'kill -9 ${jobs[@]} $(cat $T/*.pid) 2>/dev/null; chmod 700 $T/closed; rm -rf $T' EXIT
ok() { if eval "$2"; then echo "ok     $1"; else echo "WRONG  $1"; bad=1; fi; }
put() { sed "s|/usr/share/astrid|$T|g; s|/usr/lib/astrid|$T/lib|g; s|/var/cache/astrid-greeter|$T/cache|g; s|/etc/greetd|$T|g; s|/sys/class/backlight|$T/sys|g; $3" $os/$1 > $T/$2; chmod +x $T/$2; }
fake() { printf '#!/bin/bash\n%s\n' "$2" > $T/fake/$1; chmod +x $T/fake/$1; }
put bin/greeter lib/greeter 's/sleep 15/sleep 1/; s/-gt 15/-gt 0/'; put etc/greetd/niri.kdl niri.kdl; put bin/lock-now lib/lock-now; put bin/light lib/light; put bin/line lib/line

echo "The script that greetd starts"
fake systemd-cat 'shift 2; exec "$@"'; fake tuigreet 'echo "$@" > $T/fell'; fake sh-of-the-person 'touch $T/shell'; fake niri-session 'sleep $LONG'
fake qs '[ $MODE = broken ] && exit 255; [ $MODE = black ] && exec sleep 9; touch $XDG_RUNTIME_DIR/astrid-up; [ $MODE = crash ] && kill -SEGV $$; sleep .1'
fake niri '[ $1 = msg ] && exec kill $(cat $T/niri.pid); [ $MODE = no-gpu ] && exit 1
echo $$ > $T/niri.pid; sh -c "$(sed -n "s/^spawn-sh-at-startup \"\(.*\)\"$/\1/p" $T/niri.kdl)" & exec sleep 9'
for m in signed-in broken crash black no-gpu no-niri; do
    rm -f $T/fell; [ $m = no-niri ] && rm $T/fake/niri
    MODE=$m PATH=$T/fake:$PATH $T/lib/greeter 2>/dev/null
    [ $m = signed-in ] && ok "$m: no fallback" '[ ! -e $T/fell ]' || ok "$m: tuigreet takes over" 'grep -q "greeter session" $T/fell'
done
LONG=0 SHELL=$T/fake/sh-of-the-person PATH=$T/fake:$PATH $T/lib/greeter session >/dev/null; ok "a desktop that ends at once leaves a shell" '[ -e $T/shell ]'
rm -f $T/shell; LONG=2 SHELL=$T/fake/sh-of-the-person PATH=$T/fake:$PATH $T/lib/greeter session; ok "a desktop that worked does not" '[ ! -e $T/shell ]'

printf 'output * bg #08080a solid_color\n' > $T/sway; sway -c $T/sway 2>/dev/null & jobs+=($!)
for i in $(seq 50); do export WAYLAND_DISPLAY=$(ls $T/run | grep -E '^wayland-[0-9]+$'); [ "$WAYLAND_DISPLAY" ] && break; sleep .1; done
export SWAYSOCK=$(ls $T/run/sway-ipc*); swaymsg -q create_output; type() { wtype -s 300 $1 -k Return -s 700; }

echo "The lock, on two screens"
# instead of pam_unix a password that is "right"; pam_faillock is the real one
sed "s|/run/astrid-lock|$T/closed/tally|; s|.success=2 default=bad.  pam_unix.so nodelay|[success=3 default=ignore] pam_exec.so quiet expose_authtok $T/fake/password\nauth [default=bad] pam_deny.so|; s|/usr/lib/astrid/root/unlocked|$T/fake/unlocked|; s|/usr/lib/astrid/root/face typed|$T/fake/typed|" $os/etc/pam.d/astrid-lock > $T/pam/astrid-lock
sed "s|/usr/lib/astrid/root/face look|$T/fake/face|; s|/usr/lib/astrid/root/unlocked|$T/fake/unlocked|" $os/etc/pam.d/astrid-face > $T/pam/astrid-face; fake typed "echo x >> $T/typed"; fake face "echo x >> $T/looked; [ ! -e $T/long ] || sleep 1.5; cat $T/word; [ -e $T/mine ]"
fake unlocked "[ ! -e $T/hangs ] || exec sleep 60"; fake password "read -r p; [ ! -e $T/slow ] || sleep 1; [ \$p = right ]"; fake niri 'echo "$@" >> $T/dark'
sed -i "s|config: \"astrid-lock\"|&; configDirectory: \"$T/pam\"|; s|config: \"astrid-face\"|&; configDirectory: \"$T/pam\"|; s|/run/astrid-face/ready|$T/out/ready.json|; s/timeout: 30;/timeout: 2;/; s|/run/astrid/face.sock|$T/out/face.sock|; s/id: green; interval: 450/id: green; interval: 900/; s/id: door$/&; onWayChanged: console.log(\"way: \" + way); onSaidChanged: console.log(\"said: \" + said); onSeesChanged: console.log(\"sees: \" + sees); onUsedChanged: console.log(\"says: \" + used)/; s|/run/astrid/door/|$T/out/|; s|/run/astrid-root/|$T/out/|; s|/etc/astrid/door|$T/opened|" $T/door/lock.qml; mkdir $T/out; socat -u UNIX-LISTEN:$T/out/door.sock,fork OPEN:$T/seen,creat,append & jobs+=($!)
fake systemctl '[ $NEVER ] || { qs -p $T/door/lock.qml >> $T/lock.log 2>&1 & echo $! > $T/lock.pid; }'; ln -s $(which true) $T/fake/busctl
ask() { [ "$(qs ipc -p $T/door/lock.qml call lock $1 2>/dev/null)" = true ]; }; export -f ask; PATH=$T/fake:$PATH
rm $T/fake/{qs,niri-session}
s=$(date +%s%N); NEVER=1 $T/lib/lock-now 2>/dev/null; r=$?; ok "no lock process: says so within 4 s" '[ $r = 1 ] && [ $((($(date +%s%N) - s) / 1000000)) -lt 4000 ]'
rm -f $T/run/astrid-locked; $T/lib/lock-now; r=$?; ok "lock-now starts it and waits until it covers" '[ $r = 0 ] && ask secure'
kill -9 $(cat $T/lock.pid); rm -f $T/run/astrid-locked; sleep .3; systemctl; sleep 1.5; $T/lib/lock-now        # that one began locked, so it is without the diamond
# the word of bin/theme, put there in one step. At first there is none. Each time a picture, if somebody wants to look
day() { echo $2 > $T/w; mv $T/w $T/config/astrid/theme; sleep 1; [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/$1-$2.png; grim -g "5,700 1x1" -t ppm - | tail -c 3 | od -An -tx1 | tr -d " \n"; }
ok "by day it is light, at once, and dark again" '[ "$(day lock light)" = e6e9ef ] && [ "$(day lock dark)" = 0b0c10 ]'
ok "nothing but engage, secure and look can be asked" '[ "$(qs ipc -p $T/door/lock.qml show | grep -c function)" = 3 ]'
# the Line keeps it in this file, and puts a new one in its place each time
used() { printf %s "$1" > $T/used; mv $T/used $T/run/astrid-${2:-used}; sleep .5; grim -o HEADLESS-1 - | md5sum; }; before=$(used ""); on=$(used "Microphone on"); after=$(used "")
ok "says that something listens while it does, on a locked screen too" '[ "$on" != "$before" ] && [ "$after" = "$before" ]'
on=$(used "studio-mac is signed in here" visit); both=$(used "Microphone on"); used "" >/dev/null; after=$(used "" visit)
long=$(used "Somebody is signed in here, from an unknown machine" visit); longer=$(used "Somebody is signed in here, from an unknown machine." visit); used "" visit >/dev/null; ok "a whole sentence has room" '[ "$long" != "$longer" ]'
ok "and who is in here from outside, with it or alone" '[ "$on" != "$before" ] && [ "$both" != "$on" ] && [ "$both" != "$before" ] && [ "$after" = "$before" ]'
gold() { grim -t ppm -o HEADLESS-1 - | python3 -c 'import sys; print(sys.stdin.buffer.read().count(b"\xe2\xbd\x6c"))'; }; none=$(gold); used "studio-mac is signed in here" visit >/dev/null; in=$(gold); on=$(used "Nobody gets in" visit); shut=$(gold); used "" visit >/dev/null
ok "and that nobody gets in, which is no guest: the mark is gold only for one ($none, $in, $shut)" '[ "$on" != "$before" ] && [ $in -gt $none ] && [ $shut = $none ]'
# from outside, below the clock: the door hears that the name of who looks is on this screen, the person hears what hangs on the password. Who only asks to be let in is not shown
out() { printf %s "$2" > $T/w; mv $T/w $T/out/$1.json; }; page() { sleep 1.4; (grim -g "0,0 1280x60" -; grim -g "0,420 1280x300" -) | md5sum; }; before=$(page); late() { date +%s -d "$1"; }
out who '{"who":[{"id":"v0","name":"Phone"}],"asks":null}'; sleep 1.4; ok "while no page is open it does not even look" '[ ! -s $T/seen ]'; echo x > $T/opened; sleep 1; ok "and it hears when one is opened" 'grep -q v0 $T/seen'; out who '{"who":[],"asks":null}'; sleep 1.2; : > $T/seen
out who '{"who":[],"asks":{"id":"n1","name":"Phone","digits":"4172"}}'; asks=$(page); ok "who asks to be let in does not show on the lock, and is not told that it is seen" '[ "$asks" = "$before" ] && [ ! -s $T/seen ]'
out who '{"who":[{"id":"v1","name":"Phone"}],"asks":null}'; sleep 2.4; ok "tells the door that who looks stands on the screen, each second" '[ $(grep -cx "{\"do\":\"seen\",\"id\":\"v1\"}" $T/seen) -ge 2 ]'; out who '{"who":[],"asks":null}'
echo "Unlock with your password within 5 minutes, or Phone stays outside" > $T/out/waits; waits=$(page); shut=$(gold); echo "Unlock with your password within 5 minutes, or nothing changes for Phone" > $T/out/waits; more=$(page); rm $T/out/waits; gone=$(page)
ok "says what hangs on the password as long as root says so, in its words ($none, $shut)" '[ "$waits" != "$before" ] && [ $shut = $none ] && [ "$more" != "$waits" ] && [ "$more" != "$before" ] && [ "$gone" = "$before" ]'
# the person left the laptop open for one device: that stands there all the time, and who looks or works now, each until when. The door is told "seen" only for what stands there. Only root writes left.json, and one that is over says nothing
left() { printf '{"id":"n1","name":"Phone","window":%s,"thing":"%s","work":%s,"since":%s,"until":%s}' "${1:-7}" "${2:-Blender}" "${3:-false}" "$(late "${4:-5 seconds ago}")" "$(late "${5:-6 PM tomorrow}")"; }; put_out() { out left "$1"; }; does() { echo "{\"who\":[{\"id\":\"v${3:-3}\",\"device\":\"${4:-n1}\",\"name\":\"${5:-Phone}\",\"does\":\"$1\",\"thing\":\"$2\"}],\"asks\":null}"; }; says() { sleep 1.4; grep -a 'says: ' $T/lock.log | tail -1 | sed 's/.*says: //; s/\x1b\[[0-9;]*m//g'; }
all='"all"'; put_out "$(left)"; open_=$(page); dull=$(gold); s1=$(says); put_out "$(left "$all" "the whole screen")"; s2=$(says); out who "$(does looks Blender)"; put_out "$(left)"; s3=$(says); bright=$(gold); [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-looks.png
ok "left open: says for whom, until when and what ($s1 / $s2)" '[ "$open_" != "$before" ] && [ "$s1" = "Left open for Phone until 6:00 PM, only Blender" ] && [ "$s2" = "Left open for Phone until 6:00 PM, everything" ]'
used "Phone looks at Blender" visit >/dev/null; s4=$(says); used "Phone and 1 more are in this computer" visit >/dev/null; s5=$(says); used "" visit >/dev/null; put_out "$(left 7 Blender true)"; out who "$(does works Blender)"; s6=$(says); [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-works.png; put_out "$(left "$all" "the whole screen" true)"; out who "$(does works "the whole screen")"; s7=$(says); out who "$(does works Blender)"; s8=$(says); used "Phone works in Blender. 1 more is in this computer" visit >/dev/null; s9=$(says); used "" visit >/dev/null
ok "and who is in there now, once, with the gold mark ($s3 / $s6 / $s7, $dull, $bright)" '[ "$s3" = "Phone looks at Blender. Left open for it until 6:00 PM" ] && [ "$s4" = "$s3" ] && [ "$s5" = "$s3. Phone and 1 more are in this computer" ] && [ "$s6" = "Phone works in Blender. Left open for it until 6:00 PM" ] && [ "$s7" = "Phone works on the whole screen. Left open for it until 6:00 PM" ] && [ "$s8" = "$s6" ] && [ "$s9" = "$s6. 1 more is in this computer" ] && [ $dull = $none ] && [ $bright -gt $none ]'
out who "$(does looks Blender 4 n2 Tablet)"; put_out "$(left)"; s1=$(says); out who '{"who":[],"asks":null}'; l=""; for a in "$(left 7 Blender false "5 seconds ago" "1 second ago")" "$(left 7 Blender false "1 hour")" '{' '[]' 'null' '{}'; do put_out "$a"; l="$l$(says)"; done; rm $T/out/left.json; s2=$(says)
ok "another device is not that one, and what is over, not yet so or no such file says nothing" '[ "$s1" = "Left open for Phone until 6:00 PM, only Blender" ] && [ -z "$l$s2" ] && [ "$(page)" = "$before" ]'
put_out "$(left)"; out who "$(does looks "")"; s1=$(says); echo "Unlock with your password" > $T/out/waits; out who "$(does looks Blender)"; s2=$(says); rm $T/opened $T/out/waits; s3=$(says); ok "who has not chosen a window yet looks at this computer ($s1)" '[ "$s1" = "Phone looks at this computer. Left open for it until 6:00 PM" ]'
ok "the page is closed: nothing of all that stays there ($s2 / $s3)" '[ "$s2" = "Phone looks at Blender. Left open for it until 6:00 PM" ] && [ -z "$s3" ] && [ "$(page)" = "$before" ]'; rm $T/out/left.json; out who '{"who":[],"asks":null}'; echo x > $T/opened; sleep 1
put_out "$(left)"; out who "$(does looks Blender)"; used "Phone looks at Blender" visit >/dev/null; sleep 1; l=""; for d in works looks works looks works looks; do w="Phone works in Blender"; [ $d = works ] || w="Phone looks at Blender"; out who "$(does $d Blender)"; printf %s "$w" > $T/used; mv $T/used $T/run/astrid-visit; sleep .27; s=$(grep -a 'says: ' $T/lock.log | tail -1 | sed 's/.*says: //; s/\x1b\[[0-9;]*m//g'); [ "$s" = "$w. Left open for it until 6:00 PM" ] || l="$l$s / "; done
ok "one who begins to work, or stops, is named once from the first moment ($l)" '[ -z "$l" ]'; rm $T/out/left.json; out who '{"who":[],"asks":null}'; used "" visit >/dev/null; sleep 1; since=$(stat -c %y $T/run/astrid-locked)
type wrong; [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-wrong.png; ok "a wrong password keeps it locked" 'ask secure'
kill -9 $(cat $T/lock.pid); sleep .3; systemctl; sleep 1.5; ok "the next process locks again by itself, and the time since when stays" 'ask secure && [ "$(stat -c %y $T/run/astrid-locked)" = "$since" ]'
# an engine that has closed its socket leaves the file there
may() (WAYLAND_DISPLAY=$1; eval "$(sed -n "/^ExecCondition=/{s///; s|%t|\$XDG_RUNTIME_DIR|; s|[^ ]*socat|${2:-&}|; p}" $os/units/user/astrid-lock.service)" 2>/dev/null); python3 -c 'import socket, sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' $T/run/gone
ok "it is started again while the engine listens, and not once that has gone" 'grep -q "^Restart=always" $os/units/user/astrid-lock.service && may $WAYLAND_DISPLAY && ! may gone'
ok "also when what asks for the engine is not there, or cannot run" 'may $WAYLAND_DISPLAY /none/socat && may $WAYLAND_DISPLAY false'
touch $T/slow; wtype -s 300 right -k Return -s 100; ask engage; sleep 1.5; rm $T/slow; ok "locked again while the right one is being checked: stays locked" 'ask secure'
rm -f $T/dark; sleep 2.5; ok "nobody there: the screens go dark" 'grep -q power-off-monitors $T/dark'
type right; ok "the right one opens, even without a folder for the count" '! ask secure && [ ! -s $T/run/astrid-locked ]'
$T/lib/lock-now; touch $T/hangs; type right; sleep 5; rm $T/hangs; ok "also when root's part, which only listens, hangs" '! ask secure'
out who '{"who":[{"id":"v2","name":"Phone"}]}'; sleep 2; out who '{"who":[]}'; ok "an open screen: the lock says no longer that somebody was seen" '! grep -q v2 $T/seen'
chmod 700 $T/closed; $T/lib/lock-now; for i in 1 2 3 4 5; do type wrong; done; type right; ok "after five wrong ones also the right one waits" 'ask secure && [ -s $T/run/astrid-locked ]'
rm $T/closed/tally/*; type right; ok "and opens later" '! ask secure'
# the face, beside the password. What looks is a fake: it writes down that it was asked, says what stands in "word", and "mine" makes it a yes
rm -f $T/opened $T/looked $T/typed; echo "Not sure that this is you" > $T/word; again() { kill -9 $(cat $T/lock.pid); sleep .3; systemctl; sleep 1.5; }; enter() { wtype -s 300 -k Return -s ${1:-1700}; }; sees() { grep -a 'sees: ' $T/lock.log | tail -1 | sed 's/.*sees: //; s/\x1b\[[0-9;]*m//g'; }; asked() { [ -e $T/looked ]; }; logs() { grep -a "$1: " $T/lock.log | tail -${2:-1} | sed "s/.*$1: //; s/\x1b\[[0-9;]*m//g" | xargs; }; till() { for i in $(seq 40); do [ "$(logs way)" = $1 ] && return; sleep .05; done; return 1; }
$T/lib/lock-now; enter; ok "nobody has a face here: Enter asks for none" '! asked && ask secure && [ "$(sees)" = "Type your password" ]'; out ready '{}'; sleep 1; enter; ok "and says how to get one, where there is a camera for it" '! asked && sees | grep -q "^No face is saved yet.*face unlock"'; [ -z "$PICS" ] || grim $PICS/lock-noface.png; out ready '{"1000": 1}'; sleep 1; [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-face.png
again; $T/lib/lock-now; sleep 1; ok "the lock that just came does not look: whoever locked it still sits there" '! asked'
touch $T/long; enter 400; s1=$(sees); [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-looks.png; sleep 1.6; s2=$(sees); rm $T/long; ok "Enter looks, says so, and somebody else does not get in ($s1 / $s2)" 'asked && ask secure && [ "$s1" = "Looking for you" ] && [ "$s2" = "Not sure that this is you" ]'
type wrong; ok "a wrong password does not count as one" '[ ! -e $T/typed ]'
touch $T/mine; rm $T/looked; out ready '{}'; sleep .5; enter; ok "forgotten: not even asked" '! asked && ask secure'; out ready '{"1000": 1}'; sleep .5; enter; ok "the right face opens, and is no password" '! ask secure && [ ! -s $T/run/astrid-locked ] && [ ! -e $T/typed ]'
$T/lib/lock-now look; sleep .3; ok "look locks nothing" '! ask secure'; $T/lib/lock-now; $T/lib/lock-now look; sleep 1.7; ok "and opens what is locked, as after the lid" '! ask secure'
rm $T/looked; $T/lib/lock-now; sleep 2.6; asked && s1=early || s1=; wtype -k Escape; sleep 1.8; ok "dark, and somebody comes back: it looks by itself $s1" '[ -z "$s1" ] && ! ask secure'
$T/lib/lock-now; enter 100; till yes; s1=$?; ask engage; sleep 1.5; ok "locked again while it is green: stays locked" '[ $s1 = 0 ] && ask secure'; touch $T/long; enter 300; ask engage; sleep 2.6; ok "locked again while it looks: stays locked" 'ask secure'
enter 200; type right; ok "the password while it looks: open at once, and it counts as typed" '! ask secure && [ -e $T/typed ]'; $T/lib/lock-now; sleep 2; ok "that look opens nothing later" 'ask secure'; rm $T/long $T/looked
again; echo "Unlock with your password within 5 minutes, or nothing changes" > $T/out/waits; rm -f $T/looked; $T/lib/lock-now; enter; before=$(page); ok "something waits for the password: the face is not asked" '! asked && ask secure'; rm $T/out/waits; after=$(page); enter; ok "and what waits stands there, also without a page for devices, until it is over" '[ "$before" != "$after" ] && ! ask secure'
# the password is there whatever the camera does: what was typed before and while it looks is not lost, a wrong one makes it look, and its words stay
rm $T/mine $T/looked; touch $T/long; $T/lib/lock-now; wtype -s 300 ri -k Escape -s 100 -k Return -s 300 ri -s 2400 ght -k Return -s 700; ok "typed while it looks and is turned away: every letter counts" 'asked && ! ask secure'; rm $T/long $T/looked
$T/lib/lock-now; type wrong; sleep 1.6; ok "a wrong password: it looks who that is, and says both ($(logs said) / $(sees))" 'asked && ask secure && [ "$(logs said)" = "Wrong password" ] && [ "$(sees)" = "Not sure that this is you" ]'; touch $T/mine; type wrong; sleep 1.2; ok "and the right face opens then" '! ask secure'; rm $T/mine
# what the service shows beside PAM is only a picture: nothing in it opens anything, and without it all is the same
printf '{"watch": true}\nnothing\n{"pic":7,"at":"x"}\n{"pic":"data:image/png;base64,AAAA","at":[1]}\n{"is":"yes"}\n' > $T/shows; socat UNIX-LISTEN:$T/out/face.sock,fork SYSTEM:"read -r a; echo \"\$a\" >> $T/watch; cat $T/shows; sleep 2" & jobs+=($!); sleep .3; touch $T/long; $T/lib/lock-now; enter 500; s1=$(logs way); [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/lock-watch.png; sleep 3; s2=$(logs way); rm $T/long
ok "asks for the picture, and a yes in there opens nothing ($s1, $s2)" '[ "$s1" = yes ] && [ "$s2" = rest ] && grep -qx "{\"do\":\"watch\"}" $T/watch && ask secure'; type right; ok "the password does" '! ask secure'
cp $T/door/Head.qml $T/head; for h in 'Nothing { at all' 'import QtQuick
Item { Component.onCompleted: nothing.at.all() }'; do again; echo "$h" > $T/door/Head.qml; $T/lib/lock-now; sleep .5; type wrong; sleep 1.6; ok "a diamond that is broken: it covers" 'ask secure'; type right; ok "and the password opens" '! ask secure'; done; cp $T/head $T/door/Head.qml; again
out ready '{}'; echo x > $T/opened; $T/lib/lock-now; type right
# what hangs behind the windows, here one color: it is a picture and nothing else. The lock covers and opens with it, without it, with one that is broken, and a second one that had to lock again leaves it out
mkdir -p $T/wallpaper $T/run/astrid; art() { printf 'import QtQuick\nRectangle { property var thing; property bool day; property real t; property real there; color: "%s" }\n' "$1" > $T/wallpaper/${2:-Living}.qml; }; corner() { grim -g "5,700 1x1" -t ppm - | tail -c 3 | od -An -tx1 | tr -d " \n"; }; 
again; art '#ff0000'; echo '{"png":"/none"}' > $T/run/astrid/wallpaper.json; $T/lib/lock-now; sleep .5; s1=$(corner); again; s2=$(corner); ok "the wallpaper is behind the lock ($s1), and not behind one that began locked" '[ "$s1" != 0b0c10 ] && [ "$s2" = 0b0c10 ] && ask secure'; type right; ok "that one opens too" '! ask secure'; $T/lib/lock-now; sleep .5; s1=$(corner); ok "and the next lock has it again ($s1)" '[ "$s1" != 0b0c10 ] && ask secure'; type right
again; art '#'; echo '{{{' > $T/w; mv $T/w $T/run/astrid/wallpaper.json; $T/lib/lock-now; s1=$(corner); type right; ok "a word about it that nobody can read" '[ "$s1" = 0b0c10 ] && ! ask secure'
echo '{"png":"/none"}' > $T/run/astrid/wallpaper.json; echo 'Nothing { at all' > $T/wallpaper/Living.qml; $T/lib/lock-now; s1=$(corner); type wrong; ok "a wallpaper that is broken" '[ "$s1" = 0b0c10 ] && ask secure'; type right; ok "and the right one opens there as well" '! ask secure'
# of glass there is a light behind it, and it is as little trusted
again; echo '{{{' > $T/run/astrid/wallpaper.json; art '#00ff00' Glow; l=""; for k in "light glass" "dark glass" light dark; do echo "$k" > $T/w; mv $T/w $T/config/astrid/theme; $T/lib/lock-now; sleep .5; l="$l $(corner)"; type right; done; ok "the light of the glass is behind the lock ($l)" '[ "$l" = " 00ff00 00ff00 e6e9ef 0b0c10" ]'
echo 'dark glass' > $T/config/astrid/theme; $T/lib/lock-now; sleep .5; again; s1=$(corner); ok "not behind one that began locked" '[ "$s1" = 0b0c10 ] && ask secure'; type right; again; echo 'Nothing { at all' > $T/wallpaper/Glow.qml; $T/lib/lock-now; sleep .5; s1=$(corner); type wrong; ok "a light that is broken" '[ "$s1" = 0b0c10 ] && ask secure'; type right; ok "and that one opens" '! ask secure'; rm $T/config/astrid/theme; rm -r $T/wallpaper $T/run/astrid
kill -9 $(cat $T/lock.pid)

echo "The sign-in"
cat > $T/greetd.py <<'P'
import json, socket, struct, sys, time    # a small greetd. Its "cancel" takes a while, as the real one may, and the first right password ends in an error of its own
s = socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); s.listen(1); c = s.accept()[0]; f = c.makefile("rb"); signed = False; right = 0
def say(**o): b = json.dumps(o).encode(); c.sendall(struct.pack("=I", len(b)) + b)
while h := f.read(4):
    m = json.loads(f.read(struct.unpack("=I", h)[0])); t = m["type"]; print(t, m.get("username") or m.get("cmd") or "", flush=True)
    if t == "create_session": say(type="auth_message", auth_message_type="secret", auth_message="Password: ")
    elif t == "post_auth_message_response":
        ok = m["response"] == "right"; right += ok; signed = right == 2; say(type="success") if signed else say(type="error", error_type="error" if ok else "auth_error", description="")
    elif t == "cancel_session": time.sleep(.3); say(type="success")
    elif t == "start_session": say(type="success") if signed else say(type="error", error_type="error", description="not ready")
P
greet() { rm -f $T/run/astrid-up; timeout 22 qs -p $T/door/greet.qml >> $T/greet.log 2>&1 & g=$!; sleep 2; }
greet; wait $g; ok "without greetd it gives up" '[ $? != 0 ]'
sed -i "s|/usr/lib/astrid/uses|$T/lib/uses|; s|/var/lib/astrid/theme|$T/config/astrid/theme|" $T/door/greet.qml; printf '#!/bin/sh\nexec tail -n1 -F %s\n' $T/visits > $T/lib/uses; chmod +x $T/lib/uses; echo '{"visit":""}' > $T/visits
fake systemctl 'echo "$@" > $T/ended'
export GREETD_SOCK=$T/greetd.sock; greet; [ -z "$PICS" ] || grim -o HEADLESS-1 $PICS/greet.png; wtype -s 300 -k Tab -s 100 -k Return -s 100 -M shift -k Tab -m shift; ok "Restart by keyboard" 'grep -qx reboot $T/ended'
type any; wait $g; r=$?; ok "a greetd that does not answer: gives up" '[ $r != 0 ] && [ $r != 124 ]'
python3 $T/greetd.py $GREETD_SOCK > $T/said & jobs+=($!); sleep .3
greet; ok "says that it is on the screen" '[ -s $T/run/astrid-up ]'
ok "it too goes by the day" '[ "$(day greet light)" = e6e9ef ] && [ "$(day greet dark)" = 0b0c10 ]'
look() { echo "{\"visit\":\"$1\",\"nobody\":\"$2\"}" >> $T/visits; sleep 1.3; grim -o HEADLESS-1 - | md5sum; }; before=$(look ""); on=$(look "studio-mac is signed in here"); after=$(look "")
ok "says who is in here already" '[ "$on" != "$before" ] && [ "$after" = "$before" ]'
# the keys are on one of the two screens, and the people show there. Without a graphics chip the same picture comes out a shade different each time
all() { grim -s .25 -t ppm $T/$1; }; same() { python3 -c 'import sys; a, b = (open(f, "rb").read() for f in sys.argv[1:]); sys.exit(len(a) != len(b) or any(abs(x - y) > 9 for x, y in zip(a, b)))' $T/$1 $T/$2; }
all a; wtype -s 300 -k Return; sleep .8; all b; [ -z "$PICS" ] || grim $PICS/greet-people.png; wtype -s 300 -k Escape; sleep .8; all c; ok "Enter shows who there is, and Escape the diamond again" '! same a b && same a c'
none=$(gold); on=$(look "" "Everybody is out: somebody unknown"); shut=$(gold); both=$(look "studio-mac is signed in here" "Everybody is out: somebody unknown"); look "" >/dev/null; ok "and that nobody gets in ($none, $shut)" '[ "$on" != "$before" ] && [ "$both" != "$on" ] && [ $shut = $none ]'
wtype -s 300 wrong -k Return -s 60 right -k Return -s 1500 right -k Return -s 300; wait $g; r=$?
ok "a wrong password, at once the right one, an error, and once more: signed in" '[ $r = 0 ] && [ "$(cut -d_ -f1 $T/said | xargs)" = "create post cancel create post cancel create post start" ]'
ok "the name comes from the list of accounts and is kept" 'grep -qx "create_session $(id -un)" $T/said && [ "$(cat $T/state/last)" = "$(id -un)" ]'

echo "Brightness and the Line"
echo enabled > $T/sys/panel/device/enabled; echo 96000 > $T/sys/panel/max_brightness; rm $T/fake/busctl; fake busctl 'echo $9 > $T/sys/$8/brightness'
raw() { echo $1 > $T/sys/panel/brightness; $T/lib/light $2; cat $T/sys/panel/brightness; }
ok "small steps in the dark, never black" '[ "$(for i in 96000 1115 960; do raw $i down; done | xargs)" = "86642 960 960" ] && [ $(raw 0 up) = 1115 ] && [ $(raw 9 0%) = 960 ]'
$T/lib/light "5; x" 2>/dev/null; ok "refuses anything else" '[ $? = 2 ]'
$T/lib/line state; ok "the Line is not there: quiet, and 1" '[ $? = 1 ]'
mkdir $T/run/astrid; socat UNIX-LISTEN:$T/run/astrid/line.sock EXEC:'head -1' & sleep .2; ok "one command, whatever is in the words" '[ "$($T/lib/line ask "a
stop" "*")" = "ask a stop *" ]'
[ $bad = 0 ] && echo "All good" || { cat $T/lock.log $T/greet.log; exit 1; }
