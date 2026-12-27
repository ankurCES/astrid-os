#!/bin/bash -e
# Makes ak-rex's base system for the uConsole Astrid's. Runs again on its own result (build.sh again), so every step must be fine with that.
R=${ROOTFS_DIR:?}; F=$STAGE_DIR/files; U=$R/etc/systemd/system; B=$R/boot/firmware
rm -rf "${R:?}/opt/astrid"; cp -R "$F/opt" "$F/etc" "$R/"; chown -R root:root "$R/opt/astrid" "$R"/etc/{udev,tmpfiles.d,systemd,xdg/foot,NetworkManager/conf.d,pipewire}; chmod -R u=rwX,go=rX "$R/opt/astrid"; chmod 755 "$R"/opt/astrid/*.sh
install -m 644 "$F"/units/*.service "$U/"; mkdir -p "$U/multi-user.target.wants"; for u in astrid astrid-first astrid-harness astrid-screen; do ln -sfn "/etc/systemd/system/$u.service" "$U/multi-user.target.wants/$u.service"; done
ln -sfn /usr/lib/systemd/system/multi-user.target "$U/default.target"
mkdir -p "$R/etc/systemd/system-preset"; printf '# Only what the image switches on may run\ndisable *\n' > "$R/etc/systemd/system-preset/00-astrid.preset"

# Radios on from the first start
install -d -m 700 "$R/var/lib/NetworkManager"; printf '[main]\nWirelessEnabled=true\n' > "$R/var/lib/NetworkManager/NetworkManager.state"; for f in "$R"/var/lib/systemd/rfkill/*; do [ ! -e "$f" ] || echo 0 > "$f"; done

# Nobody gets in with a password, and as root not at all. ssh itself stays off until write-card.sh has brought a key (first.sh)
mkdir -p "$R/etc/ssh/sshd_config.d"; printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\nAllowUsers pi\n' > "$R/etc/ssh/sshd_config.d/00-astrid.conf"
printf 'pi ALL=(ALL) NOPASSWD: ALL\n' > "$R/etc/sudoers.d/010_astrid"; chmod 440 "$R/etc/sudoers.d/010_astrid"

echo i2c-dev > "$R/etc/modules-load.d/astrid.conf"; mkdir -p "$R/etc/sysctl.d" "$R/etc/systemd/journald.conf.d"; printf 'kernel.panic=10\n' > "$R/etc/sysctl.d/90-astrid.conf"; printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=32M\n' > "$R/etc/systemd/journald.conf.d/volatile.conf"
grep -q ' /tmp ' "$R/etc/fstab" || echo 'tmpfs /tmp tmpfs defaults,size=768M,noatime,nosuid,nodev 0 0' >> "$R/etc/fstab"
printf 'set -g mouse on\nset -g status off\nset -g escape-time 10\nset -g default-terminal tmux-256color\n' > "$R/etc/tmux.conf"
grep -q '^disable_splash=1' "$B/config.txt" || printf '\n[all]\ndisable_splash=1\n' >> "$B/config.txt"

rm -f "$R"/etc/rc.local "$R"/etc/rc.local.bak # the base system's own way to fill the card: it would change the partitions while first.sh does, and restart in the middle
# The pins of the serial port switch the mobile module on, and the screen is Astrid's: no kernel text on either. first.sh makes the system fill the card
sed -i 's/console=serial0,115200 *//; s/ resize / /' "$B/cmdline.txt"; for t in quiet loglevel=3 systemd.show_status=false vt.global_cursor_default=0; do grep -q "$t" "$B/cmdline.txt" || sed -i "1s/\$/ $t/" "$B/cmdline.txt"; done

on_chroot <<'C'
set -e; export DEBIAN_FRONTEND=noninteractive
passwd -l pi > /dev/null; passwd -l root > /dev/null
p=$(dpkg-query -Wf '${Package}\n' rpi-connect-lite cloud-init rpi-update 2>/dev/null | sort -u) || true; [ -z "$p" ] || apt-get purge -y $p; apt-get clean
# what stage2 brings and this device has no use for, what Debian does on its own time, and what would answer the network
for u in getty@tty1 serial-getty@ttyS0 serial-getty@ttyAMA0 systemd-firstboot userconfig NetworkManager-wait-online rpi-eeprom-update e2scrub_reap console-setup keyboard-setup sshswitch rpi-resize uconsole-4g-cm4 hciuart mosquitto rpi-usb-gadget-ics; do rm -f /etc/systemd/system/*.wants/$u.service /etc/systemd/system/$u.service; ln -sfn /dev/null /etc/systemd/system/$u.service; done
for u in apt-daily.timer apt-daily-upgrade.timer apt-listchanges.timer man-db.timer e2scrub_all.timer dpkg-db-backup.timer cron.service remote-fs.target ssh.service ssh.socket avahi-daemon.service avahi-daemon.socket udisks2.service iperf3.service smartmontools.service; do rm -f /etc/systemd/system/*.wants/$u; done; rm -f /etc/systemd/system/sshd.service
bash /opt/astrid/setup.sh
# what must be true, or the image is not made
/opt/astrid/astrid check; bad=$(systemd-analyze verify --man=no /etc/systemd/system/astrid*.service 2>&1 | grep astrid || true); [ -z "$bad" ] || { echo "$bad"; exit 1; }
for c in vcmailbox esptool openocd sfdisk partx resize2fs shred rfkill; do command -v $c > /dev/null || { echo "missing: $c"; exit 1; }; done; visudo -cq; udevadm verify --no-summary /etc/udev/rules.d/65-astrid.rules; [ "$(ls /usr/lib/udev/rules.d /etc/udev/rules.d | grep -E '^(60-|65-astrid)' | sort | tail -1)" = 65-astrid.rules ]
sshd=$(mkdir -p /run/sshd; ssh-keygen -q -t ed25519 -N '' -f /tmp/k; /usr/sbin/sshd -T -h /tmp/k; rm -f /tmp/k /tmp/k.pub); echo "$sshd" | grep -qx 'passwordauthentication no'; echo "$sshd" | grep -qx 'permitrootlogin no'
[ "$(ls /etc/systemd/system/multi-user.target.wants | tr '\n' ' ')" = "NetworkManager.service astrid-first.service astrid-harness.service astrid-screen.service astrid.service clockworkpi-audio-patch.service wpa_supplicant.service " ] || { echo 'starts something unexpected:'; ls /etc/systemd/system/multi-user.target.wants; exit 1; }
[ -e /lib/modules/7.*-v8+ ] || { echo 'the kernel for the uConsole is missing'; exit 1; }
runuser -u pi -- sh -c 'cd /opt/astrid/deck; DECK_SMALL=1 DECK_STATION=1 DECK_HOME=/astrid/deck DECK_FROM=/astrid/own:/astrid/others python3 -c "import app, station"'
C
