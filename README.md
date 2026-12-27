# UPF-EnergyBench

An open, non-intrusive framework for measuring and comparing the energy efficiency of 5G user plane
functions (UPFs). It treats the UPF as a black box: no changes to the UPF code, only standard traffic
generation (iperf3 through UERANSIM) and the host's Intel RAPL energy counters.

This repository contains everything used for the paper *UPF-EnergyBench: An Open Framework for Measuring
and Comparing the Energy Efficiency of eBPF/XDP and Kernel-Module 5G User Plane Functions*: the measurement
harness, the testbed configuration, the raw data of every run, and the scripts that produce every figure
and table.

## What it measures

| Experiment | Question | Compared |
|---|---|---|
| E0a / E0b | Baselines | host idle; traffic generator only (no 5G core) |
| E1 (RQ1) | Does an eBPF/XDP UPF use less energy per bit than a kernel-module UPF? | free5GC go-upf + gtp5g vs. eUPF (native XDP) |
| E2 (RQ2) | Is there a scale-out break-even point? | same total load on 1 UPF vs. split over 2 UPFs |
| E3 (RQ3) | Do slices save energy by sharing a UPF? | 3 slices (70/20/10 split) on 1 shared UPF vs. 3 dedicated UPFs |

Each experiment is a load sweep (10–100% of the calibrated maximum rate, 6 repetitions per step) with
package power sampled at 1 Hz. Metrics: package power, energy per delivered bit above the generator
baseline, slope and fit of power vs. load, and statistical tests (Welch, Hedges' g, Holm correction,
plus a robustness check that keeps all repetitions).

## Test environment used in the paper

| | |
|---|---|
| CPU | Intel Core i7-13620H (6 P-cores, 4 E-cores), 16 GB RAM |
| OS | Ubuntu 26.04, Linux 7.0 |
| 5G core | free5GC v4.2.3 (free5gc-compose v4.2.3), Docker 29.9.1, Compose v5.6.0 |
| UPF A | go-upf with the gtp5g kernel module v0.10.2 |
| UPF B | eUPF v0.7.1, native XDP |
| RAN / traffic | UERANSIM (gNB + UEs), iperf3, UDP, 1372-byte payload |
| Energy | Intel RAPL package domain (powercap `energy_uj`), 1 Hz |
| CPU control | performance governor, turbo off, CPU pinning (UPFs on cores 0–5, generator on 6–11) |

Results from other hardware will differ in absolute watts; the framework and procedure are the same.

## Repository layout

```
configs/            one YAML file per experiment run (E0–E3, idle and sweep variants) + exclusions.yaml
src/greenp1/        measurement harness: rapl.py (RAPL sampler), sweep.py (load sweep),
                    calibrate.py (max-rate calibration), analyze.py (tables + summary CSVs)
scripts/            setup, preflight checks, compose wrapper, unattended experiment chains,
                    figure scripts and the extra statistics scripts
testbed/            copy of free5gc-compose with the testbed configs (1, 2 and 3 UPFs, eUPF overlay)
results/runs/       raw data of every run (config, environment, 1 Hz samples, per-step summary, iperf3 JSON)
results/calibration/ calibration runs used to set the maximum rate
results/summary/    analysis outputs (CSV tables) and notes.md (change log of the testbed)
results/figures/    all figures (PNG 300 dpi and PDF)
```

`results/README.md` describes every output file and column.

## Quick start

Requirements: Linux on an Intel CPU with RAPL, Docker with Compose, the gtp5g kernel module for UPF A,
and [uv](https://docs.astral.sh/uv/) for Python.

```bash
bash scripts/setup.sh            # once: system tools, RAPL read access, Python env, testbed copy
bash scripts/preflight.sh --fix  # before every session: governor, turbo, mains power, RAPL, idle host
bash scripts/dc.sh up -d         # start free5GC with the gtp5g UPF (project 'greenp1', containers p1-*)
```

Use `scripts/dc.sh` instead of plain `docker compose`; it also selects the UPF and topology:

```bash
UPF=eupf bash scripts/dc.sh up -d && bash scripts/eupf_veth_xdp.sh   # eUPF, native XDP
TOPO=2upf bash scripts/dc.sh up -d                                     # E2: two UPFs
TOPO=3upf bash scripts/dc.sh up -d                                     # E3: one UPF per slice
```

`eupf_veth_xdp.sh` attaches a no-op XDP program to the host side of the eUPF veth pair, which native XDP
on veth links needs; re-run it whenever the eUPF container is recreated.

### Run the experiments

```bash
uv run python -m greenp1.calibrate configs/e1_gtp5g.yaml   # find the max rate with <1% loss
uv run python -m greenp1.sweep configs/e1_gtp5g.yaml       # one sweep (writes results/runs/<stamp>_E1_gtp5g/)
```

The unattended chains run complete experiments with balanced ordering and all checks:

```bash
bash scripts/overnight.sh      # E0a -> E0b -> E1-gtp5g -> E1-eupf
bash scripts/e1_reversed.sh    # E1 in reversed order (order-effect check)
bash scripts/e2_run.sh         # E2: 1upf -> 2upf -> 2upf -> 1upf
bash scripts/e3_run.sh         # E3: shared vs dedicated, balanced order
```

### Reproduce the tables and figures from the included data

```bash
uv run python -m greenp1.analyze                     # results/summary/*.csv
uv run python scripts/make_paper_figures.py          # Figures 4-7
uv run python scripts/make_fig1_framework.py         # Figure 1
uv run python scripts/make_fig_trace.py results/runs/20261129-010404_E1_eupf/samples.csv results/figures/fig2_trace   # Figure 2
uv run python scripts/make_fig_topology.py           # Figure 3
uv run python scripts/review_stats.py results results/summary/review           # effect sizes, Holm, exclusion sensitivity, 150-200 Mb/s step
uv run --with statsmodels python scripts/robust_stats.py results results/summary   # robustness check with all repetitions (Table A6)
```

## Data handling rules

- Raw data in `results/runs/` is never edited; every run writes a new timestamped folder.
- A measurement step is excluded only when there is independent evidence (system journal) that something
  outside the experiment ran during its measure window. The four excluded steps, their reasons and
  evidence are listed in `configs/exclusions.yaml`; the robustness analysis shows the results with them included.
- Steps that reach the thermal limit are flagged, not dropped.

## Citation

If you use UPF-EnergyBench, please cite the paper (details will be added on publication):

```
S. Srivatsan and John Blesswin A, "UPF-EnergyBench: An Open Framework for Measuring and Comparing the
Energy Efficiency of eBPF/XDP and Kernel-Module 5G User Plane Functions," Future Internet (under review), 2026.
```

## License

See `LICENSE`.

## Contact

S. Srivatsan — srivatsansudarsanam@gmail.com
Department of Computing Technologies, SRM Institute of Science and Technology, Kattankulathur, India
