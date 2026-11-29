#!/usr/bin/env bash
# Paper A order check: E1 in REVERSED order vs overnight.sh -> E1-eupf (native XDP; idle + sweep) first, then E1-gtp5g.
#   setsid nohup bash scripts/e1_reversed.sh > results/summary/e1-reversed-<stamp>.log 2>&1 &
# Same configs, settles and checks as overnight.sh. A failed stage is logged and skipped. Never deletes anything in results/.
set -uo pipefail
cd "$(dirname "$0")/.."
ts() { date '+%F %T'; }
log() { echo "[$(ts)] $*"; }
STATUS=()

preflight() {
  if bash scripts/preflight.sh > /tmp/greenp1_preflight.txt 2>&1; then log "preflight PASSED"; return 0; fi
  log "preflight FAILED:"; grep -E 'FAIL' /tmp/greenp1_preflight.txt; return 1
}

stack_down() {
  UPF=eupf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
  bash scripts/dc.sh --profile extra down >/dev/null 2>&1
  log "5GC stack down"
}

ue_up() {  # (re)attach UE and verify ping + a short UDP test to the DN. $1 = label for logs
  for try in 1 2 3; do
    docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1; sleep 2
    docker exec -d p1-ueransim sh -c './nr-ue -c ./config/uecfg.yaml > /tmp/ue.log 2>&1'
    for _ in $(seq 1 30); do docker exec p1-ueransim ip link show uesimtun0 >/dev/null 2>&1 && break; sleep 2; done
    # warm-up pings (eUPF needs neighbour resolution), then the real check
    docker exec p1-ueransim ping -I uesimtun0 -c 10 -i 0.3 -W 1 10.100.210.200 >/dev/null 2>&1
    rx=$(docker exec p1-ueransim ping -I uesimtun0 -c 10 -i 0.3 -W 1 10.100.210.200 2>/dev/null | grep -oE '[0-9]+ received' | cut -d' ' -f1)
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1; docker exec -d p1-dn iperf3 -s -p 5201; sleep 1
    ip=$(docker exec p1-ueransim ip -4 -o addr show uesimtun0 2>/dev/null | awk '{print $4}' | cut -d/ -f1)
    loss=$(docker exec p1-ueransim iperf3 -u -b 100M -l 1372 -t 5 -c 10.100.210.200 -B "$ip" -p 5201 \
           --connect-timeout 3000 -J 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sum"]["lost_percent"])' 2>/dev/null)
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1
    log "$1 UE check try $try: ip=$ip ping=${rx:-0}/10 udp100M_loss=${loss:-n/a}%"
    if [ "${rx:-0}" -ge 9 ] && [ -n "$loss" ] && python3 -c "import sys; sys.exit(0 if float('$loss')<1 else 1)"; then
      return 0
    fi
  done
  return 1
}

run() {  # $1 = config; runs sweep after preflight
  preflight || { STATUS+=("$1: SKIPPED (preflight)"); return 1; }
  log "RUN $1"
  if uv run python -m greenp1.sweep "$1"; then STATUS+=("$1: OK"); else STATUS+=("$1: FAILED rc=$?"); fi
}
log "=== E1 reversed-order chain start ==="
preflight || log "WARNING: initial preflight failed; each stage re-checks"
stack_down; sleep 120

# ---- E1 eUPF (native XDP) first ----
log "bring up 5GC core with eUPF (native XDP)"
UPF=eupf bash scripts/dc.sh up -d >/dev/null 2>&1; sleep 4
bash scripts/eupf_veth_xdp.sh || log "WARNING: veth no-op XDP attach failed"
sleep 21
mode=$(curl -s -m 3 http://10.100.210.100:8080/api/v1/config | python3 -c 'import json,sys; print(json.load(sys.stdin)["xdp_attach_mode"])' 2>/dev/null)
log "eUPF xdp_attach_mode=$mode"
if ue_up eupf-native; then
  sleep 120
  run configs/e1_eupf_idle.yaml
  run configs/e1_eupf.yaml
else
  STATUS+=("E1-eupf: SKIPPED (native UE/datapath check failed)")
fi
curl -s -m 3 http://10.100.210.100:8080/api/v1/xdp_stats | tr -d '\n ' ; echo

# ---- switch to gtp5g ----
log "switch UPF to gtp5g"
docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
docker exec p1-dn pkill iperf3 >/dev/null 2>&1
UPF=eupf bash scripts/dc.sh rm -sf free5gc-upf >/dev/null 2>&1
bash scripts/dc.sh up -d free5gc-upf >/dev/null 2>&1; sleep 4
docker restart p1-smf >/dev/null; sleep 15
if ue_up gtp5g; then
  log "gtp5g: datapath $(docker ps --format '{{.Names}}' | grep -E '^p1-e?upf$'), cpuset $(docker inspect -f '{{.HostConfig.CpusetCpus}}' p1-upf)"
  sleep 120
  run configs/e1_gtp5g_idle.yaml
  run configs/e1_gtp5g.yaml
else
  STATUS+=("E1-gtp5g: SKIPPED (UE/datapath check failed)")
fi

# ---- wrap up (analyze pools all E1 runs per label; per-session comparison is done separately) ----
log "analyze"
uv run python -m greenp1.analyze || STATUS+=("analyze: FAILED")
docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
bash scripts/dc.sh --profile extra down >/dev/null 2>&1
log "=== E1 reversed-order chain done ==="
printf '  %s\n' "${STATUS[@]}"
{
  echo; echo "## $(date +%F) — E1 reversed-order chain (scripts/e1_reversed.sh: eUPF first, then gtp5g)"
  printf -- '- %s\n' "${STATUS[@]}"
  echo "- Full log: results/summary/$(basename "${LOGFILE:-e1-reversed.log}")"
} >> results/summary/notes.md
