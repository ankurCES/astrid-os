#!/bin/sh
# One step brighter or darker, but never dark
for d in /sys/class/backlight/*; do n=$(($(cat "$d/brightness") + $1)); m=$(cat "$d/max_brightness"); [ $n -ge 1 ] && [ $n -le "$m" ] && echo $n > "$d/brightness"; done
