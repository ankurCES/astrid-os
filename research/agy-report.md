# System Architecture: Custom Rust AI-First OS for Google Pixel 3a (`sargo`)

## Hardware Reality & Premise

An AI-first OS on the Google Pixel 3a (`sargo`, SKU G020G) must obey hard silicon limits: Qualcomm SDM670 (**2x Kryo 360 Gold A75 @ 2.0 GHz + 6x Silver A55 @ 1.7 GHz**), **Adreno 615 GPU**, **Hexagon 685 DSP (HVX)**, **3.68 GB usable RAM (`MemTotal`)** over 2x16-bit LPDDR4X-1866 (**~14.9 GB/s peak, ~10–12 GB/s usable**), and **64 GB Micron eMMC 5.1**. There is **no NPU**, and Kryo 360 supports `asimdhp` (FP16 NEON) but **lacks `asimddp` (INT8 dot-product)** and `i8mm`. Consequently, `sargo` **cannot** run 7B+ local LLMs, **cannot** host an Android container alongside local inference, and **cannot** run low-power always-on hotword detection via Qualcomm's closed DSP stack on an open OS. The OS must be **lean, capability-isolated, and hybrid cloud-primary / local-reflex**.

---

## (a) Kernel and Base Strategy

### Selected: Close-to-Mainline Linux 6.x (`qcom-sdm670`) + Pure Rust Userspace

- **Mainline Linux 6.x + Rust userspace (Selected):** `google-sargo` has a mature close-to-mainline port (`linux-postmarketos-qcom-sdm670`) supporting DRM/MSM OLED, Mesa Freedreno/Turnip (Adreno 615 OpenGL + Vulkan 1.3), WCN3990 Wi-Fi (`ath10k_snoc`) and BT, WCD9340 audio (`q6dsp`/ALSA), X12 LTE data/SMS (`qrtr`/`rmtfs`/`ModemManager`), Synaptics touch, IIO sensors (BMI160, TMD2725, AK0991X, BMP380), USB-C PD, and `fastrpc`. Linux 6.x provides `Landlock`, `seccomp`, `cgroups v2`, `pidfd`, `io_uring`, and atomic DRM/KMS cleanly.
- **Downstream 4.9.292 + Android HALs (Rejected):** Linux 4.9 is EOL (Jan 2023), lacks `io_uring`, Landlock, `pidfd`, and DRM/KMS (stuck on `sde`/`kgsl`), and forces carrying Bionic, VNDK 32, HIDL, Binder, and `libhybris`—an Android fork, not a Rust OS.
- **Microkernel — seL4 / Asterinas / Redox (Hard Reject):** Zero public datasheets for SDM670 PMICs, Adreno 615, WCN3990, WCD9340, or X12 modem; writing drivers from scratch takes decades, and wrapping Linux in a seL4 VM wastes scarce RAM.
- **Linux + Android-in-Container / Waydroid (Rejected as base):** Requires `binderfs` and burns **1.1–1.5 GB RAM at idle**, starving local AI models on 3.68 GB `MemTotal`.

### What Will NOT Work on Mainline `sargo`

1. **Pixel Camera Pipeline:** Proprietary CamX/CHI (`camera.sdm710.so`), HDR+, IMX363 dual-pixel PDAF tuning, and OIS will not work; mainline `camss` + `libcamera` yields basic vision/QR snapshot capture only.
2. **Titan M StrongBox & Active Edge (Elmyra):** Neither Titan M (`citadel`) nor the MAX11261 squeeze sensor has mainline drivers; secrets rely on software encryption without hardware attestation.
3. **Hexagon 685 AI Offload:** Qualcomm's `libcdsprpc`/SNPE/QNN targets Android Bionic and newer Hexagon HTP silicon, not mainline Linux on HVX-only Hexagon 685.
4. **VoLTE/IMS & eSIM:** Mainline `ModemManager` lacks Qualcomm IMS/VoLTE (breaking carrier voice on 3G-sunset networks) and reliable G020G eSIM provisioning; design around LTE data, SMS, and VoIP/SIP.

---

## (b) Boot Chain, A/B Partition Layout, and Recovery (`sargo`)

Shipped with Android 9 on **64 GB eMMC 5.1**, `sargo` uses **physical A/B partitions** (no dynamic `super` partition). Verified Boot is `ORANGE` (`flash.locked=0`).

### Boot Chain & Immutable Stock Partitions

1. **SoC PBL (Mask ROM)** and **`xbl_a/b`, `xbl_config_a/b`** (OEM-signed bootloader): **MUST REMAIN STOCK.**
2. **`tz_a/b`, `hyp_a/b`, `aop_a/b`, `devcfg_a/b`, `keymaster_a/b`, `cmnlib_a/b`, `qupfw_a/b`** (TrustZone, hypervisor, power firmware): **MUST REMAIN STOCK.**
3. **`abl_a/b`** (Qualcomm UEFI/LK Android Boot Loader providing `fastboot`, AVB 2.0 via `vbmeta_a/b`, and A/B slot switching): **MUST REMAIN STOCK.** No `lk2nd` is needed; `abl` boots standard `boot.img` headers directly.
4. **`modem_a/b`** (X12 baseband `g670-00145-220106-B-8048689` + DSP firmware): **MUST REMAIN STOCK**, mounted read-only for `remoteproc`/`rmtfs`.
5. **Calibration & Identity (`persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `misc`, `metadata`):** **NEVER TOUCH OR WIPE**—erasing them permanently destroys IMEI, modem EFS, Wi-Fi MACs, and sensor calibration.

### Dual-Slot Layout & Storage Discipline

During Phases 0–3, **Slot A (`_a`) stays untouched stock Android 12** for rescue while the Rust OS deploys strictly to **Slot B (`_b`)**:

- **`boot_b` (64 MB):** `bootimg` v1 with mainline 6.x `Image.gz`, appended `sdm670-google-sargo.dtb`, and static Rust `initramfs` (~10 MB).
- **`dtbo_b` (8 MB) & `vbmeta_b` (64 KB):** Stubbed/erased `dtbo_b` (stock Android DTBO hangs mainline boot); `vbmeta_b` verification/dm-verity disabled (`ORANGE` allows unsigned kernels).
- **`system_b` (~2.5–3.0 GB):** Immutable **EROFS/SquashFS** rootfs (~200–450 MB), enabling atomic A/B OS upgrades once both slots run Rust OS in Phase 4.
- **`vendor_b`:** Read-only firmware source (`a615_zap`, `adsp`, `cdsp`, `venus`, `ipa`, `modem`, `wcn3990`).
- **`userdata` (~50 GB):** Untouched during early Slot B testing; later **ext4 + fscrypt** or **LUKS2 (AES-XTS-256)** unlocked in `initramfs` for `/data/models`, `/data/vault`, and state. Because eMMC 5.1 has slow 4K writes and limited endurance, **never swap on eMMC** (`zram` only), mount `noatime,commit=30`, and buffer logs in RAM.

### Recovery & Hard-Brick Red Line

Iterate kernels via `fastboot boot` before flashing `boot_b`. Recover instantly via **Volume Down + Power** and `fastboot set_active a` (or Google's `sargo` factory image). Lacking external UART, enable **`pstore`/`ramoops`** and USB `configfs` gadget Ethernet (`ECM`/`RNDIS`) in `initramfs` for panic capture. **Hard-brick boundary:** Pixel 3a EDL (9008) requires an unreleased Google-signed firehose programmer; corrupting `xbl`, `abl`, or GPT tables permanently bricks the phone. Tooling must allowlist only `boot`, `dtbo`, `vbmeta`, `system`, and `userdata`.

---

## (c) Process, IPC, and Capability Model in Rust

Userspace applies a **microkernel-style capability discipline** over Linux 6.x: static Rust daemons (`aarch64-unknown-linux-musl` by default; `glibc` only for Mesa/Vulkan/libcamera/FFI workers), zero ambient root, and strict domain isolation.

### Supervisor & Service Graph

- **`initd` (PID 1, static musl, ~3 MB RSS):** Replaces `systemd`; mounts virtual filesystems, `cgroup2`, `zram`, and `pstore`, launches `rmtfs`, pre-opens hardware FDs/sockets, starts services in DAG order, monitors `pidfd` (`rustix`), and enforces backoff restarts.
- **Hardware Domains:** `hal-audiod` (exclusive ALSA/WCD9340 owner with unbypassable mic mute), `hal-netd` (`netlink`, `iwd`, `BlueZ`/HCI, `ModemManager`/`qrtr`—confining **`zbus`** D-Bus here), `hal-sensord` (IIO + `evdev`), `hal-powerd` (battery gauge overriding the bogus `charge_full_design=4073964` uAh sysfs reading against the real 3000 mAh pack, thermals, wakelocks, `mem` suspend), and `hal-camd` (ephemeral `libcamera`/V4L2 wrapper).
- **AI & UI Domains:** `vaultd` (encrypted secrets/memory via `rusqlite` + compact vector index), `ai-runtimed` (models, local inference, cloud clients), `agentd` (orchestrator holding **zero direct hardware/network FDs**), and `compositor` + `shell-ui`.

### Sandboxing, Capabilities & Typed IPC (Crates)

Each daemon runs under a unique UID/GID in private mount/PID/IPC namespaces (`rustix`), drops capabilities (`caps`) after FD handoff, locks paths via **Landlock LSM** (`landlock`), filters syscalls via **seccomp-bpf** (`seccompiler`), and obeys `cgroups v2` `memory.max` limits (`cgroups-rs`). Sensitive agent actions require short-lived capability tokens from a trusted policy broker or `SCM_RIGHTS` FD passing.

Control-plane RPC uses Unix **`SOCK_SEQPACKET`** sockets with single-threaded `tokio` runtimes and **`postcard` + `serde`** over versioned enums (`ipc-proto`). High-bandwidth 16 kHz PCM, camera DMA-BUFs, and token streams use zero-copy **`memfd_create`** ring buffers (`memmap2` + `bytemuck`/`rkyv`) signaled via `eventfd`.

---

## (d) AI Runtime Layer & 3.68 GB Memory Budget

### Silicon Bottlenecks & Accelerator Verdict

- **Memory Bandwidth (~10–12 GB/s usable):** Decode is strictly bandwidth-bound: **1.5B Q4_K_M** (~1.05 GB) peaks around **7–10 tok/s**, **3B Q4_K_M** (~1.95 GB) drops to **4–5 tok/s**, and **7B Q4** (~4.2 GB) **cannot fit in 3.68 GB RAM** (`mmap`-streaming off eMMC 5.1 at ~200 MB/s yields ~0.05 tok/s).
- **CPU (`llama.cpp`/`ggml` FFI, `ort`/XNNPACK):** Primary decode engine. Missing `asimddp` slows INT4/INT8 prefill (~15–30 tok/s on 1.5B), while `asimdhp` aids FP16; pin decode to 2x A75 + 2–4x A55 to limit bus contention and heat.
- **Adreno 615 (Mesa Turnip Vulkan via `ggml-vulkan`, NOT `wgpu`):** Useful selectively for **FP16 prefill** and small audio/vision encoders. Reject **`wgpu`** for LLM decode (lacks fused quantized subgroup kernels). Chunk Turnip dispatches (<8 ms) so compute never stalls 60 Hz OLED compositing.
- **Hexagon 685 DSP:** **Ruled out** for AI inference on mainline Linux (no HTP hardware, Android-only `libcdsprpc`, closed HVX toolchain); `adsp` serves solely via stock blobs for `q6dsp` audio routing.

### Memory Budget Within 3.68 GB (`3,768 MB` MemTotal)

| Subsystem | `memory.max` | Typical RSS | Notes |
|---|---|---|---|
| Kernel, DRM/MSM, CMA, `zram` | Kernel | 380 MB | 512 MB lz4 `zram` |
| `initd`, HALs, `hal-netd` | 180 MB | 120 MB | Static musl + `ModemManager`/`iwd` |
| `compositor` + `shell-ui` | 260 MB | 180 MB | 1080x2220 triple-buffered (~28 MB) + UI atlas |
| Audio (`hal-audiod`, VAD/KWS) | 80 MB | 50 MB | 16 kHz PCM rings + Silero VAD |
| `agentd`, `vaultd`, cloud client | 160 MB | 100 MB | SQLite + compact vector index |
| Page cache & headroom | — | 450 MB | Prevents eMMC thrashing and jank |
| **`ai-runtimed` Arena** | **2,200 MB** | **1,500–1,900 MB** | **Mutually exclusive model slots** |

### Model Manager, Routing & Always-On Audio Reality

`ai-runtimed` manages weights via `mmap` + `madvise` (`MADV_DONTNEED` on eviction) across two tiers: a **Resident Micro-Tier (~60 MB)** (Silero VAD ~2 MB, intent router ~35 MB, tiny embedder ~25 MB via `candle`/`ort`) and an **Active Turn Slot (≤1.6 GB)** (Moonshine-tiny or Whisper-tiny Q5 ~80–120 MB, Piper or quantized Kokoro-82M ~90–140 MB, plus one **1.5B Q4_K_M** LLM ~1.05 GB + ~180 MB 2K KV cache). A 3B Q4 model (~1.95 GB) runs offline only after evicting STT/TTS.

**Routing:** **Cloud-primary for reasoning, local-primary for reflex/privacy.** Local models handle VAD, device controls (timers, toggles, dialing), PII redaction, and offline Q&A. Cloud frontier models (streaming WebSocket/HTTP2 over LTE/Wi-Fi) handle complex reasoning, web synthesis, long context, and vision (uploading compressed JPEG crops instead of an unworkable local VLM), masked by immediate local acknowledgments.

**Always-On Audio Will NOT Work in Deep Sleep:** Without Qualcomm's Hexagon ADSP Sound Trigger, continuous 16 kHz PCM capture keeps the AP awake and draws **~150–300 mW** (~10–15% battery/hour on 3000 mAh). **Workaround:** Hardware-gated listening—**Power/Volume hold** (replacing broken Active Edge) or **BMI160 pickup/double-tap IRQ** wakes the AP in <200 ms into `hal-audiod` + Silero VAD; continuous hotword spotting runs **only while charging or screen-on**.

---

## (e) UI/UX Architecture & Legacy Android Apps

### AI-First Shell (5.6" 1080x2220 @ 60 Hz OLED, `r=38` Corners)

No icon grid, launcher, or desktop chrome. A true-black (`#000000`) OLED canvas saves battery across four surfaces:
1. **Ambient Home:** Live voice/text stream, pinned tasks (call, timer, ETA), `r=38`-safe status strip with hardware-truth mic/camera/route badges, and thumb-zone push-to-talk / text / camera-glance controls.
2. **Ephemeral Generative Cards:** Native Rust widgets built from typed tool schemas (call, calendar, map, media, settings) that dismiss on completion.
3. **Trusted Approval Overlay:** Rendered solely by privileged `compositor` (unspoofable by `agentd`/`shell-ui`), requiring tap or power-button confirmation before sensitive actions (SMS, calls, image uploads, vault reads).
4. **Utility & Web Escapes:** Minimal native Dialer, SMS, Camera Snapshot, and Settings views, plus an **on-demand sandboxed WPE WebKit** view for OAuth/banking/links—killed on close to reclaim ~250–400 MB.

### Compositor Choice & Legacy Android Apps

Build a Rust DRM/KMS Wayland compositor on **`smithay`** (`drm`, `gbm`, `input`, Mesa Freedreno GLES2/EGL to reduce Vulkan contention with `ai-runtimed`). `compositor` owns atomic modesetting, overlay planes, input routing, lockscreen, and Trusted Approval; `shell-ui` runs as an unprivileged Wayland client (`smithay-client-toolkit` + **`slint`** or **`iced`**) so UI panics never crash display output or bypass consent. Phosh and Plasma Mobile are rejected for >300 MB C/GTK/Qt bloat and app-grid assumptions.

**Legacy Android apps will NOT run as a first-class runtime.** Waydroid consumes **1.1–1.5 GB RAM** at idle (colliding fatally with `ai-runtimed`) and **fails Play Integrity / SafetyNet** due to the `ORANGE` unlocked bootloader and inaccessible Titan M—breaking banking, RCS, and DRM apps anyway. Fallback: cold-boot stock Android 12 on Slot A, or offer a mutually exclusive Compatibility Mode that stops `ai-runtimed` before starting Waydroid (accepting broken Play Integrity).

---

## (f) Phased Roadmap & Top 5 Technical Risks

### Phased Roadmap (Validated on Physical `sargo`)

- **Phase 0 — Safety Net & Mainline Bring-Up (Weeks 1–3):** Back up `persist`/`modemst1`/`modemst2`/`fsg`; keep Slot A stock Android 12. Boot `linux-qcom-sdm670` (6.x) + static Rust `initramfs` via `fastboot boot`, then flash `boot_b`, stub `dtbo_b`, and disabled `vbmeta_b`. *Validation:* USB-C gadget SSH, 8 CPUs, 3.68 GB RAM, `pstore` logs, OLED DRM pattern, Synaptics touch, WCN3990 Wi-Fi, and Android 12 rollback via `fastboot set_active a`.
- **Phase 1 — Supervisor, IPC & HALs (Weeks 4–8):** Flash EROFS/SquashFS rootfs to `system_b`; launch `initd`, `hal-*`, and `vaultd` with Landlock, seccomp, `cgroups v2`, and `SOCK_SEQPACKET`/`postcard` IPC. *Validation:* Boot <10 s; 16 kHz record/playback (speaker + 3.5 mm); LTE data + SMS; screen-off `mem` suspend <30 mW; killing `hal-audiod` respawns in <500 ms without dropping Wi-Fi.
- **Phase 2 — AI Runtime Bench (Weeks 9–12):** Deploy `ai-runtimed` under a 2.2 GB cgroup cap with CPU NEON + Turnip Vulkan, Silero VAD, local STT/TTS, 1.5B Q4 LLM, and cloud router. *Validation:* Prefill/decode tok/s (CPU vs. Turnip) and 5-min throttling; voice-to-first-audio latency (<1.5 s cloud, <3.0 s local); exceeding 2.2 GB OOM-kills only `ai-runtimed`.
- **Phase 3 — `smithay` Compositor & AI Shell (Weeks 13–18):** Launch `compositor`, `shell-ui`, Trusted Approval overlay, hardware-button push-to-talk, and generative cards. *Validation:* 60 Hz OLED pacing (`r=38` margins); power-button wake + mic capture <300 ms; rogue `agentd` blocked from sending SMS without physical confirmation.
- **Phase 4 — Encryption, Atomic A/B OTA & Hardening (Weeks 19–24):** Deploy Rust OS to both slots with automatic boot-failure rollback, LUKS2/fscrypt `userdata`, on-demand WPE WebKit, and power/eMMC tuning. *Validation:* 24 h standby + 30 voice turns on 3000 mAh; broken OTA kernel triggers automatic rollback; abrupt power loss leaves `userdata` intact.

### Top 5 Technical Risks

1. **Standby Drain & No DSP Wake:** Mainline SDM670 suspend regressions (`WCN3990`, X12 modem, `q6dsp`) plus missing Hexagon Sound Trigger can cut battery life under 8 hours. *Mitigation:* Hardware-gated listening only, strict wakelock auditing in `hal-powerd`, power profiling from Phase 1.
2. **3.68 GB RAM Cliff, `!asimddp` Latency & GPU Contention:** Zero slack across STT/LLM/TTS/compositor/WebKit; unchunked Turnip compute drops 60 Hz frames and throttles the passive plastic chassis. *Mitigation:* Hard `cgroups v2` caps, mutually exclusive model slots, 2K context cap, cloud-primary routing.
3. **Telephony (VoLTE/IMS), Camera & Titan M Gaps:** Missing carrier VoLTE on 3G-sunset networks, lost CamX/CHI HDR+/OIS quality, and no StrongBox hardware keystore limit daily-driver use. *Mitigation:* LTE data + VoIP/SIP voice, utilitarian vision-input camera, strong LUKS2/fscrypt passphrases.
4. **Permanent Brick or eMMC Wear:** Corrupting `xbl`/`abl`/`tz` or wiping `modemst1/2` permanently bricks `sargo` (no public EDL firehose); heavy AI DB writes wear 2019 eMMC 5.1 flash. *Mitigation:* Partition allowlists in tooling, Slot A rescue, `zram`-only swap, RAM-buffered logs.
5. **Mainline Kernel / Blob Drift:** Upstream `sdm670` trees regress across kernel bumps and desync from stock Android 12 `vendor` blobs, compounding custom Rust compositor/HAL maintenance. *Mitigation:* Pin LTS `sdm670` kernels + immutable `vendor` snapshots; minimize UI/HAL surface area.
