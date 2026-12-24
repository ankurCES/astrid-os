# VELA — a Rust, AI-first OS for the Pixel 3a (sargo)

Analysis of the connected device plus the system plan.
Date: 2026-12-13. Inputs: direct measurement over adb, postmarketOS device matrix,
and two independent research passes (`research/claude-report.md`,
`research/agy-report.md`).

---

## 1. Verdict

**Build a Rust userspace on a close-to-mainline Linux 6.x kernel. Do not build a kernel.**

A from-scratch Rust kernel (Redox/Asterinas-style) cannot drive this SoC: the display
controller, Adreno GPU, modem, Wi-Fi, camera ISP and DSP all need Linux-specific drivers
and load signed Qualcomm firmware. Writing those is multi-year work with no documentation,
and the result would still load the same closed blobs. Rust buys the most value in
userspace — the shell, the system services, the isolation model and the AI runtime —
where it is also debuggable on the real device.

**The OS is cloud-primary, local-reflex.** Local inference handles wake/gating, VAD,
intent routing, short replies and offline basics with a ~1B-class model. Anything larger
goes to the cloud. This is a hardware conclusion, not a taste: 4 GB RAM, no NPU, and no
usable Hexagon acceleration for transformer inference on an open OS.

**Two things get worse and must be accepted.** Camera quality drops from stock (no CamX,
HDR+, OIS tuning) to "good enough for vision input"; and carrier voice (VoLTE/IMS) plus
eSIM are unreliable on mainline. If stock-quality camera and reliable calls are
non-negotiable, the correct plan is different: Rust services + a Rust shell on an
AOSP/Lineage base (see §9).

---

## 2. What the device actually is (measured)

| | |
|---|---|
| Model | Google Pixel 3a, `sargo`, SKU G020G, rev MP1.0 |
| SoC | Qualcomm SDM670, 2× Cortex-A75 @2.0 GHz + 6× Cortex-A55 @1.7 GHz |
| ISA features | `asimdhp` present (FP16 NEON), **no `asimddp`** (no INT8 dot-product) — matters for quantized prefill |
| GPU | Adreno 615 (kgsl), Vulkan via vendor driver on Android; Mesa Freedreno/Turnip on mainline |
| DSP | Hexagon 685 + HVX (adsprpcd, cdsprpcd live); **no HTP/NPU** |
| RAM | 4 GB LPDDR4X; `MemTotal` 3,768 MB |
| Storage | 64 GB Micron **eMMC 5.1** (not UFS) — slow random writes, limited endurance |
| Display | 5.6" OLED 1080×2220 @60 Hz, 440 dpi, HDR10+HLG, corners r=38, 2.2–420 nit |
| Touch | Synaptics RMI4 (downstream driver `SYNAPTICS_DSX_v27`) |
| Cameras | rear 12.2 MP IMX363 (dual-pixel PDAF, OIS) + front 8 MP IMX355; CamX/CHI HAL |
| Audio | WCD934x family codec in Android HAL; sdm670-mainline uses CS35L36 amp + RT5514 mic DSP — **paths differ, verify** |
| Modem | integrated X12 LTE, baseband `g670-00145-220106-B-8048689`, SIM loaded, QRTR/GLINK |
| Wi-Fi/BT | WCN3990 (ath10k_snoc / hci_qca mainline), 802.11ac 2×2, BT 5.0 |
| GNSS | QTI GNSS HAL on Android; mainline GPS works, no A-GPS (slow first fix) |
| Security HW | Titan M (keystore/StrongBox, TEE), TrustZone `tz_a/b`, hypervisor `hyp_a/b` |
| Boot | A/B slots, `_a` active, **bootloader UNLOCKED** (`verifiedbootstate=orange`, `flash.locked=0`) |
| Kernel | Linux **4.9.292** downstream Qualcomm (not GKI), 1,547 config options, DRM_MSM + KGSL + ION + ashmem + binder built in |
| Android | 12 / SDK 32, Treble on, VNDK 32, HIDL HALs |

Kernel config confirms the vendor stack: `CONFIG_DRM_MSM`, `CONFIG_QCOM_KGSL`,
`CONFIG_ION`, `CONFIG_ASHMEM`, `CONFIG_ANDROID_BINDER_IPC="binder,hwbinder,vndbinder"`,
`CONFIG_MSM_ADSPRPC`, `CONFIG_IPA3`, `CONFIG_RMNET_IPA3`, `CONFIG_MSM_GLINK`,
`CONFIG_TOUCHSCREEN_SYNAPTICS_DSX_v27`, `CONFIG_SECURITY_SELINUX`, `CONFIG_ZRAM`,
`CONFIG_F2FS`, `CONFIG_DM_VERITY`, `CONFIG_LTO_CLANG`.

Partitions present (A/B unless noted): `xbl, xbl_config, abl, tz, hyp, aop, devcfg,
keymaster, cmnlib, cmnlib64, qupfw, modem, bluetooth, dsp? (via modem), boot, dtbo,
vbmeta, system, vendor, product, system_ext, metadata, persist, modemst1, modemst2, fsg,
fsc, misc, devinfo, frp, keystore, sec, spunvm, splash, ssd, storsec, limits, logfs,
rawdump, klog, cdt, ddr, dip, dpo, apdp, msadp, uefivar, ffufw, sti, toolsfv`.

**Read-only facts that constrain the plan:**
- eMMC with ~200 MB/s sequential and poor 4K random write → no swap on disk, ever; zram only.
- `persist`, `modemst1/2`, `fsg`, `fsc` hold IMEI / modem calibration / MACs. Wiping them is
  irreversible. Any flashing tool must use an allowlist.
- PBL → XBL → ABL → TZ/hyp are Google/Qualcomm-signed and fused. No custom bootloader, no
  custom TrustZone app, no Titan M firmware. KVM is unavailable (EL1 under Qualcomm hyp).

---

## 3. Feasibility gates (settle these before writing an OS)

| Gate | Test | Pass condition | Why it decides the design |
|---|---|---|---|
| G1 memory ceiling | build `llama-bench` for arm64, run on stock Android with Q4_K_M 0.5B/1B/1.5B/3B | ≥8 tok/s decode at 1B, ≥6 at 1.5B, prompt ≥15 tok/s at 512 tok | fixes local model size and context budget |
| G2 suspend | mainline booted from slot B, screen off 1 h | <30 mW idle, wake <300 ms | without it the phone cannot be a phone |
| G3 audio | record 16 kHz, playback speaker + headset | clean capture, no glitch, <60 ms latency | voice is the whole interface |
| G4 telephony | LTE data + SMS via QRTR/ModemManager | data + SMS work, calls best-effort | decides daily-driver claim |
| G5 camera | libcamera capture from IMX363 via CAMSS | stills usable as vision input | decides whether the camera is a sensor or a camera |
| G6 GPU compute | `ggml-vulkan` on Turnip, 1B prefill | beats CPU prefill without dropping frames | decides prefill strategy (vendor Vulkan 1.1 blocks it on Android; must be re-tested on mainline Turnip) |

G0 result: `docs/gates/G0-boot.md` (kernel boots on hardware; display binds after enabling `REGULATOR_QCOM_REFGEN`; firmware blobs + UI still to add).

G1 was run on stock Android: `docs/gates/G1-inference.md`. G1 can be re-run on the stock Android that is already booted; the rest need slot B.
Every gate has a number attached, so each is a decision, not an opinion.

---

## 4. Architecture

### 4.1 Base and boot chain

```
PBL → XBL → ABL (fastboot, AVB2, slot select)   [stock, signed, never touched]
        → boot_b : Image.gz (Linux 6.x sdm670) + sargo DTB + Rust initramfs
        → dtbo_b : erased (stock overlays conflict with mainline DTB)
        → vbmeta_b: verification disabled (unlocked boot; later re-signed with own key)
        → system_b: immutable EROFS rootfs
        → userdata: LUKS2 (AES-XTS-256) or fscrypt, unlocked in initramfs
```

- Kernel: `sdm670-mainline` fork pinned to an LTS tag (e.g. `sdm670-v6.16.x`), not a moving
  branch. It adds ~120 patches over mainline for modem, ADSP/CDSP, IPA, Wi-Fi/BT, NFC,
  venus, thermal, sound card, rear IMX363, drv2624 haptics and PM660 fuel gauge.
- Firmware blobs are read from the preserved `vendor_b` / `modem_a` partitions at boot
  (`remoteproc`, `ath10k`, `qca` BT, `a615_zap.mbn`). Vendor partition stays stock.
- Stage A keeps **slot A = stock Android 12** as a working rescue OS. All development goes to
  slot B, booted with `fastboot boot` first and only then flashed.
- Later, both slots run VELA for atomic updates; the bootloader's retry counters give
  rollback for free if `boot_control`-equivalent success marking is implemented.

### 4.2 Storage layout

| Partition | Use |
|---|---|
| `boot_b` (64 MB) | kernel + DTB + initramfs (initramfs <12 MB, static musl) |
| `system_b` (~3 GB) | EROFS rootfs, ~400 MB used, dm-verity root hash in signed cmdline |
| `vendor_b` | untouched stock blobs, read-only |
| `userdata` | `/data` LUKS2, `noatime`, `/data/models`, `/data/vault`, `/data/state` |
| `metadata`/`misc` | boot reason, slot success flag, pstore dedup |

`pstore`/`ramoops` is mandatory: no UART on this board. USB gadget ECM in initramfs gives a
network console before the UI exists.

### 4.3 System model — a capability microkernel in userspace

PID 1 is a Rust `initd` (~3 MB), not systemd. It mounts `/proc /sys /dev`, cgroup2, zram,
pstore; pre-opens device FDs; spawns a DAG of services; supervises with `pidfd`; enforces
restart backoff. No service starts as root: each gets a unique UID, its own mount/PID/IPC
namespaces, and only the FDs it was handed.

Services (each a separate crate, static musl unless it links C):

```
initd        PID1, mounts, supervisor, fd broker
hal-sensord  IIO sensors, touch evdev, power/volume buttons, pickup/tap IRQs
hal-audiod   sole owner of ALSA; capture ring, VAD/KWS, hardware mute, routing
hal-netd     netlink, iwd (Wi-Fi), BlueZ, ModemManager over qrtr; zbus confined here
hal-powerd   charge gauge, thermal, wakelocks, suspend policy
hal-camd     libcamera/V4L2, powered down unless leased by a turn
vaultd       keys, contacts, personal memory (SQLite + compact vector index)
ai-runtimed  model lifecycle, local inference, cloud clients, token streaming
agentd       conversation + tool orchestration; **holds no hardware or network FDs**
compositor   DRM/KMS, planes, input routing, lockscreen, approval overlay
shell-ui     Wayland client: conversation timeline, cards, thumb zone
```

IPC: `SOCK_SEQPACKET` Unix sockets over single-thread `tokio`, versioned enums in a shared
`ipc-proto` crate, `postcard` on the wire, `SCM_RIGHTS` for FD handoff. Bulk data (PCM,
camera dma-bufs, token deltas) uses `memfd` ring buffers + `eventfd`, zero copy.

Isolation ladder, applied to every service: seccomp-bpf allowlist (`seccompiler`),
**Landlock** path rules (`landlock`), capability drop (`caps`), `memory.max` in a cgroup2
slice, private `/tmp`, no shell, no dynamic linker where possible. The privileged action
flow is a capability token: `agentd` asks the policy broker, the broker asks the user via
the compositor's approval overlay, the token is single-use and expires in 60 s.

Rust/C boundary is explicit: Mesa, libcamera, ALSA, BlueZ and ModemManager stay C and are
wrapped. zbus and D-Bus are used because those daemons already exist and work; rewriting
NetworkManager or ModemManager in Rust is not a good use of the project.

### 4.4 AI runtime

Four tiers, one scheduler, hard budgets:

| Tier | Content | Budget | Where |
|---|---|---|---|
| T0 reflex (always hot) | VAD (Silero ~2 MB), KWS, intent/router (~35 MB), embedder (~25 MB) | 80 MB | CPU, int8 |
| T1 turn-local | STT (Whisper-tiny / Moonshine-tiny Q5, 80–120 MB), TTS (Piper/Kokoro q, 90–140 MB) | 260 MB | CPU NEON fp16 |
| T2 local brain | 1–1.5B Q4_K_M + 2K KV | 1.3–1.6 GB | CPU 2×A75 (+2 A55), `ggml` |
| T3 cloud | frontier model, vision, long context, RAG | — | LTE/Wi-Fi, streaming |

Routing rule: T0 always local. T1 local by default, cloud if online and the answer needs
quality. T2 only for offline, privacy-strict or latency-critical turns; T2 and T1 are
mutually exclusive residency (evict STT/TTS first). T3 is the default for anything
requiring reasoning, tools-with-web, images or >2K context.

GPU policy: `ggml-vulkan` on Turnip for **prefill only**, dispatched in <8 ms chunks so the
60 Hz compositor never stalls; decode stays on CPU. `wgpu` is rejected for LLM inference
(missing fused quantized kernels); it is fine for effects. `llama.cpp` OpenCL is not an
option: the vendor OpenCL driver is Android-only and A6xx is explicitly unsupported upstream.
Hexagon is rejected for inference: no HTP, V65-class HVX, Android-only `libcdsprpc`, closed
toolchain and redistribution terms. It is used only for audio routing via the stock ADSP
firmware.

Memory budget (of 3,768 MB): kernel+CMA+zram 380, HALs+initd 180, compositor+shell 260,
audio 80, agentd+vaultd+network 160, page cache headroom 450, AI arena ≤2,200 (typical
1,500–1,900). zram 512 MB lz4. cgroup OOM kills `ai-runtimed` and only it.

Measured on the device (`docs/gates/G1-inference.md`): Qwen2.5-0.5B Q4 = 17.8 tok/s decode /
36.6 prefill, 1.5B = 5.4 / 11.6, 3B = 3.0 / 5.3, all at 8 threads. 7B impossible (4.2 GB
weights > RAM; mmap from eMMC ≈ 0.05 tok/s). Prefill dominates: 1K tokens on 1.5B ≈ 90 s, so
context stays ≤1–2K and KV is cached per conversation. Thread scaling is monotonic to 8
threads; the "2×A75 only" assumption was wrong.

Always-on hotword in deep sleep is **not** possible without Qualcomm's ADSP sound-trigger
stack. Design consequence: listening is hardware-gated — power-button hold, pickup sensor,
or double-tap — which wakes the AP in <200 ms into `hal-audiod`. Continuous hotword runs
only while charging or screen-on, and the UI says which mode is active.

### 4.5 UI: the assistant is the home screen

No launcher, no icon grid, no window chrome. OLED-black canvas, four layers:

1. **Conversation home** — live voice/text timeline, pinned running tasks (call, timer, ETA),
   status strip inset for r=38 corners, mic/camera/route badges driven by hardware truth.
2. **Generative cards** — typed tool schemas rendered as native widgets (call, calendar,
   route, media, settings); they disappear when the task does. Rendering comes from the
   schema, not from the model's HTML.
3. **Approval overlay** — owned by the compositor, not `shell-ui`; dims the screen and
   requires a physical tap or power-button press before SMS, calls, uploads, payments or
   vault reads. `agentd` cannot draw it or fake it.
4. **Utility escapes** — native dialer, SMS, camera snapshot, settings; plus an on-demand
   sandboxed WPE WebKit surface for OAuth and banking, torn down on close (~250–400 MB back).

Compositor: custom `smithay` on DRM/KMS with atomic modesetting and overlay planes; shell is
an unprivileged Wayland client using `slint` (or `iced`). Input: full-screen swipe zones,
thumb-reach push-to-talk; the gesture vocabulary is small on purpose.

Legacy Android apps: **not supported.** Waydroid needs 1.1–1.5 GB idle, which collides with
the AI arena, and Play Integrity fails on an unlocked bootloader with no Titan M access, so
banking and DRM apps break anyway. Escape hatch: reboot slot A into stock Android.

### 4.6 Security and privacy

- Boot: unlocked for development; before daily use, enrol an own AVB key
  (`avbtool` → `avb_custom_key` → `fastboot flashing lock`), boot state YELLOW, rootfs
  verified by dm-verity with the root hash in the signed cmdline. Locking wipes userdata —
  do it once, at Phase 4.
- Data: LUKS2 AES-XTS-256 with argon2id, passphrase or PIN stretched in initramfs. Titan M
  Weaver/StrongBox is not reachable from a non-Android OS; hardware-backed attempt limiting
  is lost, so use a long passphrase and a TEE-free threat model.
- Runtime: per-service UID + Landlock + seccomp + cgroup; no ambient network; `hal-netd` is
  the only process with sockets, and it logs every destination. Mic and camera are leased,
  never opened twice; a hardware-truth indicator is drawn by the compositor.
- Memory: conversations live in SQLite under `vaultd`; embeddings in a local index; one
  switch exports or shreds everything. Cloud calls leave through one client with a visible
  per-request data class (text / audio clip / image crop).
- Updates: A/B with signed images, boot-success marking, automatic rollback, no downgrade.

### 4.7 Repo shape

```
vela/
  kernel/            pinned sdm670-mainline tag + defconfig + dtb build script
  boot/              initramfs (Rust), avb signing, flash tool with partition allowlist
  crates/
    initd/ ipc-proto/ ipc-rt/ hal-sensord/ hal-audiod/ hal-netd/ hal-powerd/
    hal-camd/ vaultd/ ai-runtimed/ agentd/ compositor/ shell-ui/ velactl/
  models/            manifest, quantize scripts, downloader with checksums
  image/             erofs build, dm-verity, OTA bundles
  tools/             flash.sh (allowlist), bench.sh (llama-bench), power.sh
  docs/              this plan, gate results, ADRs
```

---

## 5. Roadmap with gates

| Phase | Weeks | Work | Exit criteria |
|---|---|---|---|
| 0 Measure ✅ | 1 | G1 on stock Android: `llama-bench` for 0.5/1/1.5/3B, thermal soak, `perf` on STT/TTS; back up `persist`/`modemst*`/`fsg` | model size fixed by data; backups verified by hash |
| 1 Boot ◐ | 2–3 | mainline kernel `fastboot boot`, initramfs with USB-ECM + SSH, OLED test pattern, touch, Wi-Fi, pstore | G2, G3 partially, screen+touch+net+panic capture on real hardware |
| 2 Rootfs | 4–6 | EROFS rootfs on `system_b`, `initd`, HALs, IPC, cgroups, Landlock; audio record/play; LTE data+SMS | G3, G4 pass; cold boot <10 s; service kill/respawn <500 ms |
| 3 AI | 7–10 | `ai-runtimed`, T0–T2 models, routing, cloud client, cgroup OOM behaviour, power profiling | voice turn <3 s local / <1.5 s cloud; 5-min thermal run down <25% of baseline tok/s |
| 4 Shell | 11–16 | smithay compositor, conversation UI, cards, approval overlay, dialer/SMS/camera | 60 Hz sustained; rogue-agent test blocked by overlay; wake→capture <300 ms |
| 5 Daily driver | 17–24 | encryption, A/B OTA + rollback, WebKit escape, power tuning, relock with own key | 24 h standby + 30 voice turns on one charge; broken-slot rollback proven; 7 days personal use |

Each phase ends with a written gate result in `docs/gates/`. If a gate fails, the plan
changes there rather than later.

---

## 6. Risks, ranked

1. **Suspend/standby power.** Mainline sdm670 suspend has known regressions (WCN3990, modem
   wakeups, ADSP resume). A phone that loses 10%/h asleep is not a phone. Mitigation: power
   profiling from Phase 1, wakelock audit in `hal-powerd`, hardware-gated listening only.
2. **The 4 GB cliff.** STT + LLM + TTS + compositor + WebKit do not co-exist. Mitigation:
   exclusive residency tiers, hard cgroup caps, 2K context, cloud-primary routing.
3. **Telephony gaps.** VoLTE/IMS and eSIM provisioning are unreliable on mainline; 3G
   shutdowns make that a real problem in some markets. Mitigation: LTE data + VoIP, or accept
   slot A for calls during the transition.
4. **Brick risk and eMMC wear.** Corrupting `xbl`/`abl`/`tz` or wiping `modemst*` is final —
   no public EDL firehose for this device. AI databases write constantly. Mitigation:
   allowlisted flashing only, slot A rescue, zram-only swap, RAM-buffered logs.
5. **Maintenance drift.** The sdm670 fork tracks upstream; each kernel bump can regress
   blobs. Mitigation: pin LTS tags, keep a known-good kernel in slot A, keep custom surface
   (drivers, patches) as small as possible.
6. **Rust/C boundary erosion.** Mesa, libcamera, BlueZ, ModemManager are C. Mitigation: every
   C dependency lives behind one `-sys` crate with a documented safe wrapper; no C in the
   control plane.

---

## 7. What was rejected, and why

- **Own Rust kernel (Redox/Asterinas/Theseus).** No drivers, no firmware loading, no
  Qualcomm documentation; AArch64 support is VM-grade. Years of work to reach a black screen.
- **seL4 + Linux driver VM.** Wastes RAM and CPU on a 4 GB device and still needs the same
  Linux drivers for the same blobs.
- **Vendor 4.9 kernel + Halium/libhybris.** Every feature works (Ubuntu Touch proves it) but
  it pins the OS to Android 9 blobs, a 4.9 kernel with no security updates, bionic in the
  stack, and no modern isolation primitives (no Landlock, no io_uring, no pidfd). That is
  "Android with a different shell", not the requested OS.
- **Waydroid/Android-container on mainline.** 1.1–1.5 GB idle, Play Integrity broken.
- **QNN/SNPE on Hexagon.** No HTP, V65 HVX, Android-only runtime, closed redistribution.
- **OpenCL/watchOS-style GPU decode.** Vendor OpenCL is Android-only; A6xx unsupported by
  llama.cpp's OpenCL backend; bandwidth-bound anyway.

---

## 8. Decisions (recorded 2026-12-13)

1. **Camera and calls: degraded accepted.** Mainline stack, no CamX, no IMS guarantee. Slot A
   stays stock Android as the fallback for anything that must be stock-quality.
2. **Cloud-primary.** T3 is the default path for anything beyond reflex/short replies; local
   tiers handle VAD, routing, device control, offline and privacy-marked turns.
3. **No third-party apps.** Native screens + on-demand WebKit escape only. Waydroid stays
   rejected, so the full 2.2 GB AI arena remains available.

Consequence: §9 is closed; the base is mainline and the shell is the only UI. Next action is
Gate 1 (G1): run `llama-bench` against the booted stock Android to replace the model-size
estimates with measured tok/s.

## 9. Alternative base, if 1 answers "stock camera and calls"

Keep slot A stock Android as the base, and build VELA as a **product layer**: Rust
`initd`-lite, Rust `ai-runtimed`, Rust compositor/shell as an Android surface, HALs through
binder (`binder` crate / AIDL bindings), Rust services alongside the AOSP system server.
You get CamX quality, IMS calls, Titan M and Play-Integrity-adjacent behaviour, but you
inherit Android's boot, update and permission model, and the "OS" claim weakens to "a
different phone experience". The userspace crates in §4.7 port over almost unchanged.

---

## Appendices

### A. Evidence

- Measured: `device-profile.md`, `/tmp/sargo.config` (pulled from `/proc/config.gz`).
- Mainline DT: `arch/arm64/boot/dts/qcom/sdm670-google-sargo.dts` (torvalds/linux master).
- Kernel fork: `gitlab.com/sdm670-mainline/linux`, tag `sdm670-v6.16.3`.
- Device matrix: postmarketOS wiki `Google_Pixel_3a_(google-sargo)` — mainline yes; screen,
  touch, 3D, BT, SMS, data, sensors, FDE work; audio/camera/Wi-Fi/GPS/calls/NFC partial;
  battery partial; USB-OTG broken; fingerprint (FPC1020 via QSEECOM) and Titan M unsupported.
- Ubuntu Touch sargo (Halium 9, vendor 4.9.124): feature-complete except VoLTE, requires
  downgrade to Android 9.
- Full research: `research/claude-report.md`, `research/agy-report.md`.

### B. Open discrepancies to resolve on hardware

- Audio: Android HAL reports WCD9340; the mainline sound card uses CS35L36 + RT5514. Confirm
  which capture/playback paths the fork actually drives before designing `hal-audiod`.
- Exact partition sizes (blockdev was permission-denied as `shell`): get them with
  `fastboot getvar all` and `ls -l /dev/block/by-name` as root in the initramfs.
- Panel: confirm the DSI panel compatible string in the pinned DTB matches this unit
  (`samsung,s6e3fa7-ams559nk06` upstream) — an OLED variant mismatch means a black screen.
- Suspend: measure with `powertop`/`rtcwake` before committing to always-on listening.

### C. First commands

```
# gate 1, on the stock Android that is already booted
adb push llama-bench /data/local/tmp/ && adb shell /data/local/tmp/llama-bench -m /data/local/tmp/qwen2.5-0.5b-q4_k_m.gguf

# backups before touching anything
for p in persist modemst1 modemst2 fsg fsc; do adb shell su -c "dd if=/dev/block/by-name/$p" > $p.img; done
# (root is required; use a rooted boot image or the initramfs, not the stock shell)

# dry run: boot the kernel without flashing
fastboot boot boot-vela.img
```

`boot-vela.img` is the only artifact that ever touches the device in Phase 1. Nothing is
flashed to `system`/`vendor` until the initramfs can serve a shell over USB.

## Phase 3.5 additions (roadmap, 2026-12-21)

- **Camera vision ("cactus-class" fast VLM):** capture via CAMSS (`v4l2-ctl` UYVY frame →
  convert to BMP in Rust, no JPEG encoder needed — stb_image inside llama.cpp reads BMP) →
  `llama-mtmd` with **Qwen2.5-VL-2B-Instruct** q4_k_m (~1.9 GB) + mmproj q8_0 (~350 MB) on
  `/models/vision/`; evicts the T2 resident while running (cgroup handles OOM order);
  `vela-vision ask "describe this"` command + camera button on the shell; UI shows the
  captured frame + answer. Target: frame capture <1 s, vision answer <8 s.
- **Duplex voice ("walkie-talkie → phone call") two designs:**
  - Local fast path: resident T2 + **Piper** (static musl build) for natural local TTS +
    streaming partial STT (whisper with VAD chunking); barge-in by VAD.
  - Cloud duplex: **MiniMax T2A streaming** (websocket, PCM chunks) + cloud ASR when
    available; barge-in via local VAD cancels current TTS and starts capture. Target
    latency <700 ms first audio. UI: continuous call-style mode toggle in shell.
- **Tailscale arm — DONE (this build):** `tailscaled --tun=userspace-networking` +
  `tailscale up` (authkey via `/etc/vela/tailscale.conf`, else login URL in
  `/run/tailscale.log`); dropbear SSH (key-only, `-R`) on port 22 → the phone is
  reachable/controllable over the tailnet as an extension of the workstation.
- **Forest background — DONE:** animated parallax pine-forest + moon + stars on the
  framebuffer behind the UI (offscreen buffer → single flush, no flicker).

- **Generative ASCII UI engine plan:** `docs/GENERATIVE-ASCII-UI.md` (ephemeral turn display, theme resolver, scene composer DSL, widget synthesizer, cloud-authored validated scene specs, build order).
