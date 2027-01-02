#!/bin/bash
# Builds the stick's image: out/astrid-os-DATE-x86_64.iso. On a Linux computer with Docker or Podman, as root; about 15 GB of space
#   sudo KEY=~/.ssh/id_ed25519.pub laptop/build.sh      KEY: whose key may sign in, to install and develop from another computer. Leave it out for an image that you share
#   CORE=folder of the assistant puts it in too (needs uv), or PACK=folder that laptop/pack filled on another computer
set -euo pipefail; cd "$(dirname "$0")"; OUT=${OUT:-$PWD/out}; mkdir -p "$OUT"
D=$(command -v docker || command -v podman); [ -z "${KEY:-}" ] || cp "$KEY" "$OUT/key.pub"
T=$(mktemp -d); trap 'rm -rf "$OUT/key.pub" "${T:?}"' EXIT; [ -n "${PACK:-}" ] || { ./pack "$T"; PACK=$T; }
$D run --rm --privileged --network host -v "$PWD/iso:/iso:ro" -v "$(realpath "$PACK"):/pack:ro" -v "$OUT:/out" -v astrid-pacman:/var/cache/pacman/pkg docker.io/library/archlinux:latest bash -euc '
  pacman -Syu --noconfirm --needed archiso >/dev/null
  R=/usr/share/archiso/configs/releng P=/tmp/p; mkdir $P; cp $R/pacman.conf $P/; cp -r $R/efiboot $P/; cp -r $R/airootfs $P/; cp -r /iso/. $P/
  sed -i "s/^#ParallelDownloads.*/ParallelDownloads = 10/" $P/pacman.conf; grep -vE "^#" /iso/packages | tr " " "\n" | grep . | sort -u > $P/packages.x86_64; rm $P/packages
  # from the Arch stick only what starts it is used
  sed -i -E "s/ (memdisk|archiso_pxe_[a-z]+)//g" $P/airootfs/etc/mkinitcpio.conf.d/archiso.conf
  E=$P/airootfs/etc; rm -rf $E/systemd/system/* $E/motd $E/ssh/sshd_config.d/10-archiso.conf $P/airootfs/usr/local/bin/{choose-mirror,Installation_guide,livecd-sound} $P/airootfs/root/{.automated_script.sh,.zlogin}
  W=$E/systemd/system; mkdir -p $W/multi-user.target.wants $W/getty@tty1.service.d; for u in NetworkManager sshd nftables; do ln -s /usr/lib/systemd/system/$u.service $W/multi-user.target.wants/$u.service; done
  printf "[Service]\nExecStart=\nExecStart=-/usr/bin/agetty -o \"-p -f -- \\\\\\\\u\" --noclear --autologin root - \$TERM\n" > $W/getty@tty1.service.d/autologin.conf
  sed -i "s#/usr/bin/zsh#/bin/bash#" $E/passwd; echo astrid-stick > $E/hostname
  mkdir -p $P/airootfs/root/.ssh; printf "[ \"\$(tty)\" != /dev/tty1 ] || astrid-install\n" > $P/airootfs/root/.bash_profile; [ ! -e /out/key.pub ] || cp /out/key.pub $P/airootfs/root/.ssh/authorized_keys; touch $P/airootfs/root/.ssh/authorized_keys
  # the desktop is put in place while the image is made, by the same script that updates it later
  cp -r /pack $P/airootfs/setup; printf "#!/bin/bash\nset -e; bash /setup/os/install; rm -rf /setup /var/cache/astrid-uv\n" > $P/airootfs/root/customize_airootfs.sh; chmod +x $P/airootfs/root/customize_airootfs.sh
  rm -f $P/efiboot/loader/entries/*; printf "timeout 3\ndefault astrid.conf\neditor no\n" > $P/efiboot/loader/loader.conf
  printf "title Astrid OS: start from this stick\nlinux /%%INSTALL_DIR%%/boot/x86_64/vmlinuz-linux\ninitrd /%%INSTALL_DIR%%/boot/x86_64/initramfs-linux.img\noptions archisobasedir=%%INSTALL_DIR%% archisosearchuuid=%%ARCHISO_UUID%% console=ttyS0 console=tty0\n" > $P/efiboot/loader/entries/astrid.conf
  mkarchiso -v -w /tmp/w -o /out $P'
cd "$OUT"; I=$(ls -t astrid-os-*.iso | head -1); sha256sum "$I" > "$I.sha256"; ls -la "$I"
# for everybody: nothing of who built it may be in there
[ -n "${KEY:-}" ] || [ -d "$PACK/core" ] || "$OLDPWD/check-image" "$I" || { mv "$I" "$I.private"; echo "It is now called $I.private and is not for others" >&2; exit 1; }
