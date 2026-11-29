# Green-5GC Paper A — test project (instructions for Claude Code)

This folder holds the measurement work for **Paper A**:
"Energy Efficiency of eBPF/XDP vs Kernel-Module UPF Datapaths in a Containerised 5G Core".
The paper itself is drafted separately; this project only produces measured data and figures.

## Research questions
- RQ1: energy per bit of eUPF (eBPF/XDP) vs free5GC go-upf + gtp5g (kernel module).
- RQ2: same total load on 1 UPF vs split over 2 UPFs — is there a measured break-even?
- RQ3: 3 slices (eMBB/URLLC/mMTC) on 3 dedicated UPFs vs 1 shared UPF — sharing gain.

## Machine
Lenovo IdeaPad Slim 3 15IRH10 (Intel), Ubuntu 26.04, kernel 7.0. Existing lab folders in $HOME:
`free5gc-compose`, `gtp5g`, `eupf`, `go`. Do NOT modify `~/free5gc-compose` — copy configs into
`testbed/` here and run compose with project name `greenp1`.

## Rules
1. Python env is managed with **uv** (`uv add`, `uv run`), never pip.
2. Energy = Intel RAPL package domain (`/sys/class/powercap/intel-rapl:0`). Never report per-container
   attribution as a result.
3. Before any measured run: `bash scripts/preflight.sh` must pass (governor=performance, turbo off,
   on mains power, RAPL readable, no other heavy processes).
4. Every run is driven by a YAML file in `configs/`; copy `experiment.example.yaml`, never edit results by hand.
5. Do not delete or overwrite files in `results/`; each run writes a new timestamped folder.
6. If the CPU throttles (see `pkg_temp_c` / freq columns), flag those steps — do not silently drop them.

## Experiments (run in this order)
| ID | Config file | What |
|----|-------------|------|
| E0a | `configs/e0_idle.yaml` | host idle, 5GC stopped (mode: idle) |
| E0b | `configs/e0_generator.yaml` | iperf3 over loopback at the E1 rates (mode: loopback) |
| CAL | — | find max UDP rate with <1% loss through gtp5g UPF; set `max_rate_mbps` |
| E1-gtp5g | `configs/e1_gtp5g.yaml` | 5GC idle 10 min (mode: idle), then sweep 10–100% |
| E1-eupf | `configs/e1_eupf.yaml` | same with eUPF |
| E2 | `configs/e2_*.yaml` | 1 UPF vs 2 UPFs, same total load (needs 2nd UPF + 2 UEs/DNNs in SMF config) |
| E3 | `configs/e3_*.yaml` | 3 S-NSSAIs: dedicated vs shared UPF (needs slice config in SMF/UERANSIM) |

## Commands
```bash
bash scripts/setup.sh            # once
bash scripts/preflight.sh        # before every session
bash scripts/dc.sh up -d         # testbed compose (project greenp1, containers p1-*); folder name breaks plain compose
TOPO=2upf bash scripts/dc.sh up -d   # E2: adds 2nd UPF p1-upf2 (SST2 -> UPF2); UPF=eupf switches datapath
TOPO=3upf bash scripts/dc.sh up -d   # E3 'dedicated': UPF per slice (p1-upf2 SST2, p1-upf3 SST3); base compose = 'shared'
uv run python -m greenp1.sweep configs/e1_gtp5g.yaml
uv run python -m greenp1.analyze  # builds tables + figures from all runs
```

## Output contract (the paper is filled from these files — keep names stable)
See `results/README.md`.

## Open setup tasks (do these first, in order)
1. `bash scripts/setup.sh`, then `bash scripts/preflight.sh --fix` until it passes. Then quick check:
   `uv run python -m greenp1.rapl` (prints 5 power samples).
2. Bring up free5GC from `testbed/free5gc-compose` with the gtp5g UPF; register one UE; ping through `uesimtun0`.
3. iperf3 server placement: UE traffic leaves the UPF on N6. Either run `iperf3 -s` in a small DN container on
   the N6 network (preferred; set `server_container`), or on the host pinned to the generator cores
   (`taskset -c 6-11 iperf3 -s -p 5201 -D`) and use the compose network gateway IP. Set `server_ip` in configs.
   Install iperf3 inside the ueransim container if missing.
4. Pin the UPF container to `monitor_cores` (compose `cpuset`) and keep generators on `generator_cores`.
5. Calibrate: raise the rate until loss > 1% on gtp5g; set `max_rate_mbps` in all E0b/E1 configs to that value.
6. eUPF: run it with the same free5GC SMF (PFCP); record the XDP attach mode (native or generic) in notes.
7. E2 needs a second UPF and two UEs (two DNNs or UPF selection in the SMF config); labels `1upf` and `2upf`.
   E3 needs three S-NSSAIs in SMF/AMF/UERANSIM configs; labels `dedicated` and `shared`; use
   `load_steps_pct` as traffic-mix levels and `share` per flow for the eMBB/URLLC/mMTC split.
Record every config change in `results/summary/notes.md` or the run's folder — the paper's method section needs it.
