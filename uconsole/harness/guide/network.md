# Networks
- Where we are: `ip -br a`, `ip r`, `nmcli device`. Who else is there: `arp-scan -l` (root), `nmap -sn 192.168.x.0/24`, `avahi-browse -art`.
- Only networks and machines of the person. In a network that is not theirs (a cafe, a hotel): look at nothing but the own connection.
- One machine: `nmap -sV -T4 HOST`, `curl -sI`, `ssh`, `smbclient -L`, `mosquitto_sub -t '#' -v`. SSH keys of the lab are in /astrid/lab/.ssh; make one there when it is needed and show the person the public half.
- Speed and faults: `iperf3`, `mtr -rwc 20`, `dig`, `ethtool`. Packets: `tcpdump -i any -c 200 -w /astrid/lab/x.pcap` (root), then `tshark -r`.
- The Wi-Fi chip cannot listen to other people's packets (no monitor mode).
- Joining a Wi-Fi network changes this machine's own connection, and with it your line to the model: say so first.
