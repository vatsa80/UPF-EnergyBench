#!/bin/bash
#
# Configure iptables in UPF
#
# Paper A: UE <-> DN (p1-dn, 10.100.210.200) traffic is routed, not NATed: the DN has a route to the UE pools
# (10.60.0.0/14) via the UPF's static IP, so the gtp5g datapath is not charged for MASQUERADE.
# Everything else (e.g. ping 8.8.8.8) is still masqueraded as in upstream free5gc-compose.
iptables -t nat -A POSTROUTING -o eth0 -d 10.100.210.200 -j RETURN
iptables -t nat -A POSTROUTING -o eth0  -j MASQUERADE
iptables -I FORWARD 1 -j ACCEPT
