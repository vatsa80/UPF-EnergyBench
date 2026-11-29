#!/usr/bin/env bash
# Paper A E3 unattended chain (RQ3: 3 slices on 3 dedicated UPFs vs 1 shared UPF), go-upf + gtp5g datapath.
# Balanced order A-B-B-A: shared -> dedicated -> dedicated -> shared. Each segment: switch topology, attach the three
# slice UEs and verify placement, settle, 10 min idle (all UEs attached), 3-rep sweep. => 6 reps + 2 idle runs per topology.
#   shared    = TOPO=1upf (base compose): UPF1 (cpuset 2,3) serves SST1 eMBB, SST2 URLLC, SST3 mMTC
#   dedicated = TOPO=3upf: UPF1 SST1 (2,3), UPF2 SST2 (4,5), UPF3 SST3 (0,1)
#   LOGFILE=e3-<stamp>.log setsid nohup bash scripts/e3_run.sh > results/summary/e3-<stamp>.log 2>&1 < /dev/null &
#   E3_CHECK=shared|dedicated bash scripts/e3_run.sh   # only switch topology + run the UE/placement check (no measurement)
# A failed stage is logged and skipped; later stages still run. Never deletes anything in results/.
set -uo pipefail
cd "$(dirname "$0")/.."
ts() { date '+%F %T'; }
log() { echo "[$(ts)] $*"; }
STATUS=()
rxb() { docker exec "$1" cat /sys/class/net/eth0/statistics/rx_bytes 2>/dev/null || echo 0; }
DN=10.100.210.200

preflight() {
  if bash scripts/preflight.sh > /tmp/greenp1_preflight.txt 2>&1; then log "preflight PASSED"; return 0; fi
  log "preflight FAILED:"; grep -E 'FAIL' /tmp/greenp1_preflight.txt; return 1
}

topo_of() { [ "$1" = dedicated ] && echo 3upf || echo 1upf; }

switch_topo() {  # $1 = shared | dedicated
  docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
  docker exec p1-dn pkill iperf3 >/dev/null 2>&1
  if [ "$1" = dedicated ]; then TOPO=3upf bash scripts/dc.sh up -d >/dev/null 2>&1
  else bash scripts/dc.sh up -d --remove-orphans >/dev/null 2>&1; fi
  sleep 20
  log "topology $1: containers $(docker ps --format '{{.Names}}' | grep -E '^p1-upf[23]?$' | sort | tr '\n' ' ')" \
      "dn routes: $(docker exec p1-dn ip route | grep '^10\.6' | cut -d' ' -f1,3 | tr '\n' ';')"
}

udp_loss() {  # $1 = bind ip, $2 = port
  docker exec p1-ueransim iperf3 -u -b 100M -l 1372 -t 5 -c $DN -B "$1" -p "$2" --connect-timeout 3000 -J 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sum"]["lost_percent"])' 2>/dev/null
}

ue_check() {  # $1 = shared | dedicated. Attach UE-A/B/C (SST1/2/3); verify IPs, pings, UDP loss and per-UPF placement.
  local want_b=p1-upf want_c=p1-upf
  [ "$1" = dedicated ] && { want_b=p1-upf2; want_c=p1-upf3; }
  for try in 1 2 3; do
    docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1; sleep 2
    i=0
    for cfg in uecfg uecfg2 uecfg3; do   # attach one at a time so uesimtun0/1/2 = A/B/C
      docker exec -d p1-ueransim sh -c "./nr-ue -c ./config/$cfg.yaml > /tmp/$cfg.log 2>&1"
      for _ in $(seq 1 30); do docker exec p1-ueransim ip link show uesimtun$i >/dev/null 2>&1 && break; sleep 2; done
      i=$((i+1))
    done
    ok=1; msg=""
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1
    for p in 5201 5202 5203; do docker exec -d p1-dn iperf3 -s -p $p; done; sleep 1
    for k in 0 1 2; do
      name=$(echo A B C | cut -d' ' -f$((k+1))); pool=10.6$k; port=520$((k+1))
      want=p1-upf; [ $k = 1 ] && want=$want_b; [ $k = 2 ] && want=$want_c
      ip=$(docker exec p1-ueransim ip -4 -o addr show uesimtun$k 2>/dev/null | awk '{print $4}' | cut -d/ -f1)
      docker exec p1-ueransim ping -I uesimtun$k -c 10 -i 0.3 -W 1 $DN >/dev/null 2>&1   # warm-up
      pr=$(docker exec p1-ueransim ping -I uesimtun$k -c 10 -i 0.3 -W 1 $DN 2>/dev/null | grep -oE '[0-9]+ received' | cut -d' ' -f1)
      r1=$(rxb p1-upf); r2=$(rxb p1-upf2); r3=$(rxb p1-upf3)
      loss=$(udp_loss "$ip" $port)
      d1=$(( $(rxb p1-upf) - r1 )); d2=$(( $(rxb p1-upf2) - r2 )); d3=$(( $(rxb p1-upf3) - r3 ))
      declare -A d=([p1-upf]=$d1 [p1-upf2]=$d2 [p1-upf3]=$d3)
      place=ok
      for u in p1-upf p1-upf2 p1-upf3; do
        if [ $u = $want ]; then [ ${d[$u]} -gt 30000000 ] || place=BAD; else [ ${d[$u]} -lt 5000000 ] || place=BAD; fi
      done
      msg+="$name=$ip ping ${pr:-0}/10 loss ${loss:-n/a}% rx MB U1/U2/U3 $((d1/1000000))/$((d2/1000000))/$((d3/1000000)) ($want) $place | "
      [[ "$ip" == $pool.* ]] && [ "${pr:-0}" -ge 9 ] && [ "$place" = ok ] && [ -n "$loss" ] \
        && python3 -c "import sys; sys.exit(0 if float('$loss')<1 else 1)" || ok=0
    done
    docker exec p1-dn pkill iperf3 >/dev/null 2>&1
    log "$1 UE check try $try: $msg-> $([ $ok = 1 ] && echo PASS || echo FAIL)"
    [ $ok = 1 ] && return 0
  done
  return 1
}

if [ -n "${E3_CHECK:-}" ]; then switch_topo "$E3_CHECK"; ue_check "$E3_CHECK"; exit $?; fi

run() {  # $1 = config
  preflight || { STATUS+=("$1: SKIPPED (preflight)"); return 1; }
  log "RUN $1"
  if uv run python -m greenp1.sweep "$1"; then STATUS+=("$1: OK"); else STATUS+=("$1: FAILED rc=$?"); fi
}

segment() {  # $1 = shared | dedicated, $2 = segment no.
  log "---- segment $2: $1 ----"
  switch_topo "$1"
  if ue_check "$1"; then
    sleep 120
    run "configs/e3_$1_idle.yaml"
    run "configs/e3_$1.yaml"
  else
    STATUS+=("segment $2 ($1): SKIPPED (UE/placement check failed)")
  fi
}

log "=== E3 chain start (A-B-B-A: shared dedicated dedicated shared) ==="
preflight || log "WARNING: initial preflight failed; each stage re-checks"
TOPO=3upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
TOPO=2upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
log "5GC stack down"; sleep 60
bash scripts/dc.sh up -d >/dev/null 2>&1; sleep 25
n=0; for topo in shared dedicated dedicated shared; do n=$((n+1)); segment "$topo" "$n"; done

log "analyze"
uv run python -m greenp1.analyze || STATUS+=("analyze: FAILED")
docker exec p1-ueransim pkill -f nr-ue >/dev/null 2>&1
TOPO=3upf bash scripts/dc.sh --profile extra down >/dev/null 2>&1
log "=== E3 chain done ==="
printf '  %s\n' "${STATUS[@]}"
{
  echo; echo "## $(date +%F) — E3 chain (scripts/e3_run.sh, A-B-B-A: shared dedicated dedicated shared)"
  printf -- '- %s\n' "${STATUS[@]}"
  echo "- Full log: results/summary/$(basename "${LOGFILE:-e3.log}")"
} > /tmp/greenp1_e3_status.md
python3 - <<'EOF'
p = "results/summary/notes.md"; s = open(p).read(); add = open("/tmp/greenp1_e3_status.md").read()
m = "<!-- analyze:begin"
i = s.find(m)
s = (s[:i].rstrip("\n") + "\n" + add + "\n" + s[i:]) if i >= 0 else s + add
open(p, "w").write(s)
EOF
