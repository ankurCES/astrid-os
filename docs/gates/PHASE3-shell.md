# Phase 3 — AI shell + approval overlay (MVP on device, 2026-12-21)

## What is live on slot B
- **vela-shell** (`vela-rs/vela-shell`, ~400 KB static musl): text-mode AI shell drawn on the
  console framebuffer (`/dev/tty0` fbcon, ANSI colour/clear): cyan VELA header, wifi/uptime/
  mem line, colour-coded conversation from `/run/vela-convo.log`, footer "Tap bottom-right to
  talk", and a full-screen yellow **APPROVAL REQUIRED — send to cloud?** overlay
  (tap LEFT = approve, RIGHT = deny). Touch via evdev Synaptics (`BTN_TOUCH`, ABS_X/Y).
  Redraw loop every 600 ms; forces `fb0/blank=0` + fbcon bind each loop (DRM fbdev starts
  blanked and init's early unblank ran before fb0 existed → moved to delayed init task too).
- **vela-ptt**: evdev gpio-keys Volume-Up press → `vela-voice turn 12` (single-flight);
  result `/run/ptt-last.json`.
- **vela-voice**: end-to-end turn (rt5514 mic → energy VAD thr 500, ±0.25–0.3 s pad, min
  1.5 s → 16 kHz resample → whisper-mini 8 threads no_timestamps → ai-runtimed ask → TTS
  trimmed to ≤260 chars whole sentences → MiniMax speech-02-hd → aplay hw:1,1); appends
  YOU:/VELA lines to `/run/vela-convo.log`.
- **ai-runtimed**: T2 resident server pre-warmed at boot (`t2_resident:true` without user
  ask); approval gate: `privacy=sensitive` T3 → `needs_approval` + id, `pending`,
  `approve|<id>`, `deny|<id>`; vault creds; T3 cloud; TTS.
- Rootfs init starts shell + ptt + prewarm; `/run/vela-shell.log` logs each tap (x,y).

## Verified by user on device
- Screen draws the VELA shell; bottom-right tap starts listening; Volume-Up PTT works;
  conversation appears; spoken replies via TTS; sensitive question ("what is my bank
  password?") triggers the yellow approval overlay and tapping left/right approves/denies.
- Logs: taps `(912,2071)`, `(885,1975)`, `(989,962)`, `(973,2128)`; PTT turn transcript
  "What is my bank password?" stt_s **1.89** (down from 6.64 after 8 threads +
  no_timestamps); convo log France→Paris, India→New Delhi (T3), local T2 refusals.
- Bugs fixed on the way: FE route exclusivity (capture MM1, playback MM2), wrong
  O_NONBLOCK constant (0x4 vs 0x800) that froze vela-shell in its first evdev read,
  fbcon blanking before fb0 existed, markdown/long replies flooding TTS.

## Still to do for a full Phase 3
- Real compositor (Smithay/DRM) with graphical widgets instead of fbcon text UI;
  approval overlay owned by the privileged compositor and crypto-bound to the pending
  request; boot-time auto-start of voice listening gated by hardware key only; visual
  indication of recording/approval state on header.

## Increment: graphical shell v1 + tailscale + forest (2026-12-21)
- `vela-gfx` replaced the fbcon text shell: direct fbdev compositor (offscreen ARGB canvas,
  one memcpy flush per frame), bitmap fonts (SFNS/Arial rasterized), bubbles with correct
  wrapping, model chip (tap cycles MiniMax-M3.1-Flash → M4 → M3 → M2.7 → DeepSeek-Flash via
  `models`/`set-model`), Wi-Fi panel (iw scan, SSID list, on-screen keyboard, wpa_supplicant
  restart + DHCP), mic button, listening banner driven by /run/vela-stage + /run/voice.active,
  compositor-owned approval modal (tap left/right), fbcon detached, panel kept unblanked.
- Tailscale (userspace tun) + dropbear SSH (key-only) start at boot; authkey via
  /etc/vela/tailscale.conf else login URL in /run/tailscale.log.
- Animated forest background (sky gradient, stars, moon, parallax hills, swaying pines).
- Voice latency fixes: setup-mixer moved to boot (/run/mixer.ready marker), streaming VAD
  (start at speech +0.2 s pre-roll, stop after 1.2 s silence), stage files drive the
  LISTENING/TRANSCRIBING/THINKING banner instantly.

## ascii.rest restyle (2026-12-21)
- Palette from ascii.rest dark theme: bg #0b0e14, well #1a1d21, ink #e8ebef, text #c3c9d1,
  muted #8c95a1, accent orange #f97316; square corners, monospace everywhere
  (SFNSMono 16/22/34 fixed-advance bitmap fonts), bracketed chips `[ model: … ]`,
  `[ wifi: … ]`, lowercase labels, http-style `you> ` / `vela> ` transcript in a `--well`
  panel.
- Background: ascii.rest "misty-forest" dot-art scene (200×199 glyph frame downsampled to
  77×76 density grid `. o @`, dim slate #8793a5→#2e3846) with animated fog shimmer
  (sinusoidal row shift + vertical drift). Extracted from https://ascii.rest/misty-forest/
  (design credit @bas3line / ascii.rest).
- Mic button = inverted ink block "mic / talk"; approval modal = square well panel with
  orange border, approve (ink) / deny (orange) blocks.

## Scene + ephemeral banner update (2026-12-21)
- Background = ascii.rest **tokyo-rain** frame sampled to 180×170 cells at 6 px/char (tiny art
  font) in cool slate with sparse neon accents (cyan/pink/amber) in the lower city band and
  cyan-tinted falling rain streaks; same scene in the boot splash.
- Chat is ephemeral and lives in the bottom **banner** (no top transcript): stage label
  ([ listening... ] / [ transcribing... ] / [ thinking... ] / [ speaking... ]), user line
  green #4ade80, bot line yellow #facc15; banner clears 3 s after TTS WAV duration ends.
- History remains only in /run/vela-convo.log (not on screen).

- Caption banner v2: height computed from wrapped line count (full text, no truncation);
  reply rendered dim olive (#6b5b1e) with spoken characters lit bright yellow (#fde047)
  driven by elapsed time since /run/tts.wav mtime ÷ WAV duration (16 kHz S16 → 32000 B/s);
  clears 3 s after speech ends.

- Black-prism boot splash: ascii.rest black-prism frame (200×199 → 135×136 grid) rendered
  full-screen with per-cell prism-dispersion colours (256-colour ANSI cube, hue sweeps
  across columns + shimmer), cursor-positioned glyph runs, hidden cursor; runs until fb0
  appears + 2.5 s.
- Shell footer strip + instruction lines removed; transparent "mic" text button over the
  scene; footer drawn under the caption banner (banner was being covered by the footer).

- Control center: top-bar `[ ^ ]` arrow opens a drop-down 2-col grid (ascii.rest style):
  wifi (opens scan panel), model (opens model list, tap to set), brightness -/+ (backlight
  ae94000.dsi.0, max 1023), volume -/+ (/run/vela-vol 0..10 → Bottom/Top Digital PCM
  Volume 0..912), tailscale state, battery %.

- Astrid identity rename (UI title, prompts, agent persona). Talk button has outlined bg.
- Astrid harness (vela-agent): Anthropic tool loop (shell, fetch, search, remember/recall,
  device, skills, ask_astrid); session memory; arm grid server :7731 (PING/STATUS/TASK/SAY/
  DEVICE/ASTRID/HANDOFF/SESSIONS/SESSION/NEWSESSION); phone↔workstation bridge via
  astrid_bridge http://<tailnet-address>:8765 (/api/send + /api/state polling, X-Desk-Token).
- T0 device executor: battery/wifi status, time, brightness, volume now answer/act.
- Sessions: /run/vela-sessions/<id>.md + index; /run/vela-session-current; control center
  tiles [sessions] (switcher list) and [new chat].
- Stock Android removed from slot A (system_a, vendor_a, boot_a, dtbo_a, vbmeta_a erased).
