# Pixel 3a (sargo / SDM670) — Custom Rust OS Feasibility Report

Date: 2026-12-13. Based on `device-profile.md` plus web research.

Evidence labels used below:

- **[S]** sourced from a page I read or a search result (URL cited).
- **[K]** my background knowledge, not re-verified in this session.
- **[E]** my estimate; measure before relying on it.

One gap up front: the postmarketOS wiki pages for sargo and SDM670 sit behind bot protection and could not be read, so the pmOS per-feature matrix is not in this report. Mainline status was instead read directly from the kernel devicetree and the `sdm670-mainline` fork's release notes.

## Bottom line

1. **A from-scratch Rust kernel on this phone is not realistic.** No Rust OS has drivers for any of the Qualcomm hardware here, and the modem, Wi-Fi, GPU, camera and DSP all depend on Linux-specific driver stacks and firmware protocols. "Rust OS" has to mean a Rust userspace on a Linux kernel.
2. **There are two workable kernels, and they are mutually exclusive.** A near-mainline 6.x kernel gives an open stack with gaps; the vendor 4.9 kernel plus an Android container (Halium) gives every feature working but pins you to Android 9 blobs.
3. **Hexagon/QNN acceleration for LLMs is not available on this chip.** Plan on CPU inference: about 1B-class models interactively, 3B barely, everything else in the cloud.
4. **You cannot replace the boot chain or Titan M firmware.** You can enrol your own verified-boot key and relock.

## 1. Mainline Linux status

### What is actually in Linus's tree

Read from `sdm670-google-sargo.dts`, `sdm670-google-common.dtsi` and `sdm670.dtsi` on `master` [S]:

| Subsystem | Upstream DT | Notes |
|---|---|---|
| Display | Yes | `qcom,sdm670-mdss` / DPU / DSI0, panel `samsung,s6e3fa7-ams559nk06` |
| GPU | Yes | `qcom,adreno-615.0`, needs `qcom/sdm670/sargo/a615_zap.mbn` (signed blob) |
| Touch | Yes | `syna,rmi4-i2c` |
| eMMC | Yes | `qcom,sdm670-sdhci`, HS400, CQE |
| USB | Partial | USB 2.0 peripheral only; the file says "Only peripheral works for now". No Type-C/PD node |
| Camera | Partial | `qcom,sdm670-camss`, CCI, front `sony,imx355`. Rear IMX363 not upstream |
| Charger | Partial | `pm660_charger` enabled; no fuel gauge node |
| cpufreq | Yes | `qcom,sdm670-cpufreq-hw` |
| Modem, IPA, Wi-Fi, Bluetooth | **No** | Only reserved-memory regions exist |
| ADSP / CDSP / FastRPC | **No** | Same |
| Audio | **No** | No sound card node |
| Sensors, haptics, venus, thermal zones, fingerprint | **No** | |
| NFC | Declared | `nxp,pn557`, but its I2C parent is disabled |

So a stock mainline kernel boots to a GPU-accelerated screen with touch and storage, and nothing else a phone needs.

### What the `sdm670-mainline` fork adds

The fork (maintained by Richard Acayan) tracks stable kernels; the tag I read was `sdm670-v6.16.3` (August 2025) [S]. It carries about 120 patches on top of mainline, 92 of them in a group named `sdm670-downstream`. Those cover modem, ADSP, CDSP, IPA, Wi-Fi, Bluetooth, NFC, venus, thermal, the sound card, rear IMX363, haptics (drv2624) and the PM660 fuel gauge. Call audio (`q6voice`) comes from the msm8916 fork.

The maintainer's own summary of that release: "Bluetooth, call audio, display, USB, I2C, eMMC, modem, haptics, NFC, sensors, touchscreen, and thermals should work and be slightly broken like before."

Specific points against your list:

- **CAMSS:** SDM670 support is upstream (commit `c52643b24152`; described as SDM845's CAMSS with 3 CSIPHYs instead of 4). The release that first shipped it was not confirmed; the search suggested the 6.15 cycle.
- **Audio:** the fork's sound card uses internal MI2S with a **CS35L36** speaker amp and **RT5514** mic DSP. The patch list does not mention WCD934x, although the Android HAL reports WCD9340. Check which codec paths the fork actually drives before assuming a WCD934x ASoC route.
- **Sensors:** not IIO drivers on I2C. They sit behind the ADSP's Sensor Core, reached via QMI/FastRPC using `hexagonrpcd` (open source, GPL-3) and `libssc`, exposed through `iio-sensor-proxy`. The pmOS device package notes sensors "depend on ADSP firmware and the sensors registry served over FastRPC", and stops the daemon before suspend because of a FastRPC resume bug.
- **Storage:** the profile says eMMC and the upstream DT agrees; UFS is irrelevant to this device.
- **Wi-Fi/BT/modem:** the drivers (ath10k-snoc, hci_qca, remoteproc, QRTR, IPA) are mainline; only the sargo DT wiring is out of tree. All need the proprietary firmware copied from the stock vendor/modem partitions [K].

### What the distributions achieved

| Distro | Kernel | State |
|---|---|---|
| **postmarketOS** | sdm670-mainline | Community tier; images in edge and stable v25.12. Feature table not retrieved |
| **Mobian** | sdm670-mainline | "Officially supported". Cameras "at least basically" supported from 6.12. VoLTE confirmed on one Japanese carrier. GPS works after `qmicli` commands on every boot. Suspend is "known to be broken in several aspects"; calls "not 100% reliable" |
| **Ubuntu Touch** | Vendor 4.9.124, Halium 9 | Everything in the matrix works (calls, SMS, data, camera photo and video, fingerprint, NFC, hardware video, Waydroid) except VoLTE. Requires downgrading to Android 9 (PQ3B.190801.002) first |
| **Droidian** | Vendor, Halium 9 | Supported; camera inconsistent, no FDE, short battery life, fingerprint broken |
| **Sailfish OS** | — | No port found |

The trade is clear: the mainline route has broken suspend (which means poor standby battery) and rough camera and call reliability; the Halium route is feature-complete but frozen on a 4.9 kernel and Android 9 vendor blobs with no security updates.

## 2. The vendor-blob path

**You cannot run Qualcomm's vendor HALs on a mainline kernel.** They are built against bionic and talk to downstream-only kernel interfaces: KGSL for the GPU, the downstream camera request manager for CamX, the downstream `adsprpc` driver, ION, and downstream audio. Mainline exposes different interfaces (DRM/msm, V4L2 CAMSS, upstream `fastrpc`, dma-buf, ALSA/q6) [K]. So the choice of kernel decides the choice of userspace stack.

**On the vendor kernel, the established pattern is an Android container.** Halium runs a minimal Android userspace in LXC beside the host and exposes the HALs; `libhybris` lets glibc programs load bionic libraries [S]. Camera goes through `droidmedia`, telephony through `rild`/ofono. This is what Ubuntu Touch ships on sargo. A Rust userspace could sit on top of this in place of Lomiri, talking to the HALs over binder (the `binder` Rust crate from AOSP, or hybris).

Component by component:

| Component | Mainline kernel | Vendor kernel + container |
|---|---|---|
| Modem firmware | Works: load `mba`/`modem` blobs via remoteproc; QRTR, `rmtfs`, `pd-mapper`, `tqftpserv`, ModemManager [K] | Works via `rild` |
| `adsprpcd` / `cdsprpcd` | Not needed; `hexagonrpcd` replaces them | Run unmodified in container |
| CamX (`camera.sdm710.so`) | **Impossible.** You get raw Bayer from CAMSS and libcamera's software ISP; no Qualcomm tuning, HDR+, or reliable PDAF/OIS control | Works |
| QNN / SNPE | See section 4 | Possible in container, same chip limits |
| Adreno GPU | Mesa freedreno + Turnip (open) | Proprietary GLES/Vulkan/OpenCL via hybris |

There is no hybrid where mainline gets CamX or the proprietary OpenCL driver. That matters for section 4.

## 3. Rust OS landscape: reuse versus build

### Kernels — none are usable on this device

| Project | Reality for sargo |
|---|---|
| **Redox** | Microkernel, own driver model. AArch64 gained initial multi-core support in 2026 and is still working toward real hardware beyond VMs [S]. No Qualcomm drivers |
| **Asterinas** | Linux-ABI kernel. AArch64 arrived in 0.19 (October 2026) as "minimal but usable", Tier 2; the project's 2026 priority is x86-64 VMs [S] |
| **Theseus** | Research OS, x86_64 with ARM in progress [S] |
| **Hubris** (Oxide), **Tock** | Microcontroller kernels (Cortex-M class); wrong category entirely [S][K] |
| **Rust-for-Linux** | The "experiment" was formally concluded for Linux 7.0 [S]. This is the realistic way to write kernel code in Rust: new drivers inside Linux |

Writing a Rust kernel would mean reimplementing DPU/DSI, the Adreno driver, QRTR/GLINK/SMD, remoteproc with Qualcomm's authenticated firmware loading, ath10k, IPA, CAMSS and the PMIC stack, with no vendor documentation. That is many engineer-years, and the result would still be loading the same closed firmware. Do not do this.

### Userspace — this is where Rust pays off

Recommended stack, all existing crates:

- **Compositor:** **Smithay**. Write a small single-purpose phone shell on it rather than adapting `cosmic-comp`, which is a desktop compositor. Keep Wayland so existing apps run.
- **UI toolkit:** **Slint** for the shell and system apps (it has a direct KMS/linuxkms backend and a low memory footprint [K]; check its licence terms for your distribution model). **egui** is fine for developer tools; it redraws continuously by default and has weak text input and accessibility for a consumer UI. **LVGL** is C aimed at microcontrollers; no reason to pick it over Slint here.
- **Async and IPC:** **tokio**; **zbus** for D-Bus, because ModemManager, NetworkManager, BlueZ, UPower and iio-sensor-proxy all speak D-Bus and you want to reuse them, not rewrite them. Use **Cap'n Proto** only for your own service-to-service RPC if you want capability-style interfaces; **FlatBuffers** is a serialisation format without RPC semantics, so it adds little. Picking one of the two is enough.
- **Build:** start from postmarketOS (Alpine) or Mobian packaging and replace the UI layer. That gets you kernel, firmware packaging and update tooling for free.

### Rust on Android (the third option)

AOSP has first-class Rust support in its build system, Rust AIDL/binder bindings, and system components written in Rust; by 2025 Google reported new Rust code slightly exceeding new C++ in the platform [S]. Building a custom AOSP/LineageOS-based system with your own Rust services and a Rust launcher keeps every vendor HAL working natively. It is the least glamorous route and the only one where camera quality, GPU OpenCL and telephony all stay at stock level. LineageOS still lists sargo [S].

## 4. AI inference

### GPU (Adreno 615)

- **llama.cpp OpenCL backend:** not supported here. Upstream docs list Adreno 750/810/830/840 and X-series, and state: "A6x GPUs in phones are likely not supported due to the outdated driver and compiler" [S]. It also needs the proprietary OpenCL driver, so it is unavailable on mainline regardless.
- **MLC LLM:** targets OpenCL on Adreno; Qualcomm describes it as working where OpenCL 3.0 is supported [S]. The profile reports OpenCL 2.0. Treat as unsupported until proven.
- **Vulkan (llama.cpp Vulkan, wgpu):** on mainline, Turnip provides Vulkan for a6xx [K], so these will run. Expect no speed-up over CPU: the GPU shares the same LPDDR4X memory bus and the 615 is a low-end part [E]. No benchmark for this GPU class was found.
- **ONNX Runtime:** its accelerated path on Qualcomm is the QNN execution provider, which leads to the next point. Otherwise it is CPU (XNNPACK).

### DSP (Hexagon 685)

- The QNN **HTP** backend targets newer tensor-processor hardware. SDM670 has no HTP.
- QNN's legacy **DSP** backend exists, but Google's LiteRT documentation states the QNN delegate supports only the V66 DSP generation [S]. Hexagon 685 is, to my knowledge, V65 [K], which would exclude it. Verify against the SDK's supported-SoC list.
- What this DSP does support is the older `hexagon_nn` interface (the sdm670-mainline notes mention it on the CDSP [S]) and old SNPE releases: 8-bit quantised CNNs only. Useful for wake-word, small vision and audio models. **Not usable for transformer LLMs.**
- **Licensing:** the SDK is a proprietary download with its own licence file; I could not retrieve the redistribution terms [S]. DSP-side libraries must load into the unsigned protection domain unless Qualcomm or the OEM signs them [S]. Assume you cannot ship QNN libraries in an open OS image without a Qualcomm agreement.

### CPU — the real answer

No benchmark for SDM670 or its siblings was found. Nearest data points: a guide claiming 3–6 tok/s for 1B–3B models on a 2021 6 GB phone, and an unverified ~10 tok/s for a 3B Q4_K_M on a Snapdragon 865 [S]. SDM670 has two A75 cores at 2.0 GHz and six A55s, well below either.

My estimates for llama.cpp, Q4, running on the two big cores (or 2+2) [E]:

| Model | RAM | Generation | Verdict |
|---|---|---|---|
| ~0.5B (Qwen 0.5B class) | ~0.5 GB | 15–25 tok/s | Comfortable |
| ~1B (Gemma 1B, Llama 3.2 1B) | ~0.8–1.0 GB | 6–12 tok/s | Usable; the sweet spot |
| ~1.5B | ~1.2 GB | 4–8 tok/s | Usable for short replies |
| ~3B (Llama 3.2 3B) | ~2.0–2.3 GB | 1.5–3 tok/s | Technically fits; poor |

Constraints that bite harder than tok/s:

- **Memory:** 3.68 GB total. A 3B model fits only if the whole OS stays under about 1 GB, and it will evict everything else.
- **Prompt processing** is slow: a 1,000-token context can take tens of seconds to over a minute [E]. Keep prompts short and cache the KV state.
- **Thermals:** sustained load on a passively cooled 10 nm chip will throttle within minutes [E].

The phone is connected over adb, so replace these estimates with facts: build `llama-bench` with the NDK and run it under stock Android. It is a 20-minute job and should happen before any design decision.

**Offload to cloud:** anything above 3B, long-context work (RAG, document summarisation), vision-language models, image generation, and high-quality speech recognition or synthesis in real time. **Keep on device:** intent routing, wake word (DSP or CPU), small-model ASR such as Whisper tiny/base, short replies, classification, embeddings.

## 5. Boot security, A/B and Titan M

- **Unlocked state (now):** the bootloader boots any correctly formatted Android boot image without checking signatures (ORANGE). This is how pmOS and Mobian install: `fastboot flash boot`, flash `userdata`, `fastboot erase dtbo` [S]. No signing is needed for development.
- **Your own keys:** Pixels support a user-settable root of trust. Generate a key, sign `vbmeta` with `avbtool`, then `fastboot flash avb_custom_key pkmd.bin` and `fastboot flashing lock`. The device boots in YELLOW with a custom-OS warning [S]. This was the practice for self-signed builds on the 3a generation [S]. Every lock or unlock transition wipes userdata [S].
- **What that covers for a non-Android OS:** the bootloader verifies only the partitions described in `vbmeta` (kernel, initramfs, DTB/DTBO). Verifying your root filesystem is your job: put a dm-verity root hash in the signed kernel command line or initramfs [K]. A wrong `vbmeta` on a locked device will not boot, so test the whole chain before locking.
- **What you cannot change:** the Qualcomm boot chain (PBL, XBL, ABL, TrustZone, hypervisor) is signed with keys fused into the SoC [K]. Titan M firmware is verified against a key built into the chip's silicon, and Google holds the signing keys [S]. No custom bootloader, no custom TrustZone apps, no custom Titan firmware. The kernel also starts at EL1 under Qualcomm's hypervisor, so KVM is unavailable [K].
- **Titan M services:** it stores the AVB lock state and rollback counters and implements Weaver (rate-limited secret storage) and StrongBox [S]. On a non-Android OS nothing talks to it unless you port the host side; AOSP's `nos` host code is open [K]. Without that, disk encryption is plain LUKS with a passphrase and no hardware-enforced attempt limiting.
- **A/B slots:** the bootloader tracks per-slot retry counters and falls back if the OS never marks the boot successful [K]. Your OS needs an equivalent of Android's `boot_control` step, or you must manage slots manually. Mobian's tested image was flashed to slot B [S]. A/B is worth keeping: it gives you atomic updates with rollback for free.
- **Carrier variants:** the Verizon model cannot be unlocked at all [S]. This unit is already unlocked, so it is unaffected.

## Recommended path

1. Run `llama-bench` on stock Android now to settle the model-size question.
2. Boot Mobian or postmarketOS from slot B to see the mainline gaps first-hand (suspend, camera, call audio).
3. Decide on kernel by one question: do you need stock-quality camera and reliable telephony? If yes, AOSP-based with Rust services, or Halium. If no, sdm670-mainline with a Rust/Smithay/Slint userspace.
4. Write Rust where it is cheap and valuable: shell, compositor, system services, the AI runtime wrapper. Reuse ModemManager, BlueZ, PipeWire, libcamera and Mesa.

## Sources

- Mainline DT: https://raw.githubusercontent.com/torvalds/linux/master/arch/arm64/boot/dts/qcom/sdm670-google-sargo.dts , https://raw.githubusercontent.com/torvalds/linux/master/arch/arm64/boot/dts/qcom/sdm670-google-common.dtsi , https://raw.githubusercontent.com/torvalds/linux/master/arch/arm64/boot/dts/qcom/sdm670.dtsi
- sdm670-mainline fork: https://gitlab.com/sdm670-mainline/linux/-/tags/sdm670-v6.16.3 , https://gitlab.com/sdm670-mainline/linux/-/tags/sdm670-v6.14.5
- CAMSS SDM670 commit: https://tangled.org/tjh.dev/kernel/commit/c52643b241525c0f4bf8902eeaba0d74bc5af278
- postmarketOS (not readable, listed for follow-up): https://wiki.postmarketos.org/wiki/Google_Pixel_3a_(google-sargo) , https://pkgs.postmarketos.org/package/main/postmarketos/aarch64/device-google-sargo
- pmOS sensors / hexagonrpcd: https://gitlab.com/postmarketOS/pmaports/-/merge_requests/4050 , https://pkgs.alpinelinux.org/package/v3.24/community/x86_64/hexagonrpcd
- Mobian: https://wiki.debian.org/InstallingDebianOn/Google/Pixel3a
- Ubuntu Touch: https://devices.ubuntu-touch.io/device/sargo/
- Droidian: https://github.com/droidian-images/droidian/releases , https://github.com/junocomp/linux-pixel-3a
- Halium / libhybris: https://docs.halium.org/en/latest/Distribution.html , https://github.com/libhybris/libhybris
- LineageOS sargo: https://wiki.lineageos.org/devices/sargo
- Asterinas: https://phoronix.com/news/Asterinas-0.19-Released , https://lwn.net/Articles/1100055/
- Redox: https://phoronix.com/news/Redox-OS-August-2026 , https://phoronix.com/news/redox-os-april-2026
- Rust OS comparison (Tock, Theseus, Hubris): https://github.com/flosse/rust-os-comparison
- Rust-for-Linux: https://phoronix.com/news/linux-7.0-rust , https://lwn.net/Articles/1050308/
- Rust in Android: https://blog.google/security/rust-in-android-move-fast-fix-things/ , https://source.android.com/docs/setup/build/rust/building-rust-modules/overview
- llama.cpp OpenCL: https://raw.githubusercontent.com/ggml-org/llama.cpp/HEAD/docs/backend/OPENCL.md , https://www.qualcomm.com/developer/blog/2024/11/introducing-new-opn-cl-gpu-backend-llama-cpp-for-qualcomm-adreno-gpu
- MLC / Adreno: https://www.qualcomm.com/developer/blog/2025/02/harnessing-qualcomm-adreno-gpu-generative-ai-open-source-approach
- QNN: https://www.qualcomm.com/developer/software/qualcomm-ai-engine-direct-sdk , https://developers.google.com/edge/litert/next/qualcomm , https://docs.qualcomm.com/bundle/publicresource/80-63442-10/topics/htp_lib_loading.md
- Phone LLM data points: https://insiderllm.com/guides/run-llms-old-phones-mobile-inference/ , https://github.com/uno-km/termux-llamacpp
- Verified boot: https://source.android.com/docs/security/features/verifiedboot/device-state , https://blog.hansenpartnership.com/tag/avb
- Titan M: https://android-developers.googleblog.com/2018/10/building-titan-better-security-through.html
