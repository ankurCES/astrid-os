# Speech
- The microphone is a Bluetooth headset: page System, Voice (`deck open voice`). Speech becomes text here, with whisper.cpp (/opt/astrid/voice). Hold Y, or press Fn+Alt+Space.
- A headset is heard only in its headset mode (HFP). As the person: `wpctl status`, `pactl list cards short`, `pactl set-card-profile CARD headset-head-unit`; back to good music with `a2dp-sink`. `bluetoothctl info ADDRESS` shows whether it offers Handsfree (111e).
- Freefall (/opt/astrid/freefall) works the program in front by looking at the screen. It runs only when asked for: `systemctl status astrid-eyes`.
- Speaking aloud: `espeak-ng "words"` as the person.
