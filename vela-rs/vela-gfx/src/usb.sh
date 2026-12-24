# Shares Memory, Pictures, Drives (wardriving logs) and Sound (the sound map) with a computer as a USB drive called ASTRID. usage: on | off | clear
# The drive is a copy in RAM: nothing private is written unencrypted to storage, and a restart clears it.
G=/sys/kernel/config/usb_gadget/vela; F=$G/functions/mass_storage.0; IMG=/run/usb.img; M=/run/usbdrive; V=/var/vela; NOTE="About this drive.txt"
again() { ls /sys/class/udc | head -1 > $G/UDC; ifconfig usb0 172.16.42.1 netmask 255.255.255.0 up 2>/dev/null; }
case "$1" in
on)
  umount $M 2>/dev/null; kb=$(du -skL $V/Memory $V/Pictures $V/Drives $V/Sound 2>/dev/null | awk '{s+=$1} END {print s+0}'); need=$((kb * 11 / 10 + 40960)); free=$(awk '/MemAvailable/ {print $2}' /proc/meminfo)
  [ $((need + 700000)) -lt "$free" ] && [ $need -lt 1500000 ] || { echo full; exit; }
  rm -f $IMG; mkdir -p $M; dd if=/dev/zero of=$IMG bs=1024 count=0 seek=$need 2>/dev/null && mkfs.vfat -n ASTRID $IMG >/dev/null 2>&1 && mount -t vfat -o loop,iocharset=utf8 $IMG $M || { echo failed; exit; }
  : > /run/usb.list; for d in Memory Pictures Drives; do mkdir -p $M/$d; for f in $V/$d/*; do [ -f "$f" ] || continue; n=$d/${f##*/}; cp "$f" "$M/$n" || { umount $M; rm -f $IMG; echo failed; exit; }; echo "$(stat -c %s "$M/$n") $n" >> /run/usb.list; done; done
  mkdir -p $M/Sound; cp $V/Sound/*.csv $M/Sound/ 2>/dev/null # a copy only: it is not on the list, so the map stays on the phone whatever happens to the drive
  echo "Files you move off this drive can be deleted from the phone when you eject it. Leave this note here." > "$M/$NOTE"; sync; umount $M
  echo "" > $G/UDC; mkdir -p $F; echo 1 > $F/lun.0/removable; echo $IMG > $F/lun.0/file; ln -s $F $G/configs/c.1/ 2>/dev/null; again
  [ -n "$(cat $F/lun.0/file)" ] && echo on || echo failed ;;
off)
  echo "" > $G/UDC; rm -f $G/configs/c.1/mass_storage.0; echo "" > $F/lun.0/file; rmdir $F 2>/dev/null; again
  # the note must still be there: a drive that was wiped or will not open must never look like "everything was moved"
  mount -t vfat -o loop,iocharset=utf8 $IMG $M 2>/dev/null && [ -f "$M/$NOTE" ] || { umount $M 2>/dev/null; echo same; exit; }
  : > /run/usb.gone; b=0; c=0; while read -r s n; do [ -e "$M/$n" ] || { echo "$s $n" >> /run/usb.gone; b=$((b + s)); c=$((c + 1)); }; done < /run/usb.list; umount $M; rm -f $IMG; [ $c -gt 0 ] && echo "gone $c $b" || echo same ;;
clear)
  while read -r s n; do f="$V/$n"; case "$n" in Memory/*|Pictures/*|Drives/*) ;; *) continue ;; esac; [ -f "$f" ] || continue; now=$(stat -c %s "$f")
    if [ "$now" -gt "$s" ]; then tail -c +$((s + 1)) "$f" > "$f.new" && mv "$f.new" "$f"; else rm -f "$f"; fi # today's file has grown since: keep what is new
  done < /run/usb.gone; rm -f /run/usb.gone; sync; echo cleared ;;
esac
