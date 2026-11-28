#!/usr/bin/env bash
# One-time setup for the Paper A test project. Run from the project root:
#   bash scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1. System tools (needs sudo) =="
sudo apt-get update -qq
sudo apt-get install -y iperf3 stress-ng linux-tools-common "linux-tools-$(uname -r)" lm-sensors jq || \
  echo "WARN: some packages failed (linux-tools for kernel $(uname -r) may not exist yet) - turbostat/cpupower optional"

echo "== 2. RAPL read access =="
# RAPL energy counters are root-only by default (side-channel mitigation, CVE-2020-8694).
# On a personal lab laptop we make them world-readable at every boot. Remove the file below to revert.
sudo tee /etc/tmpfiles.d/rapl-read.conf >/dev/null <<'EOF'
z /sys/class/powercap/intel-rapl:0/energy_uj 0444 - - -
z /sys/class/powercap/intel-rapl:0:0/energy_uj 0444 - - -
z /sys/class/powercap/intel-rapl:0:1/energy_uj 0444 - - -
EOF
sudo systemd-tmpfiles --create /etc/tmpfiles.d/rapl-read.conf || true
cat /sys/class/powercap/intel-rapl:0/energy_uj >/dev/null && echo "RAPL readable: OK"

echo "== 3. Python env (uv) =="
if [ ! -f pyproject.toml ]; then
  echo "pyproject.toml missing" && exit 1
fi
uv python pin 3.12
uv add numpy pandas scipy matplotlib pyyaml jupyter ipykernel
uv add --dev ruff pytest nbstripout
uv run python -m ipykernel install --user --name greenp1 --display-name "Python (Green-5GC P1)"

echo "== 4. Testbed copy of free5gc-compose (original untouched) =="
if [ -d "$HOME/free5gc-compose" ] && [ ! -d testbed/free5gc-compose ]; then
  mkdir -p testbed
  rsync -a --exclude '.git' "$HOME/free5gc-compose/" testbed/free5gc-compose/
  echo "COMPOSE_PROJECT_NAME=greenp1" > testbed/free5gc-compose/.env.greenp1
  echo "Copied -> testbed/free5gc-compose (use: docker compose -p greenp1 ...)"
fi

echo "== 5. Git =="
if [ ! -d .git ]; then
  cat > .gitignore <<'EOF'
.venv/
.idea/
__pycache__/
results/runs/
data/
testbed/free5gc-compose/
*.png
EOF
  git init -q && uv run nbstripout --install && git add -A && git commit -qm "Paper A test project scaffold"
fi

echo
echo "Setup done. Next: bash scripts/preflight.sh"
