#!/usr/bin/env bash
# docker compose wrapper for the Paper A testbed.
#   bash scripts/dc.sh up -d            (any 'docker compose' args)
# Why: the project folder name contains "%5G", which docker compose misreads as a URL escape while validating
# ("invalid URL escape %5G"). We run compose through a %-free symlink to testbed/free5gc-compose instead.
# Project name is always 'greenp1' (containers are named p1-*, network br-greenp1 / 10.100.210.0/24).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LINK="$HOME/.local/share/greenp1/testbed"
mkdir -p "$(dirname "$LINK")"
ln -sfn "$ROOT/testbed/free5gc-compose" "$LINK"
cd "$LINK"
exec docker compose -p greenp1 "$@"
