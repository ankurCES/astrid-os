# Phase 1 — real rootfs on slot B (2026-12-19)

## Result: VELA boots from slot B out of an immutable squashfs rootfs

Flash layout on the phone (A/B physical partitions):
- `boot_b`  = `build/vela-slot-b.img`: kernel 6.11.3-sdm670 (Image.gz 18.4 MB) + dtb
  + minimal initramfs (Alpine minirootfs 3.8 MB gz + early firmware subset: adsp, cdsp,
  venus, wlanmdsp, mba, a615_zap, ipa_fws, ath10k WCN3990, qca BT = 13 MB gz).
  **Total 30 MB** — must stay under ~32 MB: a 33 MB boot image flashed OK but never came up.
  cmdline: `console=tty0 loglevel=4 firmware_class.path=/newroot/lib/firmware`
- `system_b` = `build/rootfs.sqsh`: 54 MB squashfs (xz) of the full rootfs = all tools,
  firmware, UCM, wpa config, glibc libs for rmtfs, etc. Mounted read-only at `/`.
- `slot A` untouched (stock Android + its data). `userdata` never touched.
- Switch back to Android: hold Power+VolDn → fastboot → `fastboot --set-active=a` → reboot.

## Boot flow
1. kernel + minimal initramfs `/init`: mounts proc/sys/dev, finds partition whose
   `PARTNAME=system_b` (or `vela.root=` override), mounts squashfs at `/newroot`.
2. moves `/dev /proc /sys` into `/newroot`, runs `chroot /newroot /bin/sh /init` (child;
   output on tty0); initramfs PID1 stays as a debug shell on the **second ACM port**
   (`/dev/ttyGS1` → `/dev/cu.usbmodemVELA00013`).
3. rootfs `/init`: creates USB gadget (NCM + **two ACM**: ttyGS0 + ttyGS1), unblanks panel,
   starts the rootfs shell loop (ttyGS0), then rmtfs, tqftpserv, hexagonrpcd (adsp/cdsp),
   restarts ADSP, starts modem, rebinds ath10k, auto-connects Wi-Fi (`<home-wifi>`), DHCP.
   Writes `/run/*.log`.

## Firmware visibility fix
- Kernel firmware loader for driver-initiated requests resolves against the kernel's init
  root (the initramfs), not the shell's chroot. Early probes need fw in initramfs; everything
  later works because `firmware_class.path=/newroot/lib/firmware` points at the squashfs
  mounted at `/newroot` (verified live: writing that param then starting the modem loaded
  `mba.mbn`/`mpss`; ath10k loaded firmware).
- `switch_root` (busybox) hung/black-screened; the chroot-child + firmware_class.path combo
  is what boots.

## Verified on device (slot `_b`)
- `/proc/mounts`: `/dev/mmcblk0p69 / squashfs ro`; slot_suffix=_b; firmware_class.path set.
- `wlan0` present, auto-associated to <home-wifi> 5 GHz (−41 dBm), DHCP <lan-address>/24,
  ping 1.1.1.1 OK.
- Modem remoteproc0 `running`; ADSP/CDSP around; BT up.
- Shell on VELA00013 (ttyGS1) = rootfs view (root = squashfs).
- Known quirks: ttyGS0 shell currently lands in the initramfs root namespace (use ttyGS1
  for rootfs work; fix in next rootfs revision). udhcpc's default script cannot rewrite
  `/etc/resolv.conf` on a read-only rootfs (DNS config fails; IP works) — needs a custom
  udhcpc script writing to `/run`. Boot image must stay <32 MB.
