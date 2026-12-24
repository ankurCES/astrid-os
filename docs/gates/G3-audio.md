# Gate G3 — audio (2026-12-19)

## Hardware recognised (mainline 6.11.3-sdm670)
Card 1 `G3a` ("sdm660-internal - Google Pixel 3a") registered by `sdm660-int-sndcard`:
- CS35L36 x2 (I2C 2-0040/2-0041, rev B0) as smart speaker amps on Secondary TDM0 playback
  (q6afe `SECONDARY_TDM_RX_0`).
- PM660L/PM8916 WCD codec on SPI (`qcom,pm8916-wcd-spmi-codec`, v4) + LPASS codec on
  Internal MI2S playback/capture (`INT0_MI2S_RX`, `INT3_MI2S_TX`) — headset/earpiece codec.
- RT5514 mic DSP (Primary TDM0 capture) has **no driver** in this kernel → 4-mic array
  path is unavailable; capture must go via PM660L ADC/DMIC.
- 5 playback PCMs (MultiMedia1-4 + VoiceMMode1) and 5 capture PCMs exist.

## Speaker playback — PASS
Using ALSA from Nura rootfs (aplay/amixer/speaker-test + libasound + ucm2 copied into
initramfs):
- Route: `amixer cset name='SEC_TDM_RX_0 Audio Mixer MultiMedia1' 1`
- CS35L36 controls per sargo UCM boot sequence (Top/Bottom Analog PCM Volume 17,
  amp gain zero-cross, PDM LDM ramps, LDM Select, Channel Mux RX1/RX2) and
  `Top/Bottom AMP Enable Switch` on.
- Volume trap: `Digital PCM Volume` range is 0..912 (−102..+12 dB). At 220 it is ≈−74 dB
  (inaudible); at 850 the test tone is clearly audible.
- `speaker-test -D hw:1,0 -t sine -f 440 -c 2 -r 48000 -F S16_LE` → user confirmed the
  440 Hz tone from the phone speaker.

## Microphone capture — PARTIAL
- Routing `MultiMedia1 Mixer INT3_MI2S_TX 1`, `Digital DEC1/2 MUX DMIC1`, DMIC muxes,
  ADC volume → `arecord -D hw:1,0 -f S16_LE -r 48000 -c 2 -d 3` runs cleanly and fills
  576000 bytes, but samples are all zero. Correct PM660L codec capture recipe (bias /
  analog-mic vs DMIC DAPM path, or the rt5514 fallback) still missing.
- pmOS/Nura's sargo UCM only ships a VoiceCall use case; there is no HiFi capture recipe
  to copy (Nura likely routes via PulseAudio/PipeWire).

## Next
- Capture: find the working UCM/DAPM sequence (analog AMIC path: `Digital DEC1 MUX=ADC1`,
  `Analog ADC2 MUX`, MIC Boost, BIAS switch) or check whether sargo's built-in mics are
  actually wired to the LPASS codec (`LPI_MI2S_TX_3` route used in VoiceCall.conf).
- Headphones/earpiece (INT0_MI2S_RX → PM660L) and headset jack detection (input device
  "Google Pixel 3a Headset Jack" already registered).

## Analog / DMIC capture follow-up (2026-12-19)

- Devices: PM660L/PM8916 WCD codec controls + **rt5514 is present and bound on I2C**
  (driver `SND_SOC_RT5514=y`; its "ADC1/ADC2 Capture Volume" controls are the rt5514
  volumes, max 63). rt5514 also has an SPI node (spi0.0, SND_SOC_RT5514_SPI=y) for its DSP.
- PM660L path (MultiMedia1 Mixer INT3_MI2S_TX → Internal MI2S capture):
  - DEC1/DEC2 = DMIC1, DMIC muxes → record runs, **all zero**.
  - Analog: `Analog ADC2 MUX` INP2, DEC1=ADC1, DEC2=ADC2, MIC Boost 8,
    Analog ADC2 Volume 8, ADC capture 63 → **non-zero data**: DC offsets (−15 / +360),
    range −37…368 over 15 s (weak ±~20 counts swing while tapping).
  - `INP3` → only noise (±35 counts), no response to tap/speech.
- rt5514 Primary TDM capture path (MultiMedia1 Mixer PRIMARY_TDM_TX_0 = 1, ADC1/ADC2
  volumes 63): record runs, **all zero**; rt5514 TDM/SPI DSP needs more setup (its
  firmware/mic-bias/DAPM path is not coming up from the mainline driver).
- `MultiMedia3 Mixer LPI_MI2S_TX_3` from sargo VoiceCall.conf does not exist on this card.

Status: playback PASS; capture PARTIAL — analog INP2 path returns real (very low-level)
signal; loud built-in-mic capture not yet achieved.

## SOLVED — built-in mic capture via rt5514 (2026-12-19)

The built-in mic array is the **rt5514** (I2C 0x57 codec + SPI DSP, both bound). Capture path is
Primary TDM0 Capture → rt5514 AIF1TX → `MultiMedia1` capture PCM (`hw:1,0` capture).

Working recipe:
```
amixer -D hw:1 cset name='Sto1 ADC MIXL DMIC Switch' 1
amixer -D hw:1 cset name='Sto1 ADC MIXR DMIC Switch' 1
amixer -D hw:1 cset name='Stereo1 DMIC Mux' DMIC1
amixer -D hw:1 cset name='MultiMedia1 Mixer PRIMARY_TDM_TX_0' 1
amixer -D hw:1 cset name='ADC1 Capture Volume' 63   # rt5514 ADC gain (0..63)
arecord -D hw:1,0 -f S16_LE -r 48000 -c 2 -t raw -d 15 out.raw
```
- The enabling pieces were the two `Sto1 ADC MIXL/R DMIC Switch` DAPM switches (default off),
  plus the DPCM route (`MultiMedia1 Mixer PRIMARY_TDM_TX_0`).
- Verified: 15 s stereo 48 kHz, 70 % non-zero bytes, mid-file ambient ≈ ±30 counts, and
  full-scale (−32768 / +32767) on taps/speech — dual-mono L=R. Mic capture PASS.
- Gain note: ADC capture volume was at max 63 during the test → clipping on taps; drop to
  ~45 for clean level.
- The earlier "analog INP2" path was PM660L/headset-mic, not the built-in mic.

## Gate G3 verdict: PASS
- Speaker playback: PASS (CS35L36 amps, 440 Hz tone confirmed by ear).
- Built-in mic capture (rt5514 DMIC via Primary TDM): PASS.
- Remaining nice-to-haves: headphone/earpiece path (INT0_MI2S_RX → PM660L), headset-mic
  path, UCM HiFi config for these routes, suspend hook to stop hexagonrpcd.
