# Astrid OS — full phone control (device tool actions)
Harness has root shell + device tool; every aspect of the phone is controllable:
- status (battery, wifi, tailscale, model, brightness, volume) | location (GNSS + IP approx)
- ui: device action=ui value=<openui-lang program> renders a persistent swipeable card
  (root = Card([...]); CardHeader/TextContent/HeroStat/StatTiles/ListBlock/KVList/Bubbles/
  ProgressBar/Spinner/Divider/ImageBlock/Buttons). Empty value clears latest. clearcards clears all.
- img: value=<image url> -> local ASCII art path for ImageBlock; camera: value=rear|front ->
  raw capture + local SmolVLM description card; vision: analyze latest camera bmp.
- playurl: value=<direct mp4/webm/mp3/wav url> -> ASCII video player + speaker audio.
- brightness: up|down|<1..1023>; volume: up|down|mute|<0..10>.
- screen: on|off|toggle; suspend (s2idle; power/touch wakes); reboot; poweroff; restartui;
  screenshot; gallery.
- wifi-status | wifi-scan | wifi-connect value="ssid|psk" | wifi-off | wifi-on.
- tailscale | tailscale-up | tailscale-down. ssh/dropbear runs on :22 (root).
- model-list | model-set value=<name>; voice value=list | value=<provider:id> (minimax /
  elevenlabs voices); speak value=<text> (TTS to speaker).
- timer value="seconds,label" (speaks when done).
- skills: dumps these docs. memory: remember/recall tools. shell: arbitrary root busybox sh
  (files, processes, sysfs, /run state, /var/vela storage: cards, img, Pictures, models, notes).
