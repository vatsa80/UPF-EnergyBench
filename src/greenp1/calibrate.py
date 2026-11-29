"""CAL: find the max UDP rate with <1% loss through the UPF (sets max_rate_mbps for E0b/E1).

Usage:  uv run python -m greenp1.calibrate configs/e1_gtp5g.yaml [--rates 200,300,...] [--reps 1] [--secs 15]

Uses the tunnel flow (container, bind_iface, server_ip, server_port, server_container, udp_len) of the first flow
in the given config. For each rate it records receiver throughput, loss, and per-CPU busy % (from /proc/stat,
includes softirq) of monitor_cores and generator_cores, so the bottleneck (UPF datapath vs UERANSIM generator)
is visible. Writes results/calibration/<stamp>_CAL_<label>/cal.csv + raw iperf3 JSON. Never touches results/runs.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import shutil
import subprocess
import time
from pathlib import Path

import yaml

from greenp1.rapl import pkg_temp_c
from greenp1.sweep import ROOT, env_info, iface_ip, parse_iperf


def cpu_times() -> dict[int, tuple[int, int, int]]:
    """cpu -> (busy, idle, softirq) jiffies."""
    out = {}
    for ln in Path("/proc/stat").read_text().splitlines():
        if ln.startswith("cpu") and ln[3].isdigit():
            f = ln.split()
            v = list(map(int, f[1:9]))  # user nice system idle iowait irq softirq steal
            idle = v[3] + v[4]
            out[int(f[0][3:])] = (sum(v) - idle, idle, v[6])
    return out


def parse_cores(s) -> list[int]:
    if isinstance(s, list):
        return [int(x) for x in s]
    cores: list[int] = []
    for part in str(s).split(","):
        a, _, b = part.partition("-")
        cores += list(range(int(a), int(b or a) + 1))
    return cores


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--rates", default="100,200,300,400,500,600,700,800")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--secs", type=int, default=15)
    ap.add_argument("--warm", type=int, default=2, help="iperf3 -O omit seconds")
    a = ap.parse_args()

    cfg = yaml.safe_load(Path(a.config).read_text())
    f = cfg["flows"][0]
    cores = sorted(set(parse_cores(cfg.get("monitor_cores", [])) + parse_cores(cfg.get("generator_cores", ""))))
    out = ROOT / "results" / "calibration" / f"{dt.datetime.now():%Y%m%d-%H%M%S}_CAL_{cfg['label']}"
    (out / "iperf").mkdir(parents=True)
    shutil.copy(a.config, out / "config.yaml")
    (out / "env.json").write_text(json.dumps({**env_info(), "args": vars(a)}, indent=2))

    if f.get("server_container"):
        subprocess.run(["docker", "exec", "-d", f["server_container"], "iperf3", "-s", "-p", str(f["server_port"])],
                       check=True)
        time.sleep(1)
    bind = iface_ip(f["container"], f["bind_iface"])

    with open(out / "cal.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["rate_mbps", "rep", "achieved_mbps", "loss_pct", "pkg_temp_c"]
                   + [f"busy_c{c}" for c in cores] + [f"softirq_c{c}" for c in cores])
        for rate in [float(x) for x in a.rates.split(",")]:
            for rep in range(1, a.reps + 1):
                cmd = ["docker", "exec", f["container"], "iperf3", "-u", "-b", f"{rate}M",
                       "-l", str(cfg.get("udp_len", 1372)), "-t", str(a.secs), "-O", str(a.warm),
                       "-p", str(f["server_port"]), "-J", "--connect-timeout", "5000",
                       "-c", f["server_ip"], "-B", bind]
                t0 = cpu_times()
                try:
                    r = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=a.secs + a.warm + 30)
                except subprocess.TimeoutExpired as e:
                    r = subprocess.CompletedProcess(cmd, -1, stdout=e.stdout or "", stderr="timeout")
                t1 = cpu_times()
                (out / "iperf" / f"r{int(rate)}_rep{rep}.json").write_text(r.stdout)
                try:
                    mbps, loss = parse_iperf(json.loads(r.stdout))
                except json.JSONDecodeError:
                    mbps, loss = float("nan"), float("nan")
                busy, sirq = [], []
                for c in cores:
                    db, di, ds = (t1[c][i] - t0[c][i] for i in range(3))
                    tot = db + di or 1
                    busy.append(round(100 * db / tot, 1))
                    sirq.append(round(100 * ds / tot, 1))
                w.writerow([rate, rep, round(mbps, 2), round(loss, 3), pkg_temp_c()] + busy + sirq)
                fh.flush()
                print(f"rate {rate:6.0f}  rep {rep}  recv {mbps:7.1f} Mb/s  loss {loss:6.2f}%  "
                      + " ".join(f"c{c}:{b:.0f}%" for c, b in zip(cores, busy)), flush=True)
                time.sleep(3)
    print(f"-> {out}")


if __name__ == "__main__":
    main()
