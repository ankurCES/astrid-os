# Phase 2 — AI runtime (incremental, 2026-12-19)

## Increment 1: Rust ai-runtimed MVP live on slot B
- Workspace `vela-rs/` (std-only, no crates). Cross-compiled static musl:
  target `aarch64-unknown-linux-musl`, linker = toolchain `rust-lld` (Apple clang & `zig cc`
  both fail: clang lacks the flags, zig duplicates crt1). Binary 367 KB.
- Installed `/usr/bin/ai-runtimed` in rootfs; started by rootfs init in a restart loop;
  Unix socket `/run/ai-runtimed.sock`; log `/run/ai-runtimed.log`.
- Commands verified on device:
  - `ai-runtimed ping` → `{"ok":true,"service":"ai-runtimed","tiers":["T0","T1","T2","T3"]}`
  - `ai-runtimed status` → ok, connections, cloud:unconfigured (note: `uptime` field is
    actually epoch seconds — cosmetic bug to fix).
  - `ai-runtimed ask …` routing: timer → T0 system.timer/local; "turn on wifi" → T0
    connectivity; "explain why the sky is blue" → T3 cloud.reasoning; "read my bank
    password" → T3 privacy=sensitive.
- `/etc/vela/models.conf` manifest with tier budgets from G1 measurements.

## Next Phase 2 steps
- T2 executor: static aarch64-musl `llama.cpp` + qwen2.5 0.5B/1.5B gguf in `/models`;
  spawn from ai-runtimed with cgroup2 `memory.max` (mount cgroup2, slice).
- T1: whisper/piper (or moonshine/kokoro) static builds; audio plumbing via arecord.
- T3: cloud HTTP streaming client (needs TLS: tiny-http+rustls or static curl).
- agentd + approval flow, hardware-gated wake.

## Increment 2: T2 local LLM executor live (2026-12-19)
- `llama-mini`: static aarch64-musl llama.cpp runner (5 MB stripped) built with zig cc against a
  clean BUILD_SHARED_LIBS=OFF build; linked directly from the 75 cmake object files because
  the static archives come out empty (96-byte .a). Uses current API:
  `llama_batch_ext_*`, `llama_process(LLAMA_PROCESS_TYPE_DECODE)`, `llama_sampler_sample`,
  chat template via `llama_chat_apply_template`.
- Model `qwen2.5-0.5b-instruct-q4_k_m.gguf` (469 MB) at `/models/`.
- `ai-runtimed`: `ask|` with route tier T2 spawns llama-mini (8 threads, ctx 1024, ≤80 tok)
  and returns its reply; T0/T3 executors still stubs.
- cgroup2 mounted in rootfs init; `/sys/fs/cgroup/ai/memory.max` = 2.3 GB; daemon started
  inside that cgroup (verified memory.max=2299998208).
- Rootfs squashfs now 512 MB (model inside); flashed to `system_b` in 16.5 s.
- Live test on phone: `ai-runtimed ask 'what is 2+2? answer in one short sentence'` →
  `{"intent":"short_answer","tier":"T2","reply":"2+2 equals 4.","executor":"T2:qwen2.5-0.5b-q4"}`
  wall time 29.35 s (process spawn + model load + prefill + decode). To optimise later:
  keep model resident in a server process instead of spawning per turn.

## Increment 3: resident T2 server live (2026-12-19)
- `llama-served` (5 MB static musl): loads the 0.5B model once; serves `ASK\t<n>\t<prompt>`
  lines on stdin/stdout, fresh llama context per request (free KV reset), replies
  `OK\t<n_tokens>\t<text>`.
- `ai-runtimed`: persistent child (lazy spawn, mutex-serialised, auto-restart on death);
  `status` reports `t2_resident:true`.
- Measured on phone: cold ask (spawn + model load + reply) 28.1 s; **warm ask 0.64 s**
  ("who wrote hamlet?" → "William Shakespeare"). ~44× faster than per-turn spawn.
- Router bug found and fixed in source (unrebuilt on device until next flash): "what is
  7 times 8" matched `time` inside `times` → status_query; status rule now requires
  "what time"/"time is it"/"the time". Rebuilt rootfs.sqsh (514 MB) includes the fix.

## Increment 4: T3 cloud executor + clock fix (2026-12-19)
- Router `times` bug fixed and verified on phone ("what is 7 times 8" → T2 short_answer).
- T3 executor added (OpenAI-compatible `/chat/completions` via busybox wget --post-file,
  Bearer auth, reads `/etc/vela/cloud.conf`); verified error path:
  "cloud not configured (/etc/vela/cloud.conf)".
- HTTPS failed cert verification → two causes: missing CA bundle (added
  /etc/ssl/certs/ca-certificates.crt from Alpine ca-certificates-bundle) and **system clock
  was 1972** (RTC not set). `busybox ntpd -q` sets time from network (+1729703220 s →
  2026-12-19) and HTTPS works (example.com fetched OK). Added `ntpd -q -p 162.159.200.123`
  after DHCP in rootfs init (rebuilt rootfs.sqsh; pending flash). Live cloud test needs the
  user's endpoint/model/key in cloud.conf.

## Increment 5: live T3 cloud brain (2026-12-20)
- User supplied MiniMax key/URL in `.envllm` (`https://api.minimax.io/anthropic/v1`).
  Endpoint is Anthropic-compatible; model names probed (`/models`): `MiniMax-M4`,
  **`MiniMax-M3.1-Flash`** (chosen, fast), `MiniMax-M3`, `M2.7`, `M2.5`, `DeepSeek-Flash`.
- `ai-runtimed` T3 = Anthropic Messages API via busybox wget (`x-api-key`,
  `anthropic-version: 2023-06-01`, `--post-file /run/cloud_req.json`), parses
  `content[].text`. Config in `/etc/vela/cloud.conf` (0600, embedded in rootfs.sqsh).
- NTP clock fix flashed: boot sets time to 2026-12-20 from network; HTTPS verify OK.
- Live on phone: `ai-runtimed ask 'explain why the sky is blue in one sentence'` →
  T3 cloud.reasoning, real answer from MiniMax-M3.1-Flash, **1.41 s** wall.
- Hybrid brain now live on device: T0 router; T2 local resident (warm 0.64 s); T3 cloud 1.4 s.
- Security notes: API key is inside the squashfs image (needs move to encrypted vault/rootfs
  secret later); `privacy:sensitive` routes to cloud with data_class text (should require
  approval overlay before sending).

## Increment 6: T1 voice pipeline live on device (2026-12-20/21)
- Vault-backed cloud config works on device (`/etc/vela/` = models.conf + vault.bin,
  serial-bound SHA-256+ChaCha20); T3 answer via MiniMax 1.78 s.
- Whisper STT: `whisper-mini` (2 MB static musl, tiny.en q5_1 31 MB in /models).
- TTS: MiniMax `/v1/t2a_v2` (`speech-02-hd`, 16 kHz WAV) via `tts|` on ai-runtimed →
  `aplay -D hw:1,1` (MultiMedia2 → SEC_TDM → CS35L36 amps).
- Audio in squashfs/rootfs boots needed kernel + init fixes:
  1. `msm8916-wcd-digital-codec` mclk enable races ADSP boot (-110/-22) → kernel patch
     always returns `-EPROBE_DEFER`; retries until AFE answers.
  2. `qcom_q6v5_pas.no_auto_boot=1` cmdline; rootfs init starts ADSP (then CDSP) itself
     after tqftpserv/hexagonrpcd are up, modem in background.
  3. q6routing routes are exclusive per front-end: capture = `MultiMedia1 → PRIMARY_TDM_TX_0`
     (rt5514 mic array), playback/TTS = `MultiMedia2 → SEC_TDM_RX_0` (CS35L36), avoid
     touching INT3 route.
- First full voice turn on device: `vela-voice turn 25` → ok:true, stt 5.52 s (tiny.en),
  ask 29.47 s (T2 cold spawn), reply from qwen2.5-0.5b, TTS 257,514-byte WAV played.
  Transcript came out `[BLANK_AUDIO]` because energy VAD trimmed to 0.31 s (threshold too
  high vs clipped speech) — fixed VAD (fixed thr 500, pad 25/30 frames, min 1.5 s);
  rebuilt vela-voice + rootfs.sqsh (pending flash).
- TODO T1: verify transcript+spoken reply; hardware push-to-talk key daemon; T2 cold-start
  latency on voice path (spawn resident at boot instead of first ask).

## T1 voice — full turn verified on device (2026-12-21)
- Pre-warmed T2 resident server (`ai-runtimed ask hello` at boot — to be moved into init).
- Live turn on phone (`vela-voice turn 25`, user spoke "Explain gravity to me in a simple way."):
  - transcript: **"Explain gravity to me in a simple way."** (Whisper tiny.en q5_1, 4 threads)
  - stt_s 6.64 | ask_s 7.63 | answer_tier **T3:cloud** (MiniMax-M3.1-Flash via vault creds)
  - TTS 1,252,816-byte WAV generated and **played aloud on the speaker** (user heard it)
  - `ok:true`, utt.wav 10.6 s of speech correctly VAD-trimmed.
- Voice pipeline summary: rt5514 mic array (MultiMedia1 ← PRIMARY_TDM_TX_0) → energy VAD →
  resample 16 kHz → whisper-mini → ai-runtimed router → T2 resident qwen2.5-0.5b or T3
  cloud MiniMax → MiniMax speech-02-hd TTS → aplay hw:1,1 (MultiMedia2 → SEC_TDM →
  CS35L36 amps).
- Known follow-ups: T2 prewarm at boot (edit init), push-to-talk hardware key daemon
  (volume/power evdev), STT latency tuning (threads/quant), long cloud replies can be
  trimmed at sentence boundary before TTS, vault key currently device-serial-bound
  obfuscation (real LUKS/Titan-backed vault in Phase 4).

## T1 polish verified (2026-12-21)
- T2 pre-warmed at boot (rootfs init `ai-runtimed ask hello` after 2 s) — status shows
  t2_resident:true with no user ask.
- Faster STT: 8 threads + no_timestamps/suppress_blank/n_max_text_ctx=64 → short utterance
  STT **1.89 s** (was 6.64 s).
- Long replies trimmed (markdown stripped, whole sentences ≤260 chars) before TTS.
- vela-ptt Volume-Up push-to-talk daemon live; taps logged; Phase 3 shell MVP live
  (see PHASE3-shell.md).
