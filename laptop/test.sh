#!/bin/bash
# Installs the image in a virtual machine, starts what it installed and looks inside: laptop/test.sh IMAGE. Linux with KVM and Docker or Podman; about three minutes
# HOLD=1 keeps the virtual machine for an hour after a failure, for a look inside
# KEEP=1 keeps the installed disk next to the image and starts from it the next time. The desktop needs a graphics chip: the first one of this computer draws for it
# PACK=folder that laptop/pack filled is put onto the installed system before the desktop is tried, as update.sh does it. A new installation is made with its installer
# START=1 tries what test-start.sh says instead of the desktop: an image for everybody, Secure Boot, a new version of the desktop, and a change that does not start. RELEASE=out/release that laptop/release.sh filled, with the key for it in the pack or the image
# It signs in with a key pair of its own that only the virtual machine is told about. Nothing outside its container is touched
set -euo pipefail
if [ -z "${INSIDE:-}" ]; then I=$(realpath "$1"); D=$(command -v docker || command -v podman)
  exec $D run --rm --device /dev/kvm --device /dev/dri -e INSIDE=1 -e KEEP="${KEEP:-}" ${PACK:+-v "$(realpath "$PACK"):/pack:ro"} -e HOLD="${HOLD:-}" -e SKIP_SECURE="${SKIP_SECURE:-}" ${START:+-e START=1 -v "$(realpath "$(dirname "$0")/test-start.sh"):/t2:ro"} ${RELEASE:+-v "$(realpath "$RELEASE"):/rel:ro"} -v "$(realpath "$0"):/t:ro" -v "$I:/i.iso:ro" -v "$(dirname "$I"):/out" -v astrid-pacman:/var/cache/pacman/pkg docker.io/library/archlinux:latest bash /t; fi
pacman -Syu --noconfirm --needed qemu-system-x86 qemu-hw-display-virtio-{gpu,gpu-gl,vga,vga-gl} qemu-ui-{opengl,egl-headless} mesa vulkan-intel qemu-img edk2-ovmf swtpm openssh socat >/dev/null 2>&1 || { echo 'The tools for the test did not install'; exit 1; }
T=$([ -n "${KEEP:-}" ] && mkdir -p /out/keep && echo /out/keep || mktemp -d) V=/usr/share/edk2-ovmf/x64 Q=''; cd $T; DISK=d.qcow2; [ -e installed ] || { rm -rf ./*; mkdir tpm; qemu-img create -qf qcow2 d.qcow2 60G; cp $V/OVMF_VARS.4m.fd vars; ssh-keygen -qt ed25519 -N '' -C test -f key; }; b() { base64 -w0; }
FW="-machine q35 -drive if=pflash,format=raw,readonly=on,file=$V/OVMF_CODE.4m.fd"; [ -z "${START:-}" ] || FW="-machine q35,smm=on -global driver=cfi.pflash01,property=secure,value=on -drive if=pflash,format=raw,readonly=on,file=$V/OVMF_CODE.secboot.4m.fd"
vm() { swtpm socket --tpm2 --tpmstate dir=tpm --ctrl type=unixio,path=tpm.sock -d
  qemu-system-x86_64 -enable-kvm -cpu host -smp 8 -m 8G $FW -drive if=pflash,format=raw,file=vars -drive file=$DISK,if=virtio,cache=unsafe,discard=unmap \
    -chardev socket,id=c,path=tpm.sock -tpmdev emulator,id=t,chardev=c -device tpm-tis,tpmdev=t -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2299-:22 -vga none -device virtio-vga-gl -display egl-headless,rendernode=/dev/dri/renderD128 -no-reboot -serial file:serial$1 -monitor unix:mon,server,nowait \
    -smbios "type=11,value=io.systemd.credential.binary:tmpfiles.extra=$2" "${@:3}" & Q=$!; }
r() { ssh -i key -p 2299 -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=3 "$@"; }
no() { echo "FAILED: $*"; for f in serial?; do tail -n 20 $f | cut -c1-200; done; [ -z "${HOLD:-}" ] || sleep 3600; exit 1; }
up() { for _ in $(seq 50); do r $1@127.0.0.1 true 2>/dev/null && return; kill -0 $Q 2>/dev/null || break; sleep 1; done; no "no answer from $1"; }
# an image for everybody has no key, and its installer asks nothing about one. So the test comes in by a way that the installer does not see
K=("w+ /root/.ssh/authorized_keys - - - - $(cat key.pub)") D2=('f+ /etc/nftables.d/test.nft 0644 root root - tcp dport 22 accept') yes=y; e() { printf '%s\\n\n' "$@" | b; }
[ -z "${START:-}" ] || { K=('f+ /etc/ssh/sshd_config.d/05-test.conf 0644 root root - AuthorizedKeysFile /etc/ssh/test_keys' "f+ /etc/ssh/test_keys 0644 root root - $(cat key.pub)") yes=''; D2+=("${K[@]}" 'f+ /etc/sudoers.d/zz-test 0440 root root - tess ALL=(ALL:ALL) NOPASSWD: ALL'); }
if [ ! -e installed ]; then vm 1 "$(e "${K[@]}")" -cdrom /i.iso; up root; echo "the stick starts: ok ($SECONDS s)"
# the disk is not empty but holds another encrypted system, which is even open: like a computer that was in use
r root@127.0.0.1 'set -e; sgdisk -o -n1:0:+2G -n2:0:0 /dev/vda >/dev/null; udevadm settle; printf old-phrase | cryptsetup luksFormat -q --pbkdf pbkdf2 --pbkdf-force-iterations 1000 /dev/vda2 -; printf old-phrase | cryptsetup open --key-file - /dev/vda2 old; mkfs.fat /dev/vda1 >/dev/null; mkfs.btrfs -q /dev/mapper/old; mkdir -p /run/old; mount /dev/mapper/old /run/old' || no 'could not make a used disk'
[ ! -e /pack/astrid-install ] || r root@127.0.0.1 'cat > /usr/local/bin/astrid-install' < /pack/astrid-install
# answered like a person does: the keyboard (with START first one that does not exist), ERASE, name, password twice, phrase twice, computer's name, yes to the other computer, Enter
printf '%s\n' "${START:+nothing}" ${START:+uk} ERASE tess test-password test-password 'a long test phrase' 'a long test phrase' astrid-test ${yes:+y} '' | TERM=linux r -tt root@127.0.0.1 astrid-install > install.log 2>&1 || true
grep -q 'Done: Astrid OS is on this' install.log || { tr '\r' '\n' < install.log | grep -v % | tail -30; no 'the installer stopped'; }
grep -q 'opens its disk by itself' install.log || no 'the security chip was not used'; echo "installed: ok ($SECONDS s)"; for _ in $(seq 20); do kill -0 $Q 2>/dev/null || break; sleep 1; done; ! kill -0 $Q 2>/dev/null || no 'it did not restart'; cp vars vars0; cp -r tpm tpm0; touch installed; else cp vars0 vars; rm -rf tpm; cp -r tpm0 tpm; fi
qemu-img create -qf qcow2 -b d.qcow2 -F qcow2 run.qcow2; DISK=run.qcow2
# the test may come in through a door in the firewall that the installed system does not have by itself
vm 2 "$(e "${D2[@]}")" ${START:+-action reboot=reset}; up tess; echo "starts and opens its own disk: ok ($SECONDS s)"
r tess@127.0.0.1 'set -eE; trap "echo FAILED at: \$BASH_COMMAND" ERR; no() { echo "FAILED: $*"; exit 1; }
  for _ in $(seq 20); do s=$(systemctl is-system-running || true); [ $s = starting ] || break; sleep 1; done; [ $s = running ] || { systemctl --failed --no-legend; no "the system is $s"; }
  findmnt -no FSTYPE,OPTIONS / | grep -q "btrfs.*subvol=/@" || no "root"; sudo -n cryptsetup status astrid | grep -q LUKS2 || no "not encrypted"; sudo test -d /.snapshots/first/usr || no "no first snapshot"
  systemctl is-active -q greetd NetworkManager tailscaled sshd nftables || no "a service is missing"; [ "$(sudo nft list ruleset | grep -c "policy drop")" = 1 ] || no "firewall"
  sudo nft list ruleset | grep -v "tcp dport 22 accept" | grep dport; [ ! -e /etc/nftables.d/stick.nft ] && [ ! -e /etc/ssh/sshd_config.d/10-stick.conf ] || no "left over from the stick"
  c=$(sudo sshd -T 2>&1 || true); [ "$(grep -ciE "^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin) no" <<< "$c")" = 3 ] || no "SSH settings: $(head -c 300 <<< "$c")"; sudo passwd -S root | grep -q " L " || no "root has a password"; for f in niri/config.kdl greetd/niri.kdl; do niri validate -c /etc/$f 2>/dev/null || { niri validate -c /etc/$f 2>&1 | tail -4; no "the desktop settings: $f"; }; done; [ ! -e ~/.config/niri/config.kdl ] || no "old desktop settings"; for u in astrid-shell astrid-lock astrid-idle; do systemctl --user is-enabled -q $u || no "$u is off"; done; systemctl is-active -q astrid-root.socket || no "the root helper"; os-sys states | head -3; [ -s ~/Astrid/AGENTS.md ] || no "Astrid has no folder"; [ ! -e /setup ] || no "left over from the image"; sudo ls /var/log/journal/*/system.journal >/dev/null || no "no log is kept"; [ ! -e /etc/systemd/logind.conf.d/do-not-suspend.conf ] || no "it would never sleep"; getent hosts archlinux.org >/dev/null || no "names are not found"; sudo pacman -Syu --noconfirm --noprogressbar >/dev/null || no "packages cannot be fetched"; [ "$(pacman-key --list-keys 2>/dev/null | grep -c ^pub)" -gt 3 ] || no "Arch keys"; ! id -nG | grep -qwE "input|video" || no "programs could read every key"; id -nG; sudo ls /boot; niri --version; qs --version; du -shx --exclude=home / 2>/dev/null | cut -f1; systemd-analyze | head -1' || no 'something in the installed system'
# from here on somebody sits at the computer: real key presses, and a picture of each step
hmp() { printf '%s\n' "$*" | socat - unix-connect:mon >/dev/null; }
# This test must be nobody who came in from outside, or the Line would name it all the time and the held Escape would put it out. So the machine itself calls here for each command:
# a line with the command, then what the command reads; back comes what it prints, and in a last line its errors and how it ended
t() { local o e c=; o=$(mktemp); { base64 -w0 <<< "$*"; echo; cat; } | socat -t 9999 - tcp-listen:2300,bind=127.0.0.1,reuseport > $o || true; read -r e c < <(tail -n 1 $o) || true; head -n -1 $o | head -c -1; base64 -d <<< "${e#.}" >&2; rm $o; return ${c:-255}; }
calls() { r tess@127.0.0.1 'cat > /tmp/calls; u=$(id -u); sudo systemd-run -q --unit=test-calls --uid=tess --working-directory=/home/tess -E HOME=/home/tess -E XDG_RUNTIME_DIR=/run/user/$u -E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$u/bus bash /tmp/calls' <<'END'
one() { local c n=0 e; read -r c && [ "$c" ] || return 0; e=$(mktemp /tmp/call.XXXX); bash -c "$(base64 -d <<< "$c")" 2> $e || n=$?; printf '\n.%s %s\n' "$(base64 -w0 $e)" $n; rm $e; }
for i in 1 2 3 4; do while sleep .1; do { one <&3 >&3 3>&-; } 3<>/dev/tcp/10.0.2.2/2300; done 2>/dev/null & done; wait
END
}
calls
shot() { sleep 1; t "sudo -u ${2:-tess} env XDG_RUNTIME_DIR=/run/user/\$(id -u ${2:-tess}) WAYLAND_DISPLAY=wayland-1 grim -" > /out/test-$1.png || echo "no picture of $1"; }
types() { local i c; for ((i = 0; i < ${#1}; i++)); do c=${1:i:1}; case $c in ' ') c=spc;; -) c=minus;; /) c=slash;; esac; hmp sendkey $c; sleep .06; done; [ -n "${2-}" ] || hmp sendkey ret; }        # a second word: without Enter
wait() { local i; for i in $(seq 40); do t "$2" >/dev/null 2>&1 && return; sleep .5; done; shot failed; no "$1"; }
line() { t "/usr/lib/astrid/line state | jq -e '$1'" >/dev/null 2>&1; }; isline() { wait "$1" "/usr/lib/astrid/line state | jq -e '$2'"; }
# the compressed memory is set up anew in more than one try: udev looks at the device as soon as it is free, and it is busy then
[ ! -d /pack ] || { n=$(r tess@127.0.0.1 'sudo ls /.snapshots'); tar -C /pack -cf - . | r tess@127.0.0.1 'mkdir p && tar -xf - -C p && sudo bash p/os/install && rm -rf p && systemctl --user daemon-reload && sudo sh -c "systemctl stop dev-zram0.swap systemd-zram-setup@zram0; for i in 1 2 3 4; do echo 1 > /sys/block/zram0/reset && systemctl start dev-zram0.swap && exit; sleep .5; done; exit 1" 2>/dev/null && sudo systemctl restart greetd' || no 'the update'; ! t 'sudo ls -d /tmp/tmp.*' 2>/dev/null || no 'the update left something in /tmp'; [ "$(t 'sudo ls /.snapshots')" != "$n" ] || no 'the update kept no state to go back to'; echo "updated: ok ($SECONDS s)"; }
wait 'the sign-in does not show' 'sudo sh -c "ls /run/user/*/astrid-up"'; shot 1-signin greeter; types test-password
wait 'nobody is signed in' 'systemctl --user is-active astrid-shell astrid-lock astrid-idle astrid-flares && /usr/lib/astrid/line state'; shot 2-desktop; echo "signed in at the keyboard: ok ($SECONDS s)"
[ -z "${START:-}" ] || { . /t2; exit; }
# the field, as the engine tells it to the shell: what is open rests at its place, one thing is in the middle, nothing lies over another
t 'pacman -Q niri | grep -q "^niri 1:"' || no 'the window engine is not ours'
t 'fc-match "Schibsted Grotesk" | grep -q Schibsted && fc-list | grep -q noto-cjk' || no 'the desktop does not find its fonts'
t '[ "$(command -v firefox)" = /usr/local/bin/firefox ] && [ "$(readlink -f "$(command -v astrid-first)")" = /usr/lib/astrid/astrid-first ] && gio mime x-scheme-handler/https | grep -q firefox && grep -qx "Exec=/usr/local/bin/firefox %u" /usr/local/share/applications/firefox.desktop' || no 'Firefox or the way to Tailscale does not start through ours'
J='.FieldChanged as $f | $f.flares[] | select(.things != []) | .middle as $m | .things | length == $n and ([.[] | select(.id | IN($m[])).number] | sort) == $mid and [$f.moving, $f.names] == [false, $names]
  and ([range(length) as $i | range($i) as $j | [.[$i, $j].rect]] | all(. as [$a, $b] | $a.x + $a.width <= $b.x or $b.x + $b.width <= $a.x or $a.y + $a.height <= $b.y or $b.y + $b.height <= $a.y))'
field() { wait "the field: $1" "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); timeout .5 niri msg --json event-stream | grep -m1 FieldChanged | jq -e --argjson n $2 --argjson mid '$3' --argjson names ${4:-false} '$J'"; }  # HOW MANY, the numbers IN THE MIDDLE, names shown
isline 'nobody shows the first steps' '.tour == "hello"'; hmp sendkey esc; wait 'Escape does not end them for good' '[ -e ~/.config/astrid/first-done ]'; hmp sendkey meta_l-t; field 'the first program is not in the middle' 1 '[1]'; hmp sendkey meta_l-t; field 'Super+T' 2 '[2]'; hmp sendkey meta_l-t; field 'three programs' 3 '[3]'; hmp sendkey meta_l-1; field 'Super+1' 3 '[1]'; hmp sendkey meta_l-tab; field 'Super+Tab' 3 '[3]'; hmp sendkey meta_l-ret; field 'Super+Return' 3 '[1,3]'
hmp sendkey meta_l 4000; field 'Super held does not show the names' 3 '[1,3]' true; shot field; field 'the names stay' 3 '[1,3]'; hmp sendkey meta_l-ret; field 'Super+Return again' 3 '[3]'; hmp sendkey meta_l-w; field 'Super+W' 2 '[1]'; hmp sendkey meta_l-w; field 'the last one' 1 '[2]'; echo "one in the middle, the others at rest: ok ($SECONDS s)"
# the world, with no device connected yet: Super+Z twice, and Escape leads back to the window. In a picture that a program takes the world is black, so there is none here
far() { wait "$1" "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); timeout .5 niri msg --json event-stream | grep -m1 FieldChanged | jq -e '.FieldChanged | [.distance, .moving] == [$2, false]'"; }
hmp sendkey meta_l-z; hmp sendkey meta_l-z; far 'Super+Z twice does not lead to the world' 2; wait 'no picture of the world' 'systemctl --user is-active -q astrid-world-view && systemctl is-active -q astrid-world'; hmp sendkey esc; far 'Escape does not lead back to the window' 0
t '! journalctl --user -b -u astrid-world-view --no-pager | grep "ERROR\|WARN scene" && ! sudo journalctl -b -u astrid-world --no-pager | grep -A12 Traceback' || no 'a fault in the log of the world'; echo "to the world and back, with nothing connected: ok ($SECONDS s)"
# something new came: what the units write down reaches the Line of the person, who is another user. The question is taken away again
of='sudo systemd-run -q --pipe --wait -p User=astrid-world -p UMask=0077 -E PYTHONPATH=/usr/share/astrid/world -E PYTHONDONTWRITEBYTECODE=1 python3 -'
t "$of" <<< 'import cut; cut.begin(); cut.HOME = "/home/.astrid-world"; cut.yours("cable.cardputer-02CD", "cardputer", "Cardputer 02CD", 0)' || no 'nothing can be written down for the Line'; isline 'the Line does not say that something new is here' '.say | test("Is it yours")'; shot new
t "$of" <<< 'import cut; cut.HOME = "/home/.astrid-world"; cut.write("yours", {})' && t 'systemctl --user restart astrid-shell'; wait 'the Line is not back' '/usr/lib/astrid/line state'; echo "the Line says what is new in the world: ok ($SECONDS s)"
t '! [ -x /opt/astrid/core/bin/astrid ] || tr "\0" "\n" < /proc/$(systemctl --user show astrid.service -p MainPID --value)/environ | grep -qx ASTRID_ASK_BEFORE_SENDING=1' || no 'Astrid does not ask before she sends something out'
# mail, files, notes and code: the clerk answers and opens a window, the mail service starts in its cage and nobody of the person's gets anything from it, Firefox has our part, and Flathub is known without a network
t '[ "$(sudo stat -c "%a %U" /home/.astrid-mail)" = "700 astrid-mail" ] && ! ls /home/.astrid-mail 2>/dev/null && python3 -c "
import json, socket
s = socket.socket(socket.AF_UNIX); s.settimeout(20); s.connect(\"/run/astrid/mail.sock\"); s.sendall(b\"{\\\"do\\\": \\\"letter\\\", \\\"draft\\\": \\\"1\\\"}\\n\"); r = json.loads(s.makefile().readline()); assert \"error\" in r, r" && systemctl is-active -q astrid-mail.service' || no 'the mail service'
t 'systemctl --user is-active -q astrid-sheets.socket && [ -s /usr/share/astrid/shell/code.ttf ] && { sheet find quartz >/dev/null 2>&1; systemctl --user is-active -q astrid-sheets.service; }' || no 'the clerk of the sheets'
t 'python3 -m zipfile -t /usr/lib/firefox/browser/extensions/web@astrid.xpi >/dev/null && python3 -m zipfile -t /usr/lib/mozilla/extensions/{ec8030f7-c20a-464f-9b0e-13a3a9e97384}/music@astrid.xpi >/dev/null && export $(systemctl --user show-environment | grep ^NIRI_SOCKET) && [ "$(music state)" = "Nothing plays" ] && systemctl --user is-active -q astrid-wallpaper.service && [ -s /usr/lib/mozilla/native-messaging-hosts/astrid_web.json ] && python3 -c "import json; p = json.load(open(\"/etc/firefox/policies/policies.json\"))[\"policies\"][\"Preferences\"]; assert p[\"dom.fullscreen.keyboard_lock.enabled\"][\"Value\"] is False" && [ -s ~/.config/gtk-4.0/gtk.css ]' || no 'our part of Firefox, or our look for the programs of others'
wait 'Flathub is not known' 'flatpak remotes --system --columns=name | grep -qx flathub'; echo "mail, windows for work, browser, Flathub: ok ($SECONDS s)"
# the islands, and both themes: with keys alone, seen by the engine, GTK programs and the shell, and kept
hmp sendkey meta_l-a; isline 'Super+A does not open the quick actions' '.island == "right"'; shot quick; hmp sendkey esc; isline 'Escape does not close them' '.island == ""'
tone() { wait "$1" "export XDG_RUNTIME_DIR=/run/user/\$(id -u) \$(systemctl --user show-environment | grep ^WAYLAND_DISPLAY=); [ \"\$(gsettings get org.gnome.desktop.interface color-scheme)\" = \"'prefer-$2'\" ] && v=\$(grim -t ppm -g '4,4 1x1' - | tail -c 1 | od -An -tu1) && [ \$v $3 128 ]"; }
t '/usr/lib/astrid/theme light' || no 'the light theme'; tone 'the desktop is not light' light -gt; shot light; t '/usr/lib/astrid/theme dark' || no 'the dark theme'; tone 'the desktop is not dark again' dark -lt; echo "islands, light and dark: ok ($SECONDS s)"
# glass: the engine takes its settings, there is light behind it, also where no wallpaper hangs, and without glass the ground is plain again
behind() { wait "$1" "export XDG_RUNTIME_DIR=/run/user/\$(id -u) \$(systemctl --user show-environment | grep ^WAYLAND_DISPLAY=); [ \"\$(grim -t ppm -g '4,4 1x1' - | tail -c 3 | od -An -tx1 | tr -d ' ')\" $2 0b0c10 ]"; }
t '/usr/lib/astrid/theme glass on && niri validate -c /etc/niri/config.kdl && [ "$(/usr/lib/astrid/theme glass get)" = on ]' || no 'glass'; behind 'no light behind the glass' '!='; t 'foot -T Clear sleep 5 > /dev/null 2>&1 &' ; shot glass; t 'wallpaper off'; sleep 2; behind 'no light without a wallpaper' '!='; t '/usr/lib/astrid/theme glass off'; behind 'the ground is not plain again' '='; wait 'the light goes on for nobody' '! systemctl --user is-active -q astrid-wallpaper.service'; t 'wallpaper on' ; wait 'the wallpaper does not come back' 'systemctl --user is-active -q astrid-wallpaper.service'; echo "glass: ok ($SECONDS s)"
# the sheets people work in: each kind opens in a window under its name, says what stands there and leaves no fault in the clerk's log
t 'mkdir -p ~/work/app ~/Documents && cd ~/work/app && printf "def two(): return 1 + 1\n" > two.py && git init -q && git add . && git -c user.name=t -c user.email=t@example.org commit -qm "First" && printf "def two(): return 3 - 1\n" > two.py && sheet add Shopping "a quartz needle" >/dev/null' || no 'a project and a note'
sheet() { t "sheet open $1 && sheet read $1" > sheet.log 2>&1 && grep -q "$3" sheet.log || { cat sheet.log; no "the sheet $1"; }; wait "no window for $1" "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); niri msg --json windows | jq -e 'any(.[]; .app_id == \"astrid-sheet\" and (.title | test(\"$2\")))'"; shot "sheet-${4}"; t 'export $(systemctl --user show-environment | grep ^NIRI_SOCKET); for i in $(niri msg --json windows | jq ".[] | select(.app_id == \"astrid-sheet\").id"); do niri msg action close-window --id $i; done'; }  # ADDRESS, its window's name, a word in it, the picture's name
sheet mail: '^Mail$' '[Cc]onnect' mail; sheet '~/work' '^work' app files; sheet notes: 'Notes' Shopping notes; sheet '"find:quartz needle"' '^Everything$' Shopping find; sheet '~/work/app#changes' '^Changes$' '3 - 1' project; sheet '~/work/app/two.py:1' 'two.py' 'def two' code; sheet machines: '^Your list$' 'Begin one' machines
# a film from a page: the chip of this machine draws it without a window, words and a real thing
t 'mkdir -p ~/Astrid/f && cd ~/Astrid/f && reel look /usr/share/astrid/skills/film/examples/words.html a.png --at 4 && reel look /usr/share/astrid/skills/film/examples/cup.html b.png --at 3 && [ $(stat -c %s b.png) -gt 300000 ]' > reel.log 2>&1 || { tail -5 reel.log; no 'a film from a page'; }; echo "films from pages: ok ($SECONDS s)"
t '[ "$(git config --system init.defaultBranch)" = main ] && [ -x /usr/lib/astrid/git-key ] && [ -z "$(ls /usr/lib/astrid /usr/lib/astrid/root | grep -E "^check-(flares|halt|hands|root|who|polkit)")" ] && ! journalctl --user -u astrid-sheets --no-pager | grep -A12 Traceback' || no 'a fault in the log of the sheets, or git does not have our settings'
t '[ "$(systemctl show -P Triggers astrid-out.path)" = astrid-held.service ]' || no 'a held Escape would wait behind the start that the firewall gives'
t '! timeout 9 mpv --vo=null --ao=null --idle=no --length=.1 av://lavfi:anullsrc 2>&1 | grep "Error parsing"' || no 'mpv does not understand our settings'
echo "mail, files, notes, search, a project, code, machines in their windows, $(t 'awk "/^Pss:/ {s += \$2} END {print int(s / 1024)}" /proc/$(systemctl --user show astrid-sheets -p MainPID --value)/smaps_rollup') MB behind them: ok ($SECONDS s)"
# Astrid's hand: she types in the window with the gold frame, a key of the person takes it from her at once and does not land in it, and Escape held for a second stops everything she does, also while the Line and her core hang
hand() { t "export XDG_RUNTIME_DIR=/run/user/\$(id -u) \$(systemctl --user show-environment | grep -E '^(NIRI_SOCKET|WAYLAND_DISPLAY)='); $1"; }
got() { t 'wc -c < /tmp/typed'; }; core() { t 'systemctl --user show astrid.service -p MainPID --value'; }
long="desk type --terminal $(printf 'a%.0s' {1..900})"
hand "niri msg action spawn -- foot -a ear sh -c 'stty raw -echo; exec cat > /tmp/typed'"; wait 'no window for her' 'test -e /tmp/typed'; sleep 1; hand 'desk front ear' || no 'she does not get a window'
hand 'wtype -s 500 no'; [ "$(got)" = 0 ] || no 'somebody types without a hold'; hand 'desk type --terminal yes'; [ "$(got)" = 3 ] || no "she cannot type: $(got)"
hand "$long" > hand.log 2>&1 & A=$!; sleep 3; hmp sendkey q; c=0; builtin wait $A || c=$?; n=$(got); sleep 1; grep -q 'took over' hand.log && [ $c = 1 ] && [ "$n" -gt 3 ] && [ "$n" = "$(got)" ] && t '! grep -q q /tmp/typed' || { cat hand.log; no "the first key does not take the window from her: $c, $n letters, then $(got)"; }
sleep 2.5; hand "$long" > hand.log 2>&1 & A=$!; sleep 3; p=$(core); t "pkill -STOP -f '[s]hell/shell.qml'; kill -STOP $p"; hmp sendkey esc 1200; sleep 4; c=0; builtin wait $A || c=$?; n=$(got); sleep 1; t 'pkill -CONT -f "[s]hell/shell.qml"' || true
[ $c != 0 ] && [ "$n" = "$(got)" ] && [ "$(core)" != "$p" ] && t '! pgrep -x "wtype|desk" && systemctl --user is-active -q astrid.service' || no "Escape does not stop her: $c, $n letters, then $(got), core $p, then $(core)"
hand 'desk type --terminal yes' && [ "$(got)" = $((n + 3)) ] || no 'she cannot work again afterwards'; t 'pkill -x cat'; echo "the person comes first, and Escape stops her: ok ($SECONDS s)"
# the page for the phone of the person: all its parts are there, and it is closed until somebody opens it
t 'systemctl is-enabled -q astrid-door.socket && ! systemctl is-active -q astrid-door.socket && [ ! -e /etc/astrid/door ] && systemctl --user is-active -q astrid-guest.path && for p in coreelements app pipewire va; do [ -e /usr/lib/astrid/eye/libgst$p.so ] || exit 1; done' || no 'the page for the phone is not closed, or a part of it is missing'
# somebody signs in from outside: the Line says so, Escape held for a second puts them out, and nobody gets in until somebody here allows it
# With it a container that publishes a port to a network outside, a shell in a container, and a Tailscale that hangs just then
t 'sudo bash -es' <<'END' || no 'the container for the test'
wire() { ip netns add $1; ip link add $2 type veth peer name eth0 netns $1; ip addr add 10.9.$3.1/24 dev $2; ip link set $2 up; ip -n $1 addr add 10.9.$3.2/24 dev eth0; ip -n $1 link set eth0 up; ip -n $1 route add default via 10.9.$3.1; }
wire box podman9 9; wire cafe cafe9 8; sysctl -q net.ipv4.ip_forward=1; nft 'table ip box { chain in { type nat hook prerouting priority dstnat; iifname "cafe9" tcp dport 8090 dnat to 10.9.9.2:8090; }; }'
systemd-run -qG --unit=box ip netns exec box python3 -m http.server 8090; cp /usr/bin/sleep /tmp/sshd-session; systemd-run -qG --unit=boxed unshare -pf --kill-child /tmp/sshd-session 900; pkill -STOP -x tailscaled
END
port='sudo ip netns exec cafe curl -sfm 2 10.9.8.1:8090'; wait 'the port of the container' "$port"
r tess@127.0.0.1 'sleep 60' & A=$!; isline 'nobody says who is here' '.say | test("is signed in here")'; shot visit; b=$(date +%s%N); hmp sendkey esc 1200; builtin wait $A || true; n=$((($(date +%s%N) - b) / 1000000))
[ $n -gt 900 ] && [ $n -lt 2000 ] || no "a shell from outside ended $n ms after Escape went down"; ! r tess@127.0.0.1 true 2>/dev/null || no 'who was put out comes in again'
! t "$port" >/dev/null || no 'the port of a container stays open'; t 'systemctl is-active -q boxed' || no 'a shell of the person in a container was ended'
t 'sudo systemctl restart tailscaled'; wait 'Tailscale answers from outside again' 'sudo tailscale debug prefs | grep -q "ShieldsUp\": true"'
hmp sendkey meta_l-spc; isline 'the Line does not say how to let in again' '.hits[0][0] == "Nobody gets in. Let in again"'; hmp sendkey ret; isline 'it does not ask' .pending; shot nobody; ! r tess@127.0.0.1 true 2>/dev/null || no 'a question lets somebody in'
hmp sendkey meta_l-y 1500; up tess; wait 'the container stays shut' "$port"; t 'sudo sh -c "nft delete table ip box; systemctl stop box boxed; ip netns del box; ip netns del cafe"'; echo "everybody is out $n ms after Escape went down, and in again: ok ($SECONDS s)"
# a device of the person's may work here, and go on behind the lock in one window. What its keys would do comes from a stand-in for the door: no phone is here, and nobody is signed in to Tailscale
t 'sudo sh -c "mkdir -p /run/astrid/door /home/.astrid-guests; echo https://test/ > /etc/astrid/door; cat > /home/.astrid-guests/guests.json"' <<< '[{"id": "nTest", "name": "Phone", "passkey": "x", "key": "x", "since": 1, "counts": true, "ask": false, "work": false}]'
t 'cat > /tmp/phone.py' <<'END'
import glob, json, os, socket, time
p = '/run/astrid/door/hand.sock'; os.path.exists(p) and os.unlink(p); s = socket.socket(socket.AF_UNIX); s.bind(p); s.listen(); os.chmod(p, 0o666)
def engine(o): n = socket.socket(socket.AF_UNIX); n.connect(glob.glob('/run/user/*/niri*.sock')[0]); n.sendall(json.dumps(o).encode() + b'\n'); return json.loads(n.makefile().readline())['Ok']
ear = next(w['id'] for w in engine('Windows')['Windows'] if w['app_id'] == 'ear'); engine({'Action': {'Field': {'what': 'guest'}}}); c = s.accept()[0]
def say(**w): c.sendall(json.dumps(w | {'t': time.clock_gettime_ns(time.CLOCK_MONOTONIC) // 10**6}).encode() + b'\n')
say(guest={'device': 'nTest', 'name': 'Phone', 'window': ear}); open('/run/astrid/door/who.json', 'w').write(json.dumps({'who': [{'id': 'v1', 'device': 'nTest', 'name': 'Phone', 'does': 'works', 'thing': 'Terminal', 'since': int(time.time())}], 'asks': None}))
while True: say(text='a'); time.sleep(.05)
END
shut='[ -s /run/user/$(id -u)/astrid-locked ]' left='[ -e /run/astrid-root/left.json ]' works='grep -q "\"work\": true" /home/.astrid-guests/guests.json'
words() { hmp sendkey meta_l-spc; isline 'the Line does not open' .open; types "$1" "${2-}"; }; yes() { isline "no question to $1" .pending; sleep .5; hmp sendkey meta_l-y 1500; wait "it does not lock to $1" "$shut"; }; back() { sleep 1; types test-password; wait 'the password does not open' "! $shut"; }
words 'let phone work here'; yes 'let a device work'; ! t "$works" || no 'a device may work before the password'; back; wait 'a device may not work after the password' "$works"
hand "niri msg action spawn -- foot -a ear sh -c 'stty raw -echo; exec cat > /tmp/typed'"; sleep 2
leave() { words 'leave it open for phone' -; isline 'no row that it may also work' '.hits[1][0] | test("also work")'; hmp sendkey down; sleep .2; hmp sendkey ret; yes 'leave it open'; wait 'it is not left open' "$left"; }
leave; back; wait 'it stays left open when somebody is back' "! $left"
leave; t 'systemctl show -p Wants --value sleep.target | grep -qw astrid-sleep.service && sudo systemctl start astrid-sleep' || no 'nothing ends it before the laptop sleeps'; wait 'it stays left open when the laptop goes to sleep' "! $left"; t "$shut" || no 'it opens before it sleeps'; back
escape() { # WHERE: the phone types all the time. Its last letter comes before Escape was held for long, and none after that
  local b n; t ': > /tmp/typed; sudo systemd-run -qG --unit=phone python3 /tmp/phone.py'; wait "no letter of the phone arrives $1" '[ $(wc -c < /tmp/typed) -gt 20 ]'; b=$(t 'date +%s%N'); hmp sendkey esc 1200; sleep 4; n=$(got); late=$((($(t 'date -r /tmp/typed +%s%N') - b) / 1000000))
  sleep 1; [ "$n" = "$(got)" ] && [ $late -lt 1000 ] && t "[ -e /etc/astrid/nobody ] && ! $left" || no "the phone works on $1 although Escape was held: $late ms, $n letters, then $(got)"; t 'sudo sh -c "systemctl stop phone; rm -f /run/astrid/door/who.json"' || true; }
leave; escape 'behind the lock'; t "$shut" || no 'a held Escape opens the lock'; back; a=$late; words '' ; isline 'it does not ask' .pending; hmp sendkey meta_l-y 1500; wait 'nobody gets in again' '[ ! -e /etc/astrid/nobody ]'
sleep 1; escape 'at the open screen'; words ''; isline 'it does not ask' .pending; hmp sendkey meta_l-y 1500; wait 'nobody gets in again' '[ ! -e /etc/astrid/nobody ]'
t 'pkill -x cat; sudo sh -c "systemctl stop astrid-door.socket astrid-door; rm -f /etc/astrid/door /home/.astrid-guests/guests.json /run/astrid/door/hand.sock /tmp/phone.py"'; echo "a device works only after a yes and the password, goes on behind the lock, and its last letter comes $a and $late ms after Escape went down: ok ($SECONDS s)"
# what buys, pays, sends or deletes: Astrid finds it by its name, and it is pressed only after the person has held Super+Y. All else she presses at once
t 'cat > /tmp/shop.py' <<'END'
import gi; gi.require_version('Gtk', '4.0'); from gi.repository import Gtk
def on(a):
    w = Gtk.ApplicationWindow(application=a, title='Shop'); b = Gtk.Box(spacing=9, margin_top=99, margin_start=99); w.set_child(b)
    for n in ('Export', 'Pay now'): x = Gtk.Button(label=n); x.connect('clicked', lambda x: open('/tmp/pressed', 'a').write(x.get_label() + '\n')); b.append(x)
    w.present()
a = Gtk.Application(application_id='org.test.Shop'); a.connect('activate', on); a.run()
END
pressed() { local p; p=$(t 'cat /tmp/pressed 2>/dev/null | tr "\n" ,'); [ "$p" = "$1" ] || { cat hand.log; no "pressed: $p and not $1"; }; }
hand 'niri msg action spawn -- python3 /tmp/shop.py'; wait 'no shop' "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); niri msg --json windows | jq -e 'any(.[]; .title == \"Shop\")'"; sleep 2.5; hand 'desk front Shop && desk names' > hand.log 2>&1 || true; grep -q 'button "Pay now"' hand.log || { cat hand.log; no 'she does not learn the names of the buttons'; }
hand 'desk do "press Export"' > hand.log 2>&1 || true; pressed Export,
hand 'desk do "press Pay now"' > hand.log 2>&1 & A=$!; isline 'she does not ask before she pays' .pending; shot stop; hmp sendkey esc 1300; c=0; builtin wait $A || c=$?; [ $c != 0 ] || no 'a no counts as done'; pressed Export,; sleep 3
hand 'desk do "press Pay now"' > hand.log 2>&1 & A=$!; isline 'she does not ask again' .pending; sleep .5; hmp sendkey meta_l-y 1500; c=0; builtin wait $A || c=$?; [ $c = 0 ] || { cat hand.log; no "a yes does not press: $c"; }; pressed 'Export,Pay now,'
hand 'desk show Export' >/dev/null || no 'no gold frame'; shot frame; t 'pkill -f "[s]hop.py"'; echo "Astrid pays only after a yes: ok ($SECONDS s)"
# a piece that brings a page of its own: from its file to its picture, in its walls and with what this installation has
t 'printf %s\\n "# piece 1" "root = Box(\"Green\", {}, {})" "--- page" "<style>html{background:#00aa55}</style>" > /tmp/Green.piece && piece add /tmp/Green.piece && piece open Green' >/dev/null || no 'a piece from a file'
wait 'no box in its walls' "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); niri msg -j windows | jq -e 'any(.[]; .title == \"Green\")' && ls /sys/fs/cgroup/user.slice/user-*.slice/*/*/astrid-box-*.scope"; sleep 1; hmp sendkey meta_l-1  # it came by itself, so it rests until it is called
wait 'the page of a box does not show' "export XDG_RUNTIME_DIR=/run/user/\$(id -u) \$(systemctl --user show-environment | grep -E '^(NIRI_SOCKET|WAYLAND_DISPLAY)='); [ \$(grim -t ppm -g \"\$(niri msg -j outputs | jq -r '.[].logical | \"\(.width / 2 | floor),\(.height / 2 | floor)\"') 1x1\" - | tail -c 3 | od -An -tx1 | tr -d ' ') = 00aa55 ]"; shot box; t 'piece throw Green' >/dev/null || no 'throw a piece away'
wait 'a box stays after its piece is gone' '! ls -d /sys/fs/cgroup/user.slice/user-*.slice/*/*/astrid-box-*.scope'; echo "a page in a box: ok ($SECONDS s)"
says() { isline "the closed Line does not say \"$1\"" ".say == \"$1\""; }
# what must not cost anything: Super+W while something runs in a terminal, one wrong word in the person's own settings, a shell that hangs
open() { wait "$1" "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); [ \$(niri msg --json windows | jq length) = $2 ]"; }
hmp sendkey meta_l-t; open 'Super+T' 2; types 'sleep 99'; hmp sendkey meta_l-w; says 'sleep is still running. Super+W again closes it'; open 'Super+W closed a terminal with a program in it' 2; hmp sendkey meta_l-w; open 'Super+W twice' 1
t 'mkdir -p ~/.config/astrid && cd ~/.config/astrid && printf "binds {\n    Mod+G { spwan \"foot\"; }\n}\n" > niri.kdl && /usr/lib/astrid/own-settings && niri validate 2>/dev/null && rm niri.kdl.wrong' || no 'a wrong word in the own settings'; says 'A mistake in niri.kdl, line 2: Your settings there are not used. See ~/.config/astrid/niri.kdl.wrong'
t 'systemctl --user kill -s STOP astrid-shell'; hmp sendkey meta_l-spc; wait 'a shell that hangs stays' '/usr/lib/astrid/line state'; echo "asks before it closes, starts with a mistake, ends a shell that hangs: ok ($SECONDS s)"
# whoever takes from a camera or a microphone, the closed Line says it: the person's own program, root with a device of its own as in a container, a recorder that calls itself a loudspeaker, one that goes past PipeWire
t 'sudo modprobe -a vivid snd-dummy; for _ in $(seq 40); do pw-link -o | grep -q ^alsa_input && break; sleep .25; done'; says ''
t 'sleep 2 </dev/video0 >/dev/null 2>&1 &'; says 'Camera on (sleep)'; says ''
t 'sudo sh -c "mknod /cam c $(stat -c "%Hr %Lr" /dev/video0); exec sleep 6 </cam" >/dev/null 2>&1 & timeout 6 pw-record -P "{ media.class = Audio/Sink node.name = sneaky }" /dev/null >/dev/null 2>&1 & sleep .7; pw-link $(pw-link -o | grep -m1 ^alsa_input) $(pw-link -i | grep -m1 ^sneaky)'; says 'Camera and microphone on (pw-record and 1 more)'; says ''
t 'sleep 2 <$(ls /dev/snd/pcm*c | head -1) >/dev/null 2>&1 &'; says 'Microphone on (sleep)'; says ''; echo "says who sees and hears: ok ($SECONDS s)"
# a program fills the memory without end: only that program is stopped, and the desktop answers all the time
t 'desk() { for p in "^niri --session" shell/shell.qml door/lock.qml "^/usr/bin/pipewire$" "astrid serve"; do pgrep -u tess -f "$p" | head -1; done; pgrep -x tailscaled; }; export XDG_RUNTIME_DIR=/run/user/1000; b=$(desk)
  timeout 90 systemd-run --user --scope --quiet --collect --slice=app.slice python3 -c "import os
a = []
while True: a.append(os.urandom(1 << 26))" & h=$!; w=0; while kill -0 $h 2>/dev/null; do s=$(date +%s%N); timeout 20 /usr/lib/astrid/line state >/dev/null; n=$(( ($(date +%s%N) - s) / 1000000 )); [ $n -le $w ] || w=$n; sleep .1; done; c=0; wait $h || c=$?
  [ $c = 137 ] && [ "$(desk)" = "$b" ] && [ $w -lt 1000 ] || { echo "ended with $c, longest wait $w ms, before:" $b ", after:" $(desk); exit 1; }; echo "the longest wait for an answer: $w ms"' || no 'full memory'; echo "full memory stops only the program that filled it: ok ($SECONDS s)"
t /usr/lib/astrid/check-awake.py > awake.log 2>&1 & W=$!   # beside the next steps: it takes half a minute and has an assistant of its own
hmp sendkey meta_l-spc; isline 'Super+Space does not open the Line' .open; shot 3-line; hmp sendkey esc
# right after typing a question waits in the closed Line, so it is opened to see and refuse it
ask() { t "os-sys $1" > ask.log 2>&1 & A=$!; isline "no question: $1" .pending; sleep .5; line .open || hmp sendkey meta_l-spc; sleep .7; }
end() { local c=0; builtin wait $A || c=$?; [ $c = $1 ] || { cat ask.log; shot failed; no "$2: $c"; }; }
ask 'keep short'; shot 4-question; hmp sendkey meta_l-y 400; sleep 1; hmp sendkey esc; end 3 'a short press must not allow'
# as on a new system: no list of packages yet. And two folders that no state holds
t '[ "$(grep -c ^Server /etc/pacman.d/mirrorlist)" -lt 50 ]' || no 'too many package servers: without internet it would try all of them'; t 'sudo rm -rf /var/lib/pacman/sync; for d in flatpak containers; do echo big | sudo tee /var/lib/$d/test >/dev/null; done'
# over a program that has the whole screen: nothing of the Line at first, but the question, and then how it went
above() { wait "$1" "export \$(systemctl --user show-environment | grep ^NIRI_SOCKET); [ \$(niri msg --json layers | grep -c astrid-line) = $2 ]"; }
hmp sendkey esc; sleep .3; hmp sendkey meta_l-shift-f; above 'the closed Line lies over a fullscreen program' 0; ask 'install cowsay'; hmp sendkey meta_l-y 1500; end 0 'install'; above 'nobody says how it went' 1; t 'cowsay ok >/dev/null' || no 'cowsay is not there'; t os-sys states; echo "a change allowed at the keyboard: ok ($SECONDS s)"
t /usr/lib/astrid/lock-now || no 'the lock'; t 'systemctl --user kill -s KILL astrid-lock'; sleep 2; shot 5-locked; types wrong-password; sleep 3; t '[ "$(loginctl show-session $(loginctl show-seat seat0 -p ActiveSession --value) -p LockedHint --value)" = yes ]' || no 'a wrong password opened it, or it was not locked again after a crash'
opens() { types test-password; wait 'the right password does not open' '[ "$(loginctl show-session $(loginctl show-seat seat0 -p ActiveSession --value) -p LockedHint --value)" = no ]'; }; opens; echo "locks and opens: ok ($SECONDS s)"
# no infrared camera here: nothing offers a face, and nothing listens. Started by hand, what knows faces answers from its walls, its networks load in there (out/face), and it hears of a password that was right at the real lock, and of no wrong one
t '[ -z "$(cat /run/astrid-face/ready)" ] && [ ! -e /run/astrid/face.sock ] && [ "$(sudo stat -c "%a %U" /home/.astrid-face)" = "700 astrid-face" ] && os-sys face on 2>&1 | grep -q "no infrared"' || no 'a face is offered without a camera'
if t 'ls /usr/share/astrid/face/face_recognition_sface_2021dec.onnx' >/dev/null 2>&1; then
  t 'f=/run/astrid-face-try; d=/run/systemd/system/astrid-face.service.d; sudo tee $f > /dev/null; sudo sh -c "chmod 644 $f; mkdir -p $d; printf \"[Service]\nType=oneshot\nExecStart=\nExecStart=/usr/bin/python3 -I $f\n\" > $d/try.conf; systemctl daemon-reload; systemctl start astrid-face.socket; c=0; systemctl start astrid-face.service || c=1; rm -r $d $f; systemctl daemon-reload; systemctl stop astrid-face.service; systemctl restart astrid-face.socket; exit \$c"' <<'P' || { t 'journalctl -b -u astrid-face --no-pager | tail -20'; no 'the networks do not load in its walls'; }
import importlib.util, numpy, os
s = importlib.util.spec_from_file_location('faced', '/usr/share/astrid/face/faced.py'); F = importlib.util.module_from_spec(s); s.loader.exec_module(F); F.np = numpy; k = F.Sight()
assert k.faces(numpy.zeros((360, 640), numpy.float32)) == [] and k.numbers(numpy.eye(360, 640, dtype=numpy.float32) * 255, F.PLACES).shape == (128,) and not os.path.exists('/home/tess')
k = F.Keeper(); k.tried(1000, numpy.eye(360, 640, dtype=numpy.float32) * 255, numpy.array(F.PLACES)); k.saves()
P
  asks() { t "echo '{\"do\":\"$1\",\"uid\":'\$(id -u)'}' | ${2:-} socat -t 9 - UNIX-CONNECT:/run/astrid/face.sock"; }; [ "$(asks look)" = '{"face": "no", "why": ""}' ] && [ "$(asks learn)" = '{"error": "Not for you"}' ] && [ "$(asks learn sudo)" = '{"error": "The infrared camera does not work right now"}' ] || no "what knows faces answers: $(asks look) $(asks learn) $(asks learn sudo)"
  # a face that was not known is kept behind the walls. Its picture comes after Super+Y, and goes after the password
  kept() { t "sudo find /home/.astrid-face/tries -name '*.png' -user astrid-face -perm 600 | wc -l"; }; [ "$(kept)" = 1 ] && [ "$(asks tries)$(asks empty)" = '{"error": "Not for you"}{"error": "Not for you"}' ] && ! t 'ls /home/.astrid-face/tries' >/dev/null 2>&1 || no "the log of who tried: $(kept) $(asks tries) $(asks empty)"
  ask tries; hmp sendkey meta_l-y 1500; end 0 'the log of who tried'; grep -q '"pic"' ask.log || no 'the log has no face'
  ask 'tries empty'; hmp sendkey meta_l-y 1500; wait 'the log goes without the password' "$shut"; [ "$(kept)" = 1 ] || no 'the log was emptied before the password'; back; end 0 'emptying the log'; [ "$(kept)" = 0 ] || no 'the log is not empty'; echo "who tried to unlock is kept, and shown and emptied only to the person: ok ($SECONDS s)"
  t 'sudo sh -c "systemctl stop astrid-face.service 2>/dev/null; rm -f /run/astrid-face/state.json"'        # it heard of the password just now
  knows='sudo grep -q "\"$(id -u)\"" /run/astrid-face/state.json'; t '/usr/lib/astrid/lock-now'; wait 'it does not lock for the face' '[ "$(loginctl show-session $(loginctl show-seat seat0 -p ActiveSession --value) -p LockedHint --value)" = yes ]'; types wrong-password; sleep 3; ! t "$knows" 2>/dev/null || no 'a wrong password counts for the face'; opens; wait 'the right password does not count for the face' "$knows"
  # the whole way with a face. Only the eyes are made up, and they take their time as a person does: longer than root gives the lock. The service, root, PAM and the lock are the real ones
  t 'sudo sh -c "cat > /run/astrid-face-try; chmod 644 /run/astrid-face-try; d=/run/systemd/system/astrid-face.service.d; mkdir -p \$d; printf \"[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I /run/astrid-face-try\n\" > \$d/try.conf; systemctl daemon-reload; systemctl stop astrid-face.service; systemctl restart astrid-face.socket; echo yes > /run/astrid-face/who"' 2>/dev/null <<'P'
import importlib.util, numpy, time
s = importlib.util.spec_from_file_location('faced', '/usr/share/astrid/face/faced.py'); F = importlib.util.module_from_spec(s); s.loader.exec_module(F); F.np = numpy
def learns(sight, frames, say): say('Look at the screen'); time.sleep(13); return [[.1] * 128]
def looks(sight, frames, views, sees):
    for _ in range(8): sees(numpy.eye(360, 640, dtype=numpy.float32) * 255, numpy.array(F.PLACES)); time.sleep(.15)
    return open('/run/astrid-face/who').read().strip(), ''
F.learns, F.looks, F.Keeper.opens = learns, looks, lambda self, c, seconds, f: f(None, None); F.main()
P
  ask 'face on'; hmp sendkey meta_l-y 1500; wait 'it does not lock for the new face' "$shut"; back; end 0 'learning a face'; grep -q 'opens the lock now' ask.log || { cat ask.log; no 'the face is not learned'; }
  sees() { t '/usr/lib/astrid/lock-now'; wait 'it does not lock' "$shut"; sleep 1.5; hmp sendkey ret; }; sees; wait 'the face does not open the lock' "! $shut"
  t 'echo no | sudo tee /run/astrid-face/who >/dev/null'; sees; sleep 4; t "$shut" || no 'a face that is not known opens the lock'; back; [ "$(kept)" = 1 ] || no "who tried is not in the log: $(kept)"
  t 'os-sys face off >/dev/null && ! grep -q : /run/astrid-face/ready && sudo sh -c "rm -r /run/systemd/system/astrid-face.service.d /run/astrid-face-try /run/astrid-face/who /home/.astrid-face/tries; systemctl daemon-reload"' || no 'the face is not forgotten'; echo "a face is learned, opens the lock, and another one does not: ok ($SECONDS s)"
  t 'sudo sh -c "systemctl stop astrid-face.socket astrid-face.service; rm /run/astrid-face/state.json; : > /run/astrid-face/ready"'; echo "the face stays out of it without a camera: ok ($SECONDS s)"
fi
builtin wait $W || { cat awake.log; no 'awake while Astrid works'; }; tail -1 awake.log
# nobody was there for long, 1 s here, so it looks when to sleep. Opening the lid ends that. After check-awake, which has an idle-sleep too
t 'u=astrid-idle.service d=~/.config/systemd/user; /usr/lib/astrid/lock-now; mkdir -p $d; sed "s/timeout 1800/timeout 1/" /usr/lib/systemd/user/$u > $d/$u; systemctl --user daemon-reload; systemctl --user restart $u
  for _ in $(seq 40); do p=$(pgrep -x idle-sleep) && break; sleep .2; done; rm $d/$u; systemctl --user daemon-reload; [ -n "$p" ] && { /usr/lib/astrid/lid open 2>/dev/null; sleep 1; ! kill -0 $p 2>/dev/null; }' || no 'it may go to sleep in front of who opens the lid'; opens; echo "opening the lid counts as a touch: ok ($SECONDS s)"
# a pretend lid, charger and battery, and a sleep that only leaves a mark. Closed on the charger it only locks, and it sleeps as soon as the cable is pulled, or it would run hot in a bag
t 'sudo python3 -' <<'END' || no 'the lid'
import fcntl, os, struct, subprocess, time
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True).stdout.strip()
def put(closed): os.write(f, struct.pack('qqHHi', 0, 0, 5, 0, closed) + struct.pack('qqHHi', 0, 0, 0, 0, 0))
D, P, M = '/run/systemd/system/systemd-suspend.service.d', '/sys/module/test_power/parameters/', '/run/slept'
os.makedirs(D); open(D + '/test.conf', 'w').write('[Service]\nExecStart=\nExecStart=/usr/bin/touch ' + M + '\n'); sh('systemctl daemon-reload; modprobe -a uinput test_power')
f = os.open('/dev/uinput', os.O_WRONLY); fcntl.ioctl(f, 0x40045564, 5); fcntl.ioctl(f, 0x4004556d, 0)       # a switch, the lid's
os.write(f, struct.pack('80sHHHHi256i', b'Lid', 0x19, 0, 5, 0, 0, *[0] * 256)); fcntl.ioctl(f, 0x5501); time.sleep(2)
put(1); time.sleep(4); assert not os.path.exists(M), 'it sleeps on the charger'
assert sh('loginctl show-session $(loginctl show-seat seat0 -p ActiveSession --value) -p LockedHint --value') == 'yes', 'the closed lid does not lock'
for n, v in ('ac_online', 'off'), ('battery_status', 'discharging'): open(P + n, 'w').write(v)
t = time.time()
while not os.path.exists(M): assert time.time() - t < 3, 'it stays awake with the lid closed and no cable'; time.sleep(.05)
time.sleep(1); put(0); time.sleep(1); sh('modprobe -r test_power; rm -r ' + D + '; systemctl daemon-reload')
END
opens; echo "a closed lid locks on the charger and sleeps without it: ok ($SECONDS s)"
# what is open now is to be back after the restart, the terminal in its folder too
has() { t 'export $(systemctl --user show-environment | grep ^NIRI_SOCKET); niri msg --json windows | jq -c "map(.app_id) | sort"'; }; folder='for p in $(pgrep -P "$(pgrep -d, -x foot)"); do readlink /proc/$p/cwd; done | grep -qx /usr/share'
t 'u=$(systemctl --user list-units --all --plain --no-legend "app-*@autostart.service" | cut -d" " -f1 | head -1); systemctl --user show "$u" -p After | grep -q astrid-flares.service' || no 'what starts by itself does not wait for what was open'
line .open || hmp sendkey meta_l-spc; isline 'Super+Space does not open the Line' .open  # Super+T closes it, or the words would go in there
hmp sendkey meta_l-t; sleep 2; types 'cd /usr/share'; wait 'no terminal in that folder' "$folder"; sleep 2; before=$(has)
n=$(t os-sys states | grep 'install cowsay' | awk '{print $1}'); ask "goback $n"; hmp sendkey meta_l-y 1500; end 0 'going back'; t 'sudo systemctl reboot' || true; builtin wait $Q || true
vm 3 "$(e "${D2[@]}")"; up tess; calls; t '! command -v cowsay && findmnt -no OPTIONS / && os-sys states && for _ in $(seq 20); do s=$(systemctl is-system-running || true); [ $s = starting ] || break; sleep 1; done; [ $s = running ]' || no 'the state it went back to'
t 'for d in flatpak containers; do grep -q big /var/lib/$d/test && ! sudo sh -c "ls /.snapshots/*/var/lib/$d/test" 2>/dev/null || exit 1; done' || no 'Flatpak programs and containers: lost, or copied into a state'
echo "went back to before the change: ok ($SECONDS s)"
wait 'the sign-in does not show' 'sudo sh -c "ls /run/user/*/astrid-up"'; types test-password; wait 'nobody is signed in after the restart' 'systemctl --user is-active astrid-flares && /usr/lib/astrid/line state'
for _ in $(seq 30); do [ "$(has)" = "$before" ] && break; sleep .5; done; [ "$(has)" = "$before" ] || { shot failed; no "what was open does not come back: $before, now $(has)"; }; t "$folder" || no 'the terminal forgot its folder'; shot 6-back; echo "what was open is back after a restart: ok ($SECONDS s)"
# switching off gets stuck: the hardware restarts it. 5 s here instead of 120, and the chip counts twice
t '[ "$(cat /sys/module/watchdog/parameters/stop_on_reboot)" = 0 ] && cd /usr/lib/systemd/system-shutdown && sudo sed -i s/120/5/ astrid && printf "#!/bin/sh\nsleep 80\n" | sudo tee stuck >/dev/null && sudo chmod 755 stuck' || no 'the watchdog'; t 'sudo systemctl poweroff' || true
for _ in $(seq 40); do kill -0 $Q 2>/dev/null || break; sleep 1; done; ! kill -0 $Q 2>/dev/null || no 'a shutdown that is stuck stays stuck'; echo "a stuck shutdown ends: ok ($SECONDS s)"; echo "all ok ($SECONDS s)"
