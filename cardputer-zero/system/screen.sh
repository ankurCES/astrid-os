#!/bin/sh
# Which graphics card has the HDMI port (the small screen is another one), and the size to draw: 1280 x 720 is what this chip can move smoothly.
for c in /sys/class/drm/card*-HDMI-A-1; do n=${c##*/}; n=${n%%-*}; done
printf '{"device":"/dev/dri/%s","hwcursor":false,"outputs":[{"name":"HDMI1","mode":"%s"}]}\n' "$n" "$(grep -qx 1280x720 "$c/modes" && echo 1280x720 || echo preferred)" > /run/astrid-deck/screen.json
