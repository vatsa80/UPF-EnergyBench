#!/usr/bin/env bash
# docker compose wrapper for the Paper A testbed.
#   bash scripts/dc.sh up -d                       gtp5g UPF (go-upf + gtp5g kernel module), default
#   UPF=eupf bash scripts/dc.sh up -d              eUPF (eBPF/XDP), native XDP (default); then: bash scripts/eupf_veth_xdp.sh
#   UPF=eupf XDP_MODE=generic bash scripts/dc.sh up -d  (generic XDP; no veth helper needed)
#   TOPO=2upf bash scripts/dc.sh up -d             E2: adds 2nd UPF (p1-upf2) + SMF config steering SST2 to it
#   TOPO=3upf bash scripts/dc.sh up -d             E3 'dedicated': UPF per slice (p1-upf2 SST2, p1-upf3 SST3); base = 'shared'
# Use the same UPF= / TOPO= values for every command on a running stack (ps, logs, down, ...).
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
case "${TOPO:-1upf}" in
  1upf) ;;
  2upf) files+=(-f docker-compose.2upf.yaml) ;;
  3upf) files+=(-f docker-compose.3upf.yaml) ;;
  *) echo "TOPO must be 1upf, 2upf or 3upf" >&2; exit 2 ;;
esac
exec docker compose -p greenp1 "${files[@]}" "$@"
