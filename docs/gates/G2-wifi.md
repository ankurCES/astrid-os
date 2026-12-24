# Gate G2 — Wi-Fi on mainline (WCN3990): in progress

## Where it stands
`ath10k_snoc` binds, probes fully ("snoc probe"), registers its 12 CE IRQs (`WLAN_CE_0..11`),
and then waits for the **WLFW QMI service (id 0x45) to appear over QRTR**. It never does,
so no `wlan0` and no ieee80211 device.

## What was found
- QRTR is the transport: `ath10k_qmi_init()` registers a QRTR lookup for service 0x45
  (`qmi_add_lookup`), QRTR name server (kernel `ns.c`) broadcasts it, and no node answers.
- Enabled QRTR ftrace events (`/sys/kernel/debug/tracing/events/qrtr`) and restarted each
  remoteproc to enumerate announced services:
  - ADSP (node 5): 15, 24, 43 (ssctl), 51, 66 (servreg-notif), 232, 347, 364, 400, 769
  - CDSP (node 10): 15, 24, 51
  - modem (node 0): 43, 66
  - **none announces 69 (0x45 WLFW)**.
- Bootloader cmdline keeps `console=null`; our `console=tty0` is dropped (display still works
  via manual fbcon bind).
- `ath10k_core.debug_mask=0xffffffff` on the cmdline gives full probe logs.

## Modem + rmtfs (needed side-quest, now working)
- Without `modem.mbn` in initramfs, remoteproc0 (modem) stays offline; booting it with
  `echo start > /sys/class/remoteproc/remoteproc0/state` works (mba.mbn → MBA → modem.mbn)
  and IPA comes up, but the modem **crash-looped every ~40 s** (bye/hello in QRTR trace).
- Built `rmtfs` (linux-msm/rmtfs + libqrtr, dynamic glibc, run through Debian's
  `ld-linux-aarch64.so.1 --library-path /usr/lib/glibc`) into the initramfs with
  `/dev/disk/by-partlabel` symlinks; init starts rmtfs then starts remoteproc0.
- Result: modem stays `running`, `rmnet_ipa0` appears, rmtfs log shows it serving EFS
  (it rejects `/boot/modem_fsg_oem_1/2`, which sargo doesn't have — harmless).

## Next hypotheses for WLFW
1. The ADSP's WLAN PD (`wlanmdsp.mbn`) is not loaded, so no WLFW service is announced.
   The ADSP gets files through FastRPC (`hexagonrpcd` in pmOS) — not present in our
   initramfs. Try adding hexagonrpcd (linux-msm/hexagonrpc, Rust) and the sensor registry.
2. In-kernel `qcom_pd_mapper` is built and advertises SERVREG_LOC (64) to the modem;
   modem announces 43/66 only. Verify modem actually requested the `msm/modem/wlan_pd`
   (instance 180) map (trace QMI traffic between node 1:16384 and node 0).
3. Check that `/lib/firmware/qcom/sdm670/sargo/wlanmdsp.mbn` matches what ADP/PD loader
   expects (we ship the vendor copy + `linux-firmware-ath10k` WCN3990 firmware-5.bin /
   board-2.bin under `ath10k/WCN3990/hw1.0/`).

## Working image state (`build/vela-boot.img`)
kernel 7.3.7-sdm670; initramfs has firmware (adsp, cdsp, modem, mba, venus, wlanmdsp,
a615_zap.squashed, ipa_fws.squashed, jsn, qca BT, ath10k WCN3990, Global_cal.acdb), rmtfs,
configfs USB gadget (NCM+ACM), shell on ttyGS0, status block on tty0. Nothing flashed.

## Update — rmtfs unblocks the modem stack

With `rmtfs` running before `remoteproc0` is started (now done from `/init`):
- modem stays `running`, no crash loop; `rmnet_ipa0` exists.
- QRTR trace on modem restart: the modem (node 0) now announces **40 services**
  (ids 1–12, 15–18, 21–24, 26, 29, 33, 34, 36, 41, 42, 43, 47, 48, 49, 51, 54, 55, 66,
  68, 71, 74, 77, 231, 4098). **Still no 0x45 (69, WLFW).**
- ADSP (node 5) announces 13 services, CDSP 3; none is 69.

Conclusion so far: the WLFW QMI service that `ath10k_qmi` looks up over QRTR is not
advertised by any remoteproc we have started (adsp, cdsp, modem). On mainline sdm845 the
same driver works, so something in our stack prevents the WLAN protection domain
(`msm/modem/wlan_pd`, instance 180, files `kernel/elf_loader` + `wlan/fw`) from loading, or
a userspace helper (pmOS ships `hexagonrpcd`, FastRPC file server — hexagonrpcd serves
`acdb`, `dsp`, `sensors/config`, `sensors/registry`, `socinfo` to the DSPs) is required
before the ADSP/modem can host it. Not yet built into the initramfs.

## What works now without Wi-Fi
Display, touch, haptics, ADSP+CDSP, IPA + `rmnet_ipa0`, modem running, Bluetooth `hci0`.

## hexagonrpcd + ADSP fastrpc (2026-12-19)

- Built `hexagonrpcd` (linux-msm/hexagonrpc, pure C) static aarch64 into the initramfs
  with `-R /usr/share/qcom/sdm670/Google/sargo` and the vendor `dsp/`, `sensors/config/`,
  `sns_reg.conf`, `Global_cal.acdb`. Wrapped in a 1 s restart loop (like pmOS's systemd unit).
- Found `/dev/fastrpc-adsp` was missing: `sdm670.dtsi` marks only the CDSP fastrpc node
  `qcom,non-secure-domain`; the ADSP node lacked it, so the driver only exposed
  `/dev/fastrpc-adsp-secure`. Patched the DTS (added `qcom,non-secure-domain;` to the adsp
  fastrpc node), rebuilt `sdm670-google-sargo.dtb` (102,561 B) → `/dev/fastrpc-adsp` now
  appears and hexagonrpcd attaches and stays up (one "Could not open .//lowi//lowi_lp.conf"
  is benign).
- ADSP is restarted in init after hexagonrpcd starts so its boot can use the file server.
- Result: still no `wlan0`, still no WLFW (0x45) service; `ath10k_snoc` unchanged.

## State of the bring-up image (what to keep, what to question)
- Works: display/fbcon, touch, haptics, adsp+cdsp (with hexagonrpcd), modem+rmtfs+IPA
  (`rmnet_ipa0`), Bluetooth hci0, USB gadget console.
- Blocked: Wi-Fi (WLFW QRTR service absent from every remoteproc), camera, audio routing.
- Next debug ideas: trace QMI traffic between modem/client and the kernel pd-mapper
  (SERVREG) to confirm the `msm/modem/wlan_pd` (inst 180) map is delivered; compare against
  a working pmOS sargo boot (kernel 6.11.3 in pmaports vs our 7.3.7 — a regression in the
  fork between those versions would explain why pmOS users have Wi-Fi and we don't);
  or try booting the pmOS 6.11.3 kernel with the same initramfs.

## Kernel 6.11.3 test (2026-12-19) — no change

Built `sdm670-v6.11.3` (the version pmaports actually packages) from the same fork with the
6.11.3 pmOS config (all `=m` → `=y`, `REGULATOR_QCOM_REFGEN=y`, panel built-in,
`NETFILTER_XT_TARGET_TCPMSS` off — same missing-source trap), patched the adsp fastrpc node
with `qcom,non-secure-domain` the same way, packed with the identical initramfs
(`build/vela-boot-611.img`, Image 18.3 MB + dtb 100,433 B).

Result on hardware: `Linux 6.11.3-sdm670`, display/console/remoteproc/modem behave the same;
`ath10k_snoc` probes and still waits for WLFW (0x45); **no `wlan0`**. So the blocker is not a
7.3.7 regression.

## Remaining difference vs a working pmOS install
pmOS uses userspace `pd-mapper` / modules loaded late by udev, we use the in-kernel
`qcom_pd_mapper` (=y). The in-kernel mapper only serves domain names/instance IDs (no file
entries). If the modem's `msm/modem/wlan_pd` needs file info from userspace pd-mapper before
it can load `wlanmdsp.mbn`, that would explain the missing WLFW service. Not yet tested.
Decisive comparison: boot the stock pmOS/Nura boot.img and watch QRTR trace for service 0x45.

## SOLVED (2026-12-19) — missing piece: tqftpserv

Compared against the stock Nura (pmOS) rootfs image (`nura-root.img.xz` → sparse → raw →
GPT p2 ext4 → debugfs rdump): Nura enables `tqftpserv.service` and `hexagonrpcd-*`,
`rmtfs`, `q6voiced`, `wpa_supplicant`, `NetworkManager`. No userspace pd-mapper; same
firmware tree as ours; kernel 7.3.7-sdm670 (modules).

`tqftpserv` (linux-msm/tqftpserv) is the QRTR TFTP firmware-file server that serves
`/lib/firmware/...` files to remote processors when they ask over QRTR. Without it the
modem/ADSP never fetched `wlanmdsp.mbn`, so the WLAN PD never loaded and no WLFW (0x45)
service was announced.

Built static aarch64 (needs `-DHAVE_XZ -DHAVE_ZSTD` or the decompress headers collide; links
libqrtr static, liblzma, libzstd), put at `/usr/bin/tqftpserv`, started from `/init` in a
restart loop before the remoteproc restarts. Both `build/vela-boot.img` (7.3.7) and
`build/vela-boot-611.img` (6.11.3) now include it.

Result on hardware (6.11.3 image):
- `[18.48] ath10k_snoc … wifi fw qmi service found` → QMI WLFW connects, MSA ready, chip
  0x30214, fw WLAN.HL.2.2.5-00426 (android 12 vendor wlanmdsp), board-2.bin accepted.
- **`wlan0` appears**; `ip link set wlan0 up` works (random MAC when stock MAC not
  provided; normal).
- Still needed for real connectivity: wpa_supplicant/iw or iwd in a real rootfs (the
  initramfs has none; scan/associate was not exercised here).

Full WiFi bring-up recipe on this device: firmware tree + rmtfs + tqftpserv + hexagonrpcd +
modem/adsp remotes (+ non-secure-domain DT patch for ADSP fastrpc). Those five userspace
pieces are what pmOS ships; the kernel side was already fine.

## Scan test (2026-12-19) — Wi-Fi gate PASS

Added Alpine aarch64 `iw` + `wpa_supplicant` (+ libnl3, libcrypto/libssl, libdbus, libpcsclite)
to the initramfs, booted, `ip link set wlan0 up`, `iw dev wlan0 scan`:
- 27 BSS found; SSIDs on 2.4 GHz and 5 GHz (e.g. `NETGEAR87-5G`, `..._5G`); signal -31..-67 dBm.
- `iw dev` shows phy#0, managed interface, random MAC (vendor MAC file not provided).
- Association/DHCP not exercised (no credentials); wpa_supplicant is present for when a test
  AP is supplied.
Nothing was flashed; Android on slot A is untouched.

## Association + internet (2026-12-19) — Wi-Fi fully working

`wpa_supplicant` (nl80211) with the user's home SSID:
- associated on **5 GHz (freq 5785, ch 157), 80 MHz, VHT-MCS9 NSS2, 780 Mbit/s**, CCMP,
  signal −44 dBm (hw generation 5).
- IPv6 SLAAC address obtained automatically; busybox `udhcpc` got IPv4 <lan-address>/24,
  gw <lan-address>, DNS 75.75.75.75/76.76 (from DHCP).
- `ping` gateway and `1.1.1.1`: 0% loss, ~16–23 ms.

Wi-Fi gate: PASS end-to-end (firmware → WLFW → wlan0 → scan → WPA2 association → DHCP →
internet). All from the initramfs in RAM; nothing flashed.
