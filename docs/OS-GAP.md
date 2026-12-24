# Astrid OS — capability audit & remaining work (2026-12-13)

## Present & verified
- Boot: flashable slot B (kernel 6.11.3 mainline + squashfs), animated ASTRID ASCII rain→wordmark splash, watchdog heartbeats.
- UI shell (vela-gfx): ascii.rest tokyo-rain background, native openui-lang ASCII renderer (CardHeader/HeroStat/StatTiles/ListBlock/KVList/Bubbles/ProgressBar/Spinner/Divider/ImageBlock ascii art/Buttons), persistent swipeable card stack (/var/vela/cards), 58% scrim, control centre (controls.oui), power menu, volume OSD, on-screen qwerty+symbols keyboard, screenshots→gallery, files app, magnify popup, idle-skip redraw.
- Power: power menu (Reboot/Power off/Restart UI/Screenshot/Cancel/Screen off/Suspend), short Power = screen off/wake, long Power = PTT, Power+VolUp = menu, Vol ± = volume; suspend = s2idle (`echo mem`).
- Input: vela-ptt evdev daemon (all input devices), keyboard → typed agent turns.
- Brain (ai-runtimed + vela-agent): T0 device executor (battery/time/brightness/volume), local T2 Qwen 0.5B, T3 cloud MiniMax (Anthropic API) via tool-loop Astrid harness (shell, fetch, search, browse cards, wiki+portrait img2ascii, img, device, ui, playurl, voice, timer, remember/recall, ask_astrid) + session memory; vault (device-bound ChaCha20+sha256) with cloud + ElevenLabs keys.
- Voice: rt5514 capture + VAD + whisper-mini, TTS (MiniMax default English_Kind-heartedGirl young soft US; ElevenLabs flash v2.5 selectable voices), caption banner CC highlight.
- Media: local static ffmpeg + vela-play ASCII video (72×30, 12 fps) + speaker audio, direct URLs (YouTube removed), local img2ascii (stb: jpeg/png/gif/bmp).
- Connectivity: Wi-Fi (wpa+DHCP, lab sweep list), Tailscale (kernel TUN, persisted state), dropbear SSH, arm grid server :7731, astrid desk bridge sessions, GNSS via QMI LOC over QRTR (vela-loc) + IP fallback for approximate.
- Storage: /var/vela ext4 on freed system_a (300MB; sessions, memory, cards, screenshots, images); stock Android erased.
- Build: docker kbuild cross-compilers, pack_bootimg, consh/grid.py tooling.

## Missing / next (priority order)
1. Camera: raw Bayer capture exists (G5); need ISP-free demosaic→ASCII/vision: IMX363 capture → BMP/ASCII preview button; vision model (Qwen2.5-VL-2B q4 via llama-mtmd) with "vela-vision ask".
2. Duplex voice: streaming Piper/cloud TTS + partial STT + VAD barge-in (currently PTT turn-based).
3. Screen lock / auto-timeout (idle dim/off after N min, optional PIN), quick settings brightness slider bar, notification center.
4. GPS: TTFF outdoor validation; GPS-backed maps card (OSM tile fetch + ASCII map) — currently only location text/appximate.
5. Settings app (theme, default voice UI, tailscale toggle, update), OTA A/B rollback + signed updates, LUKS userdata vault, relock with own AVB key.
6. Telephony/SMS intentionally skipped; no interactive video/browser engine (deliberate speed choice).
7. Persistent writable root overlay for config edits (currently rootfs squashfs + /var/vela).
