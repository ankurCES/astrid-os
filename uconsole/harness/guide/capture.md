# Recorded traffic
- The person records on the page Lab, Capture (`deck open capture`). Recordings: /astrid/captures/*.pcapng, summaries: /astrid/own/Captures/*.json (hosts, names asked for, talks, what went unencrypted). Read the summary first.
- Look into packets in the look place, which has no network: `tshark -r FILE -q -z conv,ip`, `-z io,phs`, `-z endpoints,eth`, `-Y 'dns' -T fields -e dns.qry.name | sort | uniq -c | sort -rn`.
- Worth saying: devices nobody expects, old protocols (Telnet, FTP, SMBv1, SNMP v1/v2), names that look like malware, retransmissions, duplicate addresses, a second DHCP server.
- Only the person's own network. Do not pull other people's traffic towards this machine (no ARP or DNS tricks), and do not write out passwords or messages you come across: say that they went unencrypted, and where.
