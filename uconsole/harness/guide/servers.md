# In the server room
- First, look: `deck open check` has ping, name, route, certificate and ports of a machine; `deck open cable` the speed of the cable and the switch port at its other end (LLDP, CDP).
- A machine without a screen: serial console (serial.md), `ssh`, or its management controller: `ipmitool -I lanplus -H HOST -U USER -E sensor|sel list|chassis status|sol activate` (password in IPMI_PASSWORD; ask the person to type it in the terminal, never write it down). Redfish: `curl -k https://HOST/redfish/v1/`.
- Switches and UPS over SNMP: `snmpwalk -v2c -c COMMUNITY HOST 1.3.6.1.2.1.2.2.1` (interfaces), `...17` (bridge table), `1.3.6.1.2.1.33` (UPS).
- Disks: `smartctl -a -j /dev/X`, `nvme smart-log`. A failing disk: copy first with `ddrescue -d /dev/X image map` onto another drive, then repair the copy. Lost partitions: `testdisk`.
- Cable and speed: `ethtool IF`, `iperf3 -c HOST`, `mtr -rwc 20 HOST`. A quick DHCP or PXE server only on a cable that is not part of somebody's network.
- Power off, restart, firmware, BIOS, RAID and partition changes: say what will happen to whom, and wait for a yes in the chat.
- Machines that are not in this network: `tailscale status` lists the person's own (page System, Tailscale). They have names, so `ssh NAME`, `nmap NAME`, `curl http://NAME:PORT` work as at home; `tailscale ping NAME` says whether the way is straight. Do not change the tailnet itself (up, down, logout, set, serve, funnel) without a yes in the chat.
- Write down what you find while you are there: a Flare with one task per finding (flares.md).
