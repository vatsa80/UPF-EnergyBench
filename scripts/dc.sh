#!/usr/bin/env bash
# docker compose wrapper for the Paper A testbed.
#   bash scripts/dc.sh up -d                       gtp5g UPF (go-upf + gtp5g kernel module), default
#   UPF=eupf bash scripts/dc.sh up -d              eUPF (eBPF/XDP), native XDP (default); then: bash scripts/eupf_veth_xdp.sh
#   UPF=eupf XDP_MODE=generic bash scripts/dc.sh up -d  (generic XDP; no veth helper needed)
# Use the same UPF= value for every command on a running stack (ps, logs, down, ...).
# Why: the project folder name contains "%5G", which docker compose misreads as a URL escape while validating
# ("invalid URL escape %5G"). We run compose through a %-free symlink to testbed/free5gc-compose instead.
# Project name is always 'greenp1' (containers are named p1-*, network br-greenp1 / 10.100.210.0/24).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LINK="$HOME/.local/share/greenp1/testbed"
mkdir -p "$(dirname "$LINK")"
ln -sfn "$ROOT/testbed/free5gc-compose" "$LINK"
cd "$LINK"
files=(-f docker-compose.yaml)
case "${UPF:-gtp5g}" in
  gtp5g) ;;
  eupf)  files+=(-f docker-compose.eupf.yaml) ;;
  *) echo "UPF must be gtp5g or eupf" >&2; exit 2 ;;
esac
exec docker compose -p greenp1 "${files[@]}" "$@"
