#!/usr/bin/env bash
# Paper A E2 unattended chain (RQ2: same total load on 1 UPF vs split over 2 UPFs), go-upf + gtp5g datapath.
# Balanced order A-B-B-A: 1upf -> 2upf -> 2upf -> 1upf. Each segment: switch topology, attach both UEs and verify
# placement, settle, 10 min idle (both UEs attached), 3-rep sweep. => 6 reps + 2 idle runs per topology.
#   LOGFILE=e2-<stamp>.log setsid nohup bash scripts/e2_run.sh > results/summary/e2-<stamp>.log 2>&1 < /dev/null &
# A failed stage is logged and skipped; later stages still run. Never deletes anything in results/.
set -uo pipefail
cd "$(dirname "$0")/.."
ts() { date '+%F %T'; }
log() { echo "[$(ts)] $*"; }
STATUS=()
rxb() { docker exec "$1" cat /sys/class/net/eth0/statistics/rx_bytes 2>/dev/null || echo 0; }

preflight() {
  if bash scripts/preflight.sh > /tmp/greenp1_preflight.txt 2>&1; then log "preflight PASSED"; return 0; fi
  log "preflight FAILED:"; grep -E 'FAIL' /tmp/greenp1_preflight.txt; return 1
}

switch_topo() {  # $1 = 1upf | 2upf
  docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
  docker exec p1-dn pkill iperf3 >/dev/null 2>&1
  if [ "$1" = 2upf ]; then TOPO=2upf bash scripts/dc.sh up -d >/dev/null 2>&1
  else bash scripts/dc.sh up -d --remove-orphans >/dev/null 2>&1; fi
  sleep 20
  log "topology $1: containers $(docker ps --format '{{.Names}}' | grep -E '^p1-upf2?$' | sort | tr '\n' ' ')" \
      "dn routes: $(docker exec p1-dn ip route | grep -c '^10\.6')"
}

ue_check() {  # $1 = 1upf | 2upf. Attach UE-A then UE-B; verify IPs, pings, a dual UDP test and per-UPF placement.
  for try in 1 2 3; do
    docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1; sleep 2
    docker exec -d p1-ueransim sh -c './nr-ue -c ./config/uecfg.yaml > /tmp/ue.log 2>&1'
    for _ in $(seq 1 30); do docker exec p1-ueransim ip link show uesimtun0 >/dev/null 2>&1 && break; sleep 2; done
    docker exec -d p1-ueransim sh -c './nr-ue -c ./config/uecfg2.yaml > /tmp/ue2.log 2>&1'
    for _ in $(seq 1 30); do docker exec p1-ueransim ip link show uesimtun1 >/dev/null 2>&1 && break; sleep 2; done
    ipa=$(docker exec p1-ueransim ip -4 -o addr show uesimtun0 2>/dev/null | awk '{print $4}' | cut -d/ -f1)
    ipb=$(docker exec p1-ueransim ip -4 -o addr show uesimtun1 2>/dev/null | awk '{print $4}' | cut -d/ -f1)
    for t in uesimtun0 uesimtun1; do docker exec p1-ueransim ping -I $t -c 10 -i 0.3 -W 1 10.100.210.200 >/dev/null 2>&1; done
    pa=$(docker exec p1-ueransim ping -I uesimtun0 -c 10 -i 0.3 -W 1 10.100.210.200 2>/dev/null | grep -oE '[0-9]+ received' | cut -d' ' -f1)
    pb=$(docker exec p1-ueransim ping -I uesimtun1 -c 10 -i 0.3 -W 1 10.100.210.200 2>/dev/null | grep -oE '[0-9]+ received' | cut -d' ' -f1)
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1
    docker exec -d p1-dn iperf3 -s -p 5201; docker exec -d p1-dn iperf3 -s -p 5202; sleep 1
    u1=$(rxb p1-upf); u2=$(rxb p1-upf2)
    la=$(docker exec p1-ueransim iperf3 -u -b 100M -l 1372 -t 5 -c 10.100.210.200 -B "$ipa" -p 5201 --connect-timeout 3000 -J 2>/dev/null \
         | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sum"]["lost_percent"])' 2>/dev/null)
    d1a=$(( $(rxb p1-upf) - u1 )); d2a=$(( $(rxb p1-upf2) - u2 )); u1=$(rxb p1-upf); u2=$(rxb p1-upf2)
    lb=$(docker exec p1-ueransim iperf3 -u -b 100M -l 1372 -t 5 -c 10.100.210.200 -B "$ipb" -p 5202 --connect-timeout 3000 -J 2>/dev/null \
         | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sum"]["lost_percent"])' 2>/dev/null)
    d1b=$(( $(rxb p1-upf) - u1 )); d2b=$(( $(rxb p1-upf2) - u2 ))
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1
    # placement: UE-A traffic must hit UPF1; UE-B must hit UPF1 (1upf) or UPF2 (2upf). 5 s @100M ~ 65 MB.
    if [ "$1" = 2upf ]; then place=$([ $d1a -gt 30000000 ] && [ $d2b -gt 30000000 ] && [ $d1b -lt 5000000 ] && echo ok || echo BAD)
    else place=$([ $d1a -gt 30000000 ] && [ $d1b -gt 30000000 ] && echo ok || echo BAD); fi
    log "$1 UE check try $try: A=$ipa ping ${pa:-0}/10 loss ${la:-n/a}% | B=$ipb ping ${pb:-0}/10 loss ${lb:-n/a}% |" \
        "UPF1 rx A/B $((d1a/1000000))/$((d1b/1000000)) MB, UPF2 rx A/B $((d2a/1000000))/$((d2b/1000000)) MB -> placement $place"
    if [[ "$ipa" == 10.60.* && "$ipb" == 10.61.* ]] && [ "${pa:-0}" -ge 9 ] && [ "${pb:-0}" -ge 9 ] && [ "$place" = ok ] \
       && [ -n "$la" ] && [ -n "$lb" ] && python3 -c "import sys; sys.exit(0 if float('$la')<1 and float('$lb')<1 else 1)"; then
      return 0
    fi
  done
  return 1
}

run() {  # $1 = config
  preflight || { STATUS+=("$1: SKIPPED (preflight)"); return 1; }
  log "RUN $1"
  if uv run python -m greenp1.sweep "$1"; then STATUS+=("$1: OK"); else STATUS+=("$1: FAILED rc=$?"); fi
}

segment() {  # $1 = topology, $2 = segment no.
  log "---- segment $2: $1 ----"
  switch_topo "$1"
  if ue_check "$1"; then
    sleep 120
    run "configs/e2_$1_idle.yaml"
    run "configs/e2_$1.yaml"
  else
    STATUS+=("segment $2 ($1): SKIPPED (UE/placement check failed)")
  fi
}

log "=== E2 chain start (A-B-B-A: 1upf 2upf 2upf 1upf) ==="
preflight || log "WARNING: initial preflight failed; each stage re-checks"
UPF=eupf TOPO=2upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
TOPO=2upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
log "5GC stack down"; sleep 60
bash scripts/dc.sh up -d >/dev/null 2>&1; sleep 25
n=0; for topo in 1upf 2upf 2upf 1upf; do n=$((n+1)); segment "$topo" "$n"; done

log "analyze"
uv run python -m greenp1.analyze || STATUS+=("analyze: FAILED")
docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
TOPO=2upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
log "=== E2 chain done ==="
printf '  %s\n' "${STATUS[@]}"
{
  echo; echo "## $(date +%F) — E2 chain (scripts/e2_run.sh, A-B-B-A: 1upf 2upf 2upf 1upf)"
  printf -- '- %s\n' "${STATUS[@]}"
  echo "- Full log: results/summary/$(basename "${LOGFILE:-e2.log}")"
} > /tmp/greenp1_e2_status.md
# insert above the analyze marker block so notes.md keeps the change log first and the auto block last
python3 - <<'EOF'
p = "results/summary/notes.md"; s = open(p).read(); add = open("/tmp/greenp1_e2_status.md").read()
m = "<!-- analyze:begin"
i = s.find(m)
s = (s[:i].rstrip("\n") + "\n" + add + "\n" + s[i:]) if i >= 0 else s + add
open(p, "w").write(s)
EOF
