#!/bin/bash -e
# Makes M5Stack's base system Astrid's. Runs again on its own result (build.sh again), so every step must be fine with that.
R=${ROOTFS_DIR:?}; F=$STAGE_DIR/files; U=$R/etc/systemd/system; B=$R/boot/firmware
rm -rf "${R:?}/opt/astrid"; cp -R "$F/opt" "$R/"; chown -R root:root "$R/opt/astrid"; chmod -R u=rwX,go=rX "$R/opt/astrid"; ln -sfn /opt/astrid/astrid "$R/usr/local/bin/astrid"
install -m 644 "$F"/units/*.service "$U/"; mkdir -p "$U/multi-user.target.wants"; for u in astrid astrid-first; do ln -sfn "/etc/systemd/system/$u.service" "$U/multi-user.target.wants/$u.service"; done
ln -sfn /usr/lib/systemd/system/multi-user.target "$U/default.target"
mkdir -p "$R/etc/systemd/system-preset"; printf '# Only what the image switches on may run\ndisable *\n' > "$R/etc/systemd/system-preset/00-astrid.preset"
mkdir -p "$R/etc/cloud"; : > "$R/etc/cloud/cloud-init.disabled"

# Radios on from the first start; this board's names for them
install -d -m 700 "$R/var/lib/NetworkManager"; printf '[main]\nWirelessEnabled=true\n' > "$R/var/lib/NetworkManager/NetworkManager.state"
mkdir -p "$R/var/lib/systemd/rfkill"; for n in platform-soc-amba-3f201000.serial:bluetooth platform-3f300000.mmcnr:wlan; do echo 0 > "$R/var/lib/systemd/rfkill/$n"; done

# Nobody gets in with a password, and as root not at all. ssh itself stays off until write-card.sh has brought a key (first.sh)
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\nAllowUsers pi\n' > "$R/etc/ssh/sshd_config.d/00-astrid.conf"
printf 'pi ALL=(ALL) NOPASSWD: ALL\n' > "$R/etc/sudoers.d/010_astrid"; chmod 440 "$R/etc/sudoers.d/010_astrid"

mkdir -p "$R/etc/modules-load.d"; echo i2c-dev > "$R/etc/modules-load.d/astrid.conf" # the way to the antenna switch on the LoRa cap

# Memory: a compressed swap in memory, never on the card. 128 MB may be lent to camera and graphics in one piece; Linux uses it itself meanwhile. 64 MB for the video encoder's own processor
mkdir -p "$R/etc/rpi/swap.conf.d" "$R/etc/systemd/zram-generator.conf.d" "$R/etc/systemd/journald.conf.d" "$R/etc/sysctl.d"
printf '[Main]\nMechanism=zram\n[Zram]\nRamMultiplier=1\nMaxSizeMiB=512\n' > "$R/etc/rpi/swap.conf.d/90-astrid.conf"; printf '[zram0]\ncompression-algorithm = lz4\n' > "$R/etc/systemd/zram-generator.conf.d/10-astrid.conf"
printf 'vm.swappiness=100\nvm.page-cluster=0\nkernel.panic=10\n' > "$R/etc/sysctl.d/90-astrid.conf"; printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=16M\n' > "$R/etc/systemd/journald.conf.d/volatile.conf"
mkdir -p "$U/system.slice.d"; printf '[Slice]\nMemoryLow=110M\n' > "$U/system.slice.d/astrid.conf"  # kept for everything but the Deck, which has a slice and limits of its own
grep -q ' /tmp ' "$R/etc/fstab" || echo 'tmpfs /tmp tmpfs defaults,size=64M,noatime,nosuid,nodev 0 0' >> "$R/etc/fstab"
sed -i 's/^dtoverlay=vc4-kms-v3d.*/dtoverlay=vc4-kms-v3d,cma-128/; s/^dtoverlay=imx219$/dtoverlay=imx219,rotation=0/; /^gpu_mem=/d; /^disable_splash=/d' "$B/config.txt"; printf 'gpu_mem=64\ndisable_splash=1\n' >> "$B/config.txt"

# The serial port belongs to the satellites, the small screen to Astrid: no kernel text on either
sed -i 's/console=serial0,115200 *//' "$B/cmdline.txt"; for t in fbcon=map:off quiet loglevel=3 systemd.show_status=false vt.global_cursor_default=0 initcall_blacklist=simplefb_driver_init cgroup_enable=memory; do grep -q "$t" "$B/cmdline.txt" || sed -i "1s/\$/ $t/" "$B/cmdline.txt"; done
mkdir -p "$R/etc/initramfs-tools/hooks"; install -m 755 "$F/st7789" "$R/etc/initramfs-tools/hooks/st7789"

on_chroot <<'C'
set -e; export DEBIAN_FRONTEND=noninteractive
getent group astrid > /dev/null || groupadd --system astrid; id deck > /dev/null 2>&1 || useradd --system --gid astrid --groups video,render --home-dir /astrid/deck --shell /usr/sbin/nologin deck
install -d -m 750 -g astrid /astrid /astrid/own /astrid/others; install -d -m 700 -o deck -g astrid /astrid/deck; install -d -m 700 /astrid/sync
usermod -s /bin/bash pi; passwd -l pi > /dev/null; passwd -l root > /dev/null
p=$(dpkg-query -Wf '${Package}\n' firmware-atheros firmware-mediatek firmware-realtek firmware-libertas rpi-eeprom rpi-connect-lite cloud-init mkvtoolnix 2>/dev/null | sort -u) || true; [ -z "$p" ] || apt-get purge -y $p; apt-get clean
# not needed on a device without a console, and in the way: what stage2 brings, what Debian does on its own time, and the services that would answer the network or hold the Bluetooth radio
for u in fstrim systemd-firstboot getty@tty1 serial-getty@ttyS0 serial-getty@ttyAMA0 fb_load userconfig adbd cardputer-adb-hotplug cardputerzero-diskid bluetooth hciuart NetworkManager-wait-online rpi-eeprom-update e2scrub_reap console-setup keyboard-setup sshswitch rpi-usb-gadget-ics; do rm -f /etc/systemd/system/*.wants/$u.service; ln -sfn /dev/null /etc/systemd/system/$u.service; done
for u in apt-daily.timer apt-daily-upgrade.timer apt-listchanges.timer man-db.timer e2scrub_all.timer dpkg-db-backup.timer fstrim.timer cron.service remote-fs.target ssh.service ssh.socket avahi-daemon.service avahi-daemon.socket udisks2.service; do rm -f /etc/systemd/system/*.wants/$u; done; rm -f /etc/systemd/system/sshd.service /etc/systemd/system/dbus-org.bluez.service
python3 -m compileall -q /opt/astrid/deck
# what must be true, or the image is not made
/opt/astrid/astrid check; bad=$(systemd-analyze verify --man=no /etc/systemd/system/astrid*.service 2>&1 | grep astrid || true); [ -z "$bad" ] || { echo "$bad"; exit 1; }
for c in iw nmcli git ssh rpicam-still rpicam-vid arecord sfdisk partx resize2fs shred rfkill; do command -v $c > /dev/null || { echo "missing: $c"; exit 1; }; done; visudo -cq; sshd=$(mkdir -p /run/sshd; ssh-keygen -q -t ed25519 -N '' -f /tmp/k; /usr/sbin/sshd -T -h /tmp/k; rm -f /tmp/k /tmp/k.pub); echo "$sshd" | grep -qx 'passwordauthentication no'; echo "$sshd" | grep -qx 'permitrootlogin no'
[ "$(ls /etc/systemd/system/multi-user.target.wants | tr '\n' ' ')" = "NetworkManager.service astrid-first.service astrid.service wpa_supplicant.service " ] || { echo 'starts something unexpected:'; ls /etc/systemd/system/multi-user.target.wants; exit 1; }
runuser -u deck -- sh -c 'cd /opt/astrid/deck; HOME=/astrid/deck DECK_SMALL=1 DECK_FROM=/astrid/own:/astrid/others python3 -c "import app"'
C
