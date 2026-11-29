#!/usr/bin/env bash
# Checks the laptop is in a fit state for energy measurement. Run before every session.
#   bash scripts/preflight.sh            # check only
#   bash scripts/preflight.sh --fix      # also set governor=performance and disable turbo (sudo)
set -uo pipefail
FIX="${1:-}"
fail=0
ok()   { echo "  [OK]   $*"; }
bad()  { echo "  [FAIL] $*"; fail=1; }
warn() { echo "  [WARN] $*"; }

echo "== CPU =="
echo "  $(lscpu | grep 'Model name' | sed 's/ \+/ /g')"
echo "  cores: $(nproc)   RAM: $(free -h | awk '/Mem:/{print $2}')   kernel: $(uname -r)"

echo "== RAPL =="
R=/sys/class/powercap/intel-rapl:0
if [ -r "$R/energy_uj" ]; then
  e1=$(cat $R/energy_uj); sleep 1; e2=$(cat $R/energy_uj)
  ok "package energy readable ($(cat $R/name)); ~$(( (e2-e1)/1000000 )) W now"
else bad "RAPL not readable - run scripts/setup.sh"; fi

echo "== Power source =="
if grep -qs 1 /sys/class/power_supply/A*/online; then ok "on mains"; else bad "on battery - plug in"; fi

echo "== Governor / turbo =="
if [ "$FIX" = "--fix" ]; then
  echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor >/dev/null
  [ -f /sys/devices/system/cpu/intel_pstate/no_turbo ] && echo 1 | sudo tee /sys/devices/system/cpu/intel_pstate/no_turbo >/dev/null
fi
gov=$(sort -u /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | tr '\n' ' ')
[ "$gov" = "performance " ] && ok "governor: performance" || bad "governor: $gov (use --fix)"
if [ -f /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
  [ "$(cat /sys/devices/system/cpu/intel_pstate/no_turbo)" = 1 ] && ok "turbo disabled" || bad "turbo enabled (use --fix)"
fi

echo "== Background load =="
load=$(awk '{print $1}' /proc/loadavg)
awk "BEGIN{exit !($load < 1.0)}" && ok "loadavg $load" || warn "loadavg $load - close browser/IDE indexing"

# Background jobs on systemd timers spoiled 3 E1 steps on 2026-11-28/29 (apt-daily at 23:38, unattended-upgrade at 06:32).
# Stop these timers for the measurement session (--fix does it; they come back at reboot, or `sudo systemctl start ...`).
TIMERS="apt-daily.timer apt-daily-upgrade.timer fwupd-refresh.timer man-db.timer update-notifier-download.timer"
[ "$FIX" = "--fix" ] && sudo systemctl stop $TIMERS 2>/dev/null
active=$(for t in $TIMERS; do systemctl is-active --quiet "$t" 2>/dev/null && printf '%s ' "$t"; done)
[ -z "$active" ] && ok "update/maintenance timers stopped" || bad "timers active: $active(use --fix, or: sudo systemctl stop $active)"
# snapd auto-refreshes snaps every ~6 h (one hit the gtp5g 30% step at 07:09 on 2026-11-29). --fix holds refreshes for 12 h.
[ "$FIX" = "--fix" ] && command -v snap >/dev/null && sudo snap refresh --hold=12h >/dev/null
if command -v snap >/dev/null; then
  snap refresh --time 2>/dev/null | grep -q '^hold:' && ok "snap auto-refresh held ($(snap refresh --time 2>/dev/null | grep '^hold:' | cut -d' ' -f2-))" \
    || bad "snap auto-refresh not held (use --fix, or: sudo snap refresh --hold=12h)"
fi
# (unattended-upgrade-shutdown --wait-for-signal is an always-on idle helper, not an upgrade: ignored)
busy=$( { pgrep -l -x 'apt|apt-get|dpkg|packagekitd|fwupdmgr|mandb'; pgrep -fa '/usr/bin/unattended-upgrade( |$)' | awk '{print $1, "unattended-upgrade"}'; } | awk '{print $2}' | sort -u | tr '\n' ' ')
[ -z "$busy" ] && ok "no package-manager jobs running" || bad "package-manager jobs running: $busy"

echo "== Tools =="
for t in docker iperf3 uv; do command -v $t >/dev/null && ok "$t" || bad "$t missing"; done
command -v turbostat >/dev/null && ok "turbostat" || warn "turbostat missing (optional)"

echo "== 5GC pieces =="
lsmod | grep -q gtp5g && ok "gtp5g module loaded" || warn "gtp5g not loaded (needed for E1-gtp5g)"
[ -d "$HOME/eupf" ] && ok "eupf folder present" || warn "no ~/eupf"
docker ps --format '{{.Names}}' | grep -qx p1-ueransim && {
  docker exec p1-ueransim sh -c 'command -v iperf3' >/dev/null && ok "iperf3 inside p1-ueransim" || warn "iperf3 missing inside p1-ueransim container"
} || warn "p1-ueransim container not running (fine for E0)"
# The CAS project's stack (~/free5gc-compose, compose project 'free5gc-compose') must not run during measurements.
other=$(docker ps --filter label=com.docker.compose.project=free5gc-compose --format '{{.Names}}' | tr '\n' ' ')
[ -z "$other" ] && ok "original free5gc-compose stack not running" || bad "original free5gc-compose stack running: $other(stop it: cd ~/free5gc-compose && docker compose stop)"

echo
[ $fail = 0 ] && echo "PREFLIGHT PASSED" || { echo "PREFLIGHT FAILED"; exit 1; }
