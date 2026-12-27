# This system
- Debian 13 on a CM4 with 4 GB. Screen: sway as the user pi, with Astrid Deck (/opt/astrid/deck/app.py) in it; terminal foot, browser Firefox (profile ~/.mozilla/firefox/astrid; its looks: /opt/astrid/web), editor micro.
- Services: astrid (listens; C++), astrid-screen (sway and the Deck), astrid-harness (you), astrid-eyes (Freefall, only while it is used), NetworkManager, bluetooth, ssh (only when a key was put on the card).
- Collected: /astrid/own (Drives: WiGLE csv; Memory: one JSON a line; Sound), /astrid/others (copies from the owner's other devices). Do not change these. Recordings of traffic: /astrid/captures; projects: /astrid/flares. Your place is /astrid/lab; notes: /astrid/notes.
- New packages: `apt-get install` (root). Say what and why first. Your own Python things: a venv in /astrid/lab.
- Brightness: /sys/class/backlight/*/brightness, 1 to 9, never 0. Battery: /sys/class/power_supply/axp20x-battery. Restart: `systemctl reboot` (root).
- The USB port only works as a host: a computer never sees this machine as a USB device. To hand files over: ssh or sftp, the page System, Share, or a USB stick.
- Do not change /opt/astrid, /astrid/harness, /etc/systemd/system/astrid*, or how you are asked for permission.
