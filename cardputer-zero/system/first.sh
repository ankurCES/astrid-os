#!/bin/bash
# Runs before Astrid at every start. The first time it makes the system fill the card. Whenever write-card.sh has left something on the card's small open partition, it takes that in and removes it there.
set -u; H=/astrid; P=$(findmnt -no SOURCE /); D=${P%p[0-9]*}; umask 077
for r in /var/lib/systemd/rfkill/*; do echo 0 > "$r"; done 2>/dev/null; rfkill unblock all 2>/dev/null
if [ ! -e /var/lib/astrid-grown ] && [ "$D" != "$P" ]; then echo ', +' | sfdisk -q --no-reread --force -N "${P##*p}" "$D" && partx -u "$D" && resize2fs "$P" && touch /var/lib/astrid-grown; fi
cd /boot/firmware/astrid 2>/dev/null || exit 0
take() { [ -f "./${1:?}" ] && install -D -m 0600 "./$1" "$2" && sync -f "$2" && shred -u -n 1 "./${1:?}"; }
for f in *.nmconnection; do [ -e "$f" ] && take "$f" "/etc/NetworkManager/system-connections/$f"; done
take key $H/sync/key; take repo $H/sync/repo
take settings.json $H/harness/settings.json # the uConsole's assistant: its model and key
if take authorized_keys /home/pi/.ssh/authorized_keys; then chown -R pi:pi /home/pi/.ssh; systemctl enable --now --no-block ssh.service avahi-daemon.service; fi # without a key of yours nobody gets in, and nothing answers
if [ -f timezone ]; then z=$(tr -cd 'A-Za-z0-9/_+-' < timezone); [ -f "/usr/share/zoneinfo/$z" ] && ln -sfn "/usr/share/zoneinfo/$z" /etc/localtime; fi
cd /; rm -rf /boot/firmware/astrid; sync
