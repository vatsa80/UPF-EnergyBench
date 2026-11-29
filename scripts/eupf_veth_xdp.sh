#!/usr/bin/env bash
# Attach a no-op native XDP program to the host-side veth peer of p1-eupf (needed for native-mode XDP_TX on veth).
# Re-run after every (re)creation of p1-eupf: the veth is recreated with a new name. Uses docker (no sudo).
set -euo pipefail
i=$(docker exec p1-eupf cat /sys/class/net/eth0/iflink)
P=$(ip -o link | awk -v i="$i:" '$1==i{sub(/@.*/,"",$2); print $2}')
docker run --rm --net host --privileged greenp1/xdppass:1 sh -c \
  "ip link set dev $P xdpdrv obj /xdp_pass.o sec xdp && ip -d link show $P | grep -oE 'xdp[a-z]* .*prog/xdp id [0-9]+|prog/xdp id [0-9]+' | head -1"
echo "attached no-op XDP to $P (peer of p1-eupf eth0)"
