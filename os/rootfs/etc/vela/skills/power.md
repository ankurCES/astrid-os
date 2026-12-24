# Power & hard keys
- Short Power press = screen off / wake (backlight 0 + fb blank; any touch or Power wakes).
- Long Power (0.7 s) = push-to-talk voice turn.
- Power + Volume Up = power menu (Reboot, Power off, Restart UI, Screenshot, Cancel,
  Screen off, Suspend; Vol keys move, Power/tap selects).
- Volume Up/Down = volume 0-10 with OSD indicator; Mute via Controls/agent.
- Suspend = s2idle (echo mem > /sys/power/state); wake with Power.
- Soft keys in Controls screen mirror all power/volume/camera/voice/type actions.
- Watchdog restarts gfx/ptt if heartbeats stall >12 s.
