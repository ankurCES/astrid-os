#!/bin/bash
# What Astrid needs of the system around it: its users, folders, commands and looks, and what has to stay off. Runs in the image (stage/00-astrid/00-run.sh) and on a uConsole that is updated (update.sh), as often as you like.
set -eu; cd /; A=/opt/astrid
for g in astrid hands; do getent group $g > /dev/null || groupadd --system $g; done
for u in look lab; do id $u > /dev/null 2>&1 || useradd --system --gid hands --home-dir /astrid/lab --shell /usr/sbin/nologin $u; done
usermod -aG astrid,hands,bluetooth,systemd-journal pi; [ "$(getent passwd pi | cut -d: -f7)" = /bin/bash ] || usermod -s /bin/bash pi

install -d -m 755 /astrid; install -d -m 750 -g astrid /astrid/own /astrid/others; install -d -m 700 -o pi -g astrid /astrid/deck; install -d -m 700 /astrid/sync; install -d -m 750 -g hands /astrid/harness; install -d -m 2770 -g hands /astrid/notes; install -d -m 2770 -o lab -g hands /astrid/lab /astrid/lab/controls
install -d -m 2770 -o pi -g hands /astrid/flares; install -d -m 2750 -o pi -g hands /astrid/captures; install -d -m 2770 -o pi -g astrid /astrid/own/Captures /astrid/own/Flares

for c in astrid harness/bin/bt harness/bin/deck harness/bin/web harness/bin/desk harness/bin/music harness/bin/video; do ln -sfn "$A/$c" "/usr/local/bin/$(basename $c)"; done; ln -sfn $A/deck/flares.py /usr/local/bin/flare; chmod 755 $A/*.sh $A/harness/bin/* $A/deck/flares.py $A/voice/hands.py
mkdir -p /usr/local/share/fonts /etc/firefox/policies; ln -sfn $A/deck/fonts /usr/local/share/fonts/astrid; ln -sfn $A/web/policies.json /etc/firefox/policies/policies.json

# Freefall's brain, from its own list of packages with their checksums. Made once for each version of it
V=$A/freefall; if [ "$(cat $V/commit 2> /dev/null)" != "$(cat $A/freefall-src/commit)" ]; then
  rm -rf $V; python3 -m venv $V; $V/bin/pip -q --disable-pip-version-check install --no-cache-dir --only-binary :all: --require-hashes -r $A/freefall-src/brain-lock.txt; echo $A/freefall-src/src > "$(echo $V/lib/python3.*/site-packages)/freefall.pth"; $V/bin/python -m freefall serve --help > /dev/null; cp $A/freefall-src/commit $V/commit
fi

# Tailscale, from its makers: Debian has no package of it. It stays off until you sign in (System, Tailscale)
if ! command -v tailscale > /dev/null; then
  k=/usr/share/keyrings/tailscale-archive-keyring.gpg; curl -sfL -o $k https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg; echo "3e03dacf222698c60b8e2f990b809ca1b3e104de127767864284e6c228f1fb39  $k" | sha256sum -c --quiet
  echo "deb [signed-by=$k] https://pkgs.tailscale.com/stable/debian trixie main" > /etc/apt/sources.list.d/tailscale.list; printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod 755 /usr/sbin/policy-rc.d
  apt-get -qq update; DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends tailscale > /dev/null; rm -f /usr/sbin/policy-rc.d /etc/systemd/system/multi-user.target.wants/tailscaled.service
fi

# YouTube Music, as a program: YouTube Music Desktop App (GPL-3.0), from its own releases, with its checksum. The Deck steers it (harness/bin/music)
if ! command -v youtube-music-desktop-app > /dev/null; then
  d=/var/cache/astrid-music.deb; curl -sfL --retry 3 -o $d https://github.com/ytmdesktop/ytmdesktop/releases/download/v2.1.0/youtube-music-desktop-app_2.1.0_arm64.deb; echo "5428c162b18c65ec8b801fa382383255c6fb9b6da0d01afe1c7b3d384c5c8913  $d" | sha256sum -c --quiet
  apt-get -qq update; DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends $d > /dev/null; rm -f $d
fi

# the editor and git's screen in Astrid's colours; what you have changed yourself stays
cd /home/pi; mine() { [ -e "$1" ] || { install -d -o pi -g pi -m 700 .config "$(dirname "$1")"; cat > "$1"; chown pi:pi "$1"; }; }
install -d -o pi -g pi Downloads Music Videos
mine .config/micro/settings.json <<'C'
{ "colorscheme": "astrid", "softwrap": true, "savecursor": true, "mkparents": true, "scrollbar": true, "tabstospaces": true, "pluginchannels": [] }
C
install -d -o pi -g pi .config/micro/colorschemes; cat > .config/micro/colorschemes/astrid.micro <<'C'
color-link default "#e6e6ea,#000000"
color-link comment "#6f7079"
color-link identifier "#99a1b3"
color-link constant "#d8b56a"
color-link constant.string "#5fd3c9"
color-link statement "#82a9f2"
color-link symbol "#c4c4ca"
color-link preproc "#d8b56a"
color-link type "#f6e37e"
color-link special "#d8b56a"
color-link underlined "underline #d8b56a"
color-link error "bold #f0686c"
color-link todo "bold #d8b56a"
color-link hlsearch "#000000,#d8b56a"
color-link statusline "#c4c4ca,#0c0d10"
color-link tabbar "#8e8e96,#000000"
color-link line-number "#4a4c55,#000000"
color-link current-line-number "#d8b56a,#000000"
color-link gutter-error "#f0686c"
color-link gutter-warning "#d8b56a"
color-link cursor-line "#0c0d10"
color-link color-column "#0c0d10"
color-link scrollbar "#4a4c55"
color-link message "#d8b56a"
color-link match-brace "#000000,#99a1b3"
C
mine .config/lazygit/config.yml <<'C'
gui:
  theme: { activeBorderColor: ['#d8b56a', bold], inactiveBorderColor: ['#4a4c55'], optionsTextColor: ['#99a1b3'], selectedLineBgColor: ['#1b1d23'], defaultFgColor: ['#e6e6ea'] }
  showRandomTip: false
  nerdFontsVersion: ''
disableStartupPopups: true
update: { method: never }
C
cd /

# What packages switch on by themselves and nobody here asked for: nothing answers the network but ssh, and that only with your key
for u in rpcbind.service rpcbind.socket nfs-blkmap.service nfs-client.target snmpd.service openipmi.service ipmievd.service kiwix-serve.service openvpn.service wg-quick.target nethogs.service iperf3.service mosquitto.service smartmontools.service udisks2.service cron.service remote-fs.target; do rm -f /etc/systemd/system/*.wants/$u; done
for u in rpcbind.service rpcbind.socket; do ln -sfn /dev/null /etc/systemd/system/$u; done
python3 -m compileall -q $A/deck $A/harness $A/freehand
# what must be there
for c in iw nmcli git ssh curl sway swaymsg swaybg foot tmux firefox-esr wl-mirror wpctl wtype grim arecord tio nmap esptool openocd bt deck web desk flare pinctrl gh lazygit micro remmina ipmitool snmpwalk mosh btop ncdu ddrescue testdisk smartctl qalc ipcalc-ng termshark dumpcap tshark keepassxc-cli qrencode nvme ethtool wavemon exiftool rg iotop-c nethogs trip speedtest-cli wg sshfs trash-put hexyl mpv music video youtube-music-desktop-app mtr dig nft espeak-ng bluetoothctl tailscale; do command -v $c > /dev/null || { echo "missing: $c"; exit 1; }; done
desk check; bt check; music check; video check; $A/voice/hands.py demo; [ -x $A/voice/whisper-server ] && [ -s $A/voice/ggml-base.en-q5_1.bin ] && [ -s $A/voice/ggml-tiny.en-q5_1.bin ] && [ -s $A/voice/libcactus.so ] && [ -s $A/voice/mirage.cact ]
