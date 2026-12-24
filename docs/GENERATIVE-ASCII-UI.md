# VELA generative ASCII UI engine — design plan

Goal: the interface itself is generated from the conversation. Every utterance selects or
synthesises an animated ASCII scene, and tool results render as ephemeral ASCII widgets —
"OpenUI, but the output is an animated terminal" — on the phone's 1080×2220 grid.

## 1. Display model (the part that changes now)

- **One ephemeral turn at the bottom.** Nothing accumulates on screen while talking:
  1. LISTENING — banner + listening glyph (mic pulse, waveform of input level).
  2. TRANSCRIBING — user's utterance appears as it is decoded (green `you>` line).
  3. THINKING — the `you>` text stays; a cursor/spinner runs.
  4. REPLY — response appears below in yellow `vela>` (streamed as tokens arrive).
  5. SPEAKING — reply stays, TTS plays; after TTS ends + **3 s** the whole turn fades
     out (glyph-dissolve into the background) and only the ambient scene remains.
- Persistent history lives in `vaultd` / `/run/vela-convo.log`; pull it with a swipe-up
  "history" gesture when wanted. The screen is a stage, not a scrollback buffer.
- State carrier: `vela-voice` writes `/run/vela-turn.json`
  `{id, stage: listening|transcribing|thinking|speaking|done, transcript, reply, tier,
  started_at, spoken_at, done_at}`. The shell clears when `now > done_at + 3.0`.
  Streaming tokens append to the file (`llama-served` and cloud client emit deltas).

## 2. The generative layer — three ranks, cheapest first

```
utterance + router result (intent, entities)
        │
        ▼
[1] Theme resolver        keywords + tiny embedder → theme/scene id (+ mood palette)
        ▼
[2] Scene composer        layered ASCII scene DSL → glyph grid (77×76) → fb
        ▼
[3] Widget synthesizer    typed cards from tool results (timer/weather/call/map/music)
        ▼
[4] (cloud) Scene spec    LLM returns a constrained JSON spec of the same DSL when
                          local resolution is low-confidence or the user asks for
                          something new ("show me a city at night with rain")
```

**1. Theme resolver (always local, <5 ms).** Reuses the T0/T1 path: intent + keywords +
the 384-dim embedding of the utterance compared against per-theme centroids baked at build
time (weather: rain/storm/snow/fog; time: dawn/dusk/night; place: city/forest/ocean/desert/
space; mood: calm/energetic/focus; topic nouns). Output:
`{theme, palette, intensity, duration}`. Confidence < 0.6 → ask the cloud for a spec.

**2. Scene composer — glyph-grid DSL.** Scenes are programs, not pictures. DSL primitives,
all emitting into the 77×76 cell grid:
- `layer(name, density, drift, wind, opacity)` — parallax bands.
- `dots(piece)` — an ascii.rest-style dot-art frame (imported or procedural).
- `field(generator)` — procedural emitters: rain streaks, snow, stars, fireflies, fog
  shimmer, water ripples, clouds, city lights, grass sway, sun/moon, catenary wires.
- `object(sprite)` — packed ASCII sprites (tree, torii, skyline, mountain, robot, phone).
- `palette` — ink + 2 accent colours; themes carry e.g. tokyo-rain (slate + neon accents),
  forest (greens), dusk (orange/violet), space (indigo/white).
- `motion` — per-layer time functions (sin sway, drift speed, fall rate, flash).
Rendering is deterministic from `(seed, t)`: no stored frames, any moment reproducible.

Budget: compose ≤ 3 ms, blit ≤ 5 ms on one core at 8 fps (125 ms); scene runs on the same
offscreen canvas as the UI so nothing flickers.

**3. Widget synthesizer — results become ASCII objects.** Tool/tool-call results carry a
type; the synthesizer maps type → widget component with its own animation:
- `timer` → hourglass/countdown ring in ASCII digits, ticks each second.
- `weather` → temperature card with the theme's weather (rain in the scene = real rain).
- `music` → equalizer bars + marquee title; scene pulses with the beat.
- `call` → ASCII phone card, ringing marks; `maps` → ASCII map strip with a moving pointer.
- `camera` → captured frame rendered as dot-art (Bayer→grayscale→density grid) inline in the
  transcript.
- `approval` → the existing modal, themed.
Widgets are glyph grids too (no separate drawing path); they sit in a reserved bottom zone
of the grid, the scene composes around them.

**4. LLM-authored scenes (cloud, opt-in).** For novel requests the T3 model receives a
compact DSL reference and must answer with JSON:
`{"theme":"...","palette":["#..","#.."],"layers":[{"kind":"rain","density":0.4,"speed":1.2},…],
"objects":[{"name":"torii","x":0.6,"y":0.8,"scale":0.3}], "caption":"..."}`.
Only the closed vocabulary is accepted (no arbitrary code, no free strings in rendering);
unknown fields are dropped, numeric ranges clamped, max 6 layers/8 objects. The same
validator rejects anything over budget. The authored spec is cached by theme hash so the
second request is local.

## 3. Data model & crates

- `vela-ui-spec` (new crate): serde-free JSON-ish parser (reuse the tiny parser in
  ai-runtimed) + types for SceneSpec / WidgetSpec + validation.
- `vela-scene` (new crate): DSL interpreter → glyph grid (chars + colours); theme packs are
  plain data files in the image (`/usr/share/vela/themes/*.scene`): imports from ascii.rest
  (tokyo-rain, misty-forest, alpine-dawn, kyoto-dusk, jungle-falls — credit @bas3line) plus
  procedural packs (stars, ocean, snow, fire).
- `vela-gfx`: gets a `Renderer` that takes `(SceneSpec, Widgets, TurnState)`; no hardcoded
  background any more.
- `ai-runtimed`: adds `scene|<text>` → resolver result; `spec|<text>` → cloud-authored
  validated spec (only when asked/needed); `widget|<tool-json>` → widget spec.
- Everything stays std-only static musl, no JS/WebView in the core shell.

## 4. Interaction flow

```
speech → STT → transcript
   ├─ router intent/entities (already exists)
   ├─ /run/vela-turn.json stage=thinking
   ├─ scene = resolve(transcript)            ← background morphs when transcription lands
   ├─ ans = ask(transcript)                  ← T2/T3
   ├─ widget = synthesize(tool result)       ← if any tool ran
   ├─ TTS streams, reply yellow below you-green
   └─ 3 s after TTS ends: dissolve turn; scene stays until next utterance
```

Transitions between scenes are glyph-dissolving: each cell morphs from old to new glyph over
~500 ms in scan order (top→bottom with noise), so the background visibly "responds".

## 5. Safety, performance, fallbacks

- The model never writes pixels or code, only validated DSL JSON; everything rendered is
  from the closed vocabulary → no path to arbitrary bytes on the framebuffer.
- Full scene rebuild every 125 ms; if a frame costs >15 ms the engine drops to 5 fps and
  cuts particle counts (self-measured per frame).
- Offline → local theme resolver + procedural packs only; cloud specs cached in
  `/run/vela-themes/`.
- Accessibility: themes clip under text strips; contrast floor enforced (text ≥ 7:1 against
  the strip behind it); animation pauses when the screen is off or in approval modal.
- Privacy: scene resolution is local; only the `spec|` request (explicit or low confidence)
  sends the utterance text to the cloud, marked `data_class:text`.

## 6. Build order

1. **Ephemeral turn model** (now): `/run/vela-turn.json`, hide after done+3 s, green/yellow
   lines; no history on screen.
2. **Theme resolver v0**: 6–8 keyword themes mapped to existing grids (tokyo-rain,
   misty-forest) + 3 procedural packs (stars, ocean waves, snow) + glyph dissolve.
3. **Widget v0**: timer countdown, weather card, music bars, camera dot-art inline.
4. **DSL + interpreter** (`vela-scene`) extracted from v0; themes become data files.
5. **Cloud scene spec** with validator + cache; "show me …" requests generate new scenes.
6. **Personalization**: embedder centroids updated by what the user asks (local only).

## 7. Risks

- Compositing budget on one Cortex-A75: keep glyph blits to changed cells only when static.
- Dot-art density vs legibility: strips behind text lines are mandatory while a turn shows.
- LLM spec quality: validator + fallback theme; never block on the cloud response.
- Image weight: each imported dot-art grid is ~6 KB compressed; procedural packs are code,
  so tens of themes cost almost nothing.

## Scene engine input (v0)

Art: plain text grid, single frame, 200×99 cells (ascii.rest source frame — the page HTML
ships it tiled 2×2; strip to the top-left 200×99 copy). Allowed glyphs by density:
`·`/`.` = 1, `•`/`o` = 2, `●`/`O`/`@` = 3; space = empty.

Style (SceneStyle in vela-gfx/src/scene.rs):
- `cells_x`,`cells_y`: screen grid filling the device below the 196 px header (180×166).
- `dot_max`: max dot size px; density d → dot = clamp(d*dot_max/3, 1, dot_max).
- `base_cols[4]`: colour per density level.
- `accent_cols[4]`, `accent_zone`, `accent_mod`, `accent_lt`: sparse neon overrides in
  the lower band (hash % mod < lt).
- `rain`, `rain_col`, `rain_dim`: falling streak count and colours.
- `shimmer`: horizontal pan amplitude (prism uses colour dispersion in boot-splash).

Boot splash uses the same idea: black-prism 200×99 → 135×136 console grid (135 cols ×
138 rows fbcon, 8×16 px cells = 1080×2208, full screen), 256-colour ANSI cube, per-cell
prism dispersion hue sweeping across columns with shimmer, glyph runs cursor-positioned.
Both the shell background and the boot splash previously sampled the 2×2-tiled HTML
frame, which is why the animation appeared twice stacked.
