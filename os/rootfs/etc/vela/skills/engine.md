# generative-ascii-ui
The shell (vela-gfx) renders a full-screen ascii.rest style scene (tokyo-rain, black-prism) via the scene engine (vela-gfx/src/scene.rs: Scene art grid 200x99 + SceneStyle palette/accents/rain/shimmer).
Turn state inputs: /run/vela-stage (recording|transcribing|thinking|speaking), /run/vela-live.json, /run/vela-turn.json.
Voice turns show a caption banner: transcript green, reply yellow with karaoke highlight, clears 3 s after speech.
