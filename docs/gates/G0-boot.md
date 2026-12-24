# Gate G0/G2 — first mainline boot on the physical Pixel 3a

Date: 2026-12-13 (session clock later drifted across a week; device untouched in between).
Status: **kernel boots on hardware, display pipeline binds, no UI yet.**

## What was built
- Source: `sdm670-mainline/linux` tag `sdm670-v7.3.7` (the fork behind postmarketOS/Nura).
- Toolchain: Debian 12 container on the Mac, `gcc-aarch64-linux-gnu` 12.2.0, `-j8`.
- Config: pmOS config as base, then every `=m` converted to `=y` (our initramfs carries no
  kernel modules). Extra settings required:
  - `CONFIG_REGULATOR_QCOM_REFGEN=y` — **the** display fix. Without it the DSI PHY has no
    `refgen` supply, `msi_dsi` defers, `msm-mdss` probe fails `-110` (ETIMEDOUT).
  - `CONFIG_DRM_PANEL_SAMSUNG_S6E3FA7=y` (panel must be built-in), `CONFIG_DRM_MSM=y`.
  - `CONFIG_NETFILTER_XT_TARGET_TCPMSS` disabled: the fork's Makefile references a source
    file that does not exist in the 7.3.7 tarball → build breaks with `=y`.
- Image: `Image.gz` 21.2 MB, `sdm670-google-sargo.dtb` 102,549 B.
- Boot image: header v0 (`ANDROID!`), page 4096, kernel_addr 0x8000, ramdisk_addr
  0x1000000, DTB **appended to kernel** (gzip + dtb), ramdisk = Alpine minirootfs 3.22
  + `/init` that brings up a configfs USB gadget (NCM + ACM), a shell on `ttyGS0` and a
  paced boot log on the serial console. Packer: `build/pack_bootimg.py`.
- Loaded with `fastboot boot build/vela-boot.img` — **nothing was flashed**; slot A stock
  Android is untouched. Bootloader: unlocked, `current-slot: a`.

## Observed on the device
- `uname -r` = 7.3.7-sdm670, 8 CPUs, `MemTotal` 3,649,748 kB.
- USB serial shell works (single reader + raw termios; earlier corruption was two shells
  and the kernel console sharing `ttyGS0`, plus XON/XOFF on the host side).
- Display: `card0`, `card0-DSI-1` = **connected / enabled**, `fb0` 1080×2220,
  backlight `ae94000.dsi.0` max 1023, DPU hw rev 0x40010000, `msm 1.13.0` initialised.
- Input: `Synaptics S3706B` touch, `drv2624:haptics`, `pm8941_pwrkey`, `gpio-keys`.
- IIO: only PMIC ADCs so far (motion sensors sit behind ADSP FastRPC — not started).

## Still missing (firmware not in initramfs)
`adsp.mbn`, `cdsp.mbn`, `ipa_fws.mbn`, `venus.mbn`, `qca/crbtfw21.tlv`, GPU microcode
(`a630_sqe.fw` requested by DPDriver → adreno probe incomplete; PMOS ships a615_zap).
All exist on the stock `vendor` partition — next step is copying them into the initramfs
under `/lib/firmware/qcom/sdm670/sargo/`. Wi-Fi, modem, audio (ADSP), GPU, video, camera
all stay dead until then.

## Not yet tested
- Suspend/resume power (G2), audio capture/playback (G3), modem/SMS (G4), camera (G5).
- Whether the panel actually lights (driver state says yes; needs a human look at the
  screen and a bright framebuffer + backlight write).

## Gotchas worth keeping
- macOS `/tmp` sweeping deleted build inputs mid-session (files with archive mtimes older
  than 3 days; `tar` must be used with `-m`). Build outputs now live in `Pixel/build/`.
- `/proc/config.gz` from Android was useful for the stock kernel inventory only.
- Kernel tarball: GitLab `/-/archive/sdm670-v7.3.7/linux-sdm670-v7.3.7.tar.gz`.

## Firmware pulled and loaded (2026-12-18)

Stock `/vendor/firmware` is unreadable both from adb shell (permission) and from mainline
(vendor_a is inline-encrypted; raw ext4 mount gives bad directory entries). The `modem`
partition is plain vfat and mounts read-only in mainline, but holds only modem blobs.
Working source = the packages pmOS itself uses:

- `TheMuppets/proprietary_vendor_google_sargo` @ `c631f0f` (adsp, cdsp, venus, wlanmdsp,
  crbtfw21.tlv, crnv21.bin, a615_zap.mdt+b*, ipa_fws.mdt+b*, jsn, acdb)
- `flamingradian/firmware-google-sargo-modem` @ `34bbe2c` (mba.mbn, modem.mbn, modemr.jsn)
- `linux-msm/pil-squasher` (compiled in the Debian container) → a615_zap.mbn, ipa_fws.mbn
- Alpine `linux-firmware-ath10k` (WCN3990 firmware-5.bin + board-2.bin, zstd-decompressed)
- Alpine `linux-firmware-qca` (fallback, vendor copies used)

Layout in the initramfs: `/lib/firmware/qcom/sdm670/sargo/`, `/qca/`,
`/ath10k/WCN3990/hw1.0/`. `modem.mbn` (69 MB) is held back from the ramdisk to stay under
the boot partition size; it moves to the real rootfs later.

Result with firmware present:
- remoteproc `adsp` and `cdsp`: **running**; IPA driver initialized and setup completed.
- Bluetooth: WCN399x probe, QCA ROM 0x0201, patch `crbtfw21.tlv` + `crnv21.bin` downloaded,
  "QCA setup on UART is completed" → `hci0` exists.
- GPU: DPU bound the GPU (a3xx_ops), fb0 registered; GMU (`506a000.gmu`) still unbound and
  `qcom/a630_sqe.fw` missing (harmless so far).
- Display: `card0-DSI-1` connected (the probe-time "DSI PLL lock failed" print still
  appears once; panel ends up enabled).
- Wi-Fi: `ath10k_snoc` bound to `18800000.wifi` but no `wlan0`/ieee80211 device yet —
  next: check `devices_deferred`, supply names (`vdd-3.3-ch1`), and whether the WCN3990
  board file must be the sargo-specific `bdwlan-sargo.bin` renamed `board-2.bin`.

## Display — resolved (2026-12-18)

The panel worked all along; the framebuffer was in `FB_BLANK_POWERDOWN` (`fb0/blank` = 4)
with backlight already 1023. Unblanking (`echo 0 > fb0/blank`), binding fbcon
(`vtcon1/bind=1`) and writing to `/dev/tty0` puts text on the 1080×2220 OLED. On hardware
the init prints a status block to `/dev/tty0` after fbcon binds:
`VELA bring-up: 7.3.7-sdm670 on Pixel 3a (sargo)` + ram/cpus/drm/remoteproc/bt/net/errors.
Noise pattern to /dev/fb0 also displays. Display gate: PASS.
