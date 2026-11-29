"""Load sweep with RAPL energy sampling.

Usage:  uv run python -m greenp1.sweep configs/<file>.yaml

Modes (config key `mode`):
  idle      - sample package power for `idle_s` seconds, no traffic (E0a host idle, or 5GC idle)
  loopback  - iperf3 client+server on the host over 127.0.0.1, pinned to generator cores (E0b baseline)
  tunnel    - iperf3 clients inside UE container(s) through the GTP-U tunnel(s) (E1/E2/E3)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

from greenp1.rapl import RaplCounter, RaplSampler

ROOT = Path(__file__).resolve().parents[2]


def sh(cmd: list[str], check: bool = True) -> str:
    return subprocess.run(cmd, check=check, capture_output=True, text=True).stdout.strip()


def env_info() -> dict:
    def rd(p: str) -> str:
        try:
            return Path(p).read_text().strip()
        except OSError:
            return "n/a"
    model = next((ln.split(":", 1)[1].strip() for ln in rd("/proc/cpuinfo").splitlines()
                  if ln.startswith("model name")), "n/a")
    return {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "kernel": platform.release(), "cpu": model,
        "governor": rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
        "no_turbo": rd("/sys/devices/system/cpu/intel_pstate/no_turbo"),
        "iperf3": sh(["iperf3", "--version"], check=False).splitlines()[0] if shutil.which("iperf3") else "n/a",
        "python": sys.version.split()[0],
    }


def iface_ip(container: str, iface: str) -> str:
    out = sh(["docker", "exec", container, "ip", "-4", "-o", "addr", "show", iface])
    return out.split()[3].split("/")[0]


def parse_iperf(js: dict) -> tuple[float, float]:
    """Return (achieved Mbit/s at receiver, loss %) from iperf3 UDP client JSON."""
    end = js.get("end", {})
    recv = end.get("sum_received") or end.get("sum") or {}
    summ = end.get("sum") or {}
    mbps = recv.get("bits_per_second", 0.0) / 1e6
    loss = summ.get("lost_percent", recv.get("lost_percent", float("nan")))
    return mbps, loss


class Sweep:
    def __init__(self, cfg_path: str):
        self.cfg_path = Path(cfg_path)
        self.cfg = yaml.safe_load(self.cfg_path.read_text())
        c = self.cfg
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.out = ROOT / "results" / "runs" / f"{stamp}_{c['experiment']}_{c['label']}"
        (self.out / "iperf").mkdir(parents=True)
        shutil.copy(self.cfg_path, self.out / "config.yaml")
        (self.out / "env.json").write_text(json.dumps(env_info(), indent=2))
        self.counter = RaplCounter(c.get("rapl_domain", "/sys/class/powercap/intel-rapl:0"))
        self.cores = c.get("monitor_cores", [])
        self.samples_f = open(self.out / "samples.csv", "w", newline="")
        self.sw = csv.writer(self.samples_f)
        self.sw.writerow(["rep", "load_pct", "t", "phase", "energy_j", "power_w", "pkg_temp_c"]
                         + [f"freq_mhz_c{k}" for k in self.cores])
        self.steps_f = open(self.out / "steps.csv", "w", newline="")
        self.stw = csv.writer(self.steps_f)
        self.stw.writerow(["experiment", "label", "rep", "load_pct", "target_mbps", "achieved_mbps",
                           "loss_pct", "mean_power_w", "energy_j", "measure_s", "delivered_mbit",
                           "max_temp_c", "min_freq_mhz", "throttled"])

    # ---------- traffic ----------
    def _start_servers(self) -> None:
        c = self.cfg
        if c["mode"] == "loopback":
            for f in c["flows"]:
                subprocess.run(["taskset", "-c", c["generator_cores"], "iperf3", "-s", "-D",
                                "-p", str(f["server_port"])], check=True)
        elif c["mode"] == "tunnel":
            for f in c["flows"]:
                if f.get("server_container"):
                    subprocess.run(["docker", "exec", "-d", f["server_container"], "iperf3", "-s",
                                    "-p", str(f["server_port"])], check=True)
                f["_bind_ip"] = iface_ip(f["container"], f["bind_iface"])
        time.sleep(1)

    def _client_cmd(self, f: dict, rate_mbps: float) -> list[str]:
        c = self.cfg
        base = ["iperf3", "-u", "-b", f"{rate_mbps:.3f}M", "-l", str(c.get("udp_len", 1400)),
                "-t", str(c["measure_s"]), "-O", str(c["warmup_s"]), "-p", str(f["server_port"]), "-J",
                "--connect-timeout", "5000"]
        if c["mode"] == "loopback":
            return ["taskset", "-c", c["generator_cores"], *base, "-c", "127.0.0.1"]
        return ["docker", "exec", f["container"], *base, "-c", f["server_ip"], "-B", f["_bind_ip"]]

    # ---------- one measurement step ----------
    def _record(self, rep: int, load: int, samples, warm: float, meas: float) -> dict:
        m = [s for s in samples if warm <= s.t <= warm + meas]
        for s in samples:
            phase = "measure" if warm <= s.t <= warm + meas else "warmup"
            self.sw.writerow([rep, load, f"{s.t:.3f}", phase, f"{s.energy_j:.6f}", f"{s.power_w:.4f}",
                              s.pkg_temp_c] + [s.freqs.get(k) for k in self.cores])
        e = sum(s.energy_j for s in m)
        temps = [s.pkg_temp_c for s in m if s.pkg_temp_c is not None]
        freqs = [v for s in m for v in s.freqs.values() if v is not None]
        max_t = max(temps) if temps else None
        min_f = min(freqs) if freqs else None
        thr = (max_t is not None and max_t >= self.cfg.get("throttle_temp_c", 95)) or \
              (min_f is not None and min_f < self.cfg.get("freq_floor_mhz", 0))
        return {"energy_j": e, "mean_power_w": e / meas if meas else 0.0, "max_temp_c": max_t,
                "min_freq_mhz": min_f, "throttled": thr}

    def run_idle(self) -> None:
        c = self.cfg
        dur = c.get("idle_s", 600)
        for rep in range(1, c.get("repetitions", 1) + 1):
            print(f"[idle] rep {rep}: sampling {dur}s ...", flush=True)
            s = RaplSampler(self.counter, c.get("sample_hz", 1), self.cores).start()
            time.sleep(dur + 0.5)
            r = self._record(rep, 0, s.stop(), 0.0, dur)
            self.stw.writerow([c["experiment"], c["label"], rep, 0, 0, 0, 0, f"{r['mean_power_w']:.4f}",
                               f"{r['energy_j']:.3f}", dur, 0, r["max_temp_c"], r["min_freq_mhz"],
                               r["throttled"]])
            self.steps_f.flush()

    def run_traffic(self) -> None:
        c = self.cfg
        self._start_servers()
        warm, meas = c["warmup_s"], c["measure_s"]
        for rep in range(1, c.get("repetitions", 1) + 1):
            for load in c["load_steps_pct"]:
                total = c["max_rate_mbps"] * load / 100.0
                print(f"[{c['label']}] rep {rep} load {load}% -> {total:.1f} Mbit/s", flush=True)
                s = RaplSampler(self.counter, c.get("sample_hz", 1), self.cores).start()
                procs = [(f, subprocess.Popen(self._client_cmd(f, total * f.get("share", 1.0)),
                                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
                         for f in c["flows"]]
                ach, losses = 0.0, []
                for f, p in procs:
                    out, err = p.communicate()
                    (self.out / "iperf" / f"r{rep}_l{load}_{f['name']}.json").write_text(out or err)
                    try:
                        a, lo = parse_iperf(json.loads(out))
                    except (json.JSONDecodeError, TypeError):
                        print(f"  iperf3 failed for {f['name']}: {err.strip()[:200]}", flush=True)
                        a, lo = 0.0, float("nan")
                    ach += a
                    losses.append(lo)
                r = self._record(rep, load, s.stop(), warm, meas)
                loss = max(losses) if losses else float("nan")
                self.stw.writerow([c["experiment"], c["label"], rep, load, f"{total:.3f}", f"{ach:.3f}",
                                   f"{loss:.3f}", f"{r['mean_power_w']:.4f}", f"{r['energy_j']:.3f}", meas,
                                   f"{ach * meas:.1f}", r["max_temp_c"], r["min_freq_mhz"], r["throttled"]])
                self.steps_f.flush()
                self.samples_f.flush()
                time.sleep(c.get("cooldown_s", 10))

    def run(self) -> None:
        try:
            if self.cfg["mode"] == "idle":
                self.run_idle()
            else:
                self.run_traffic()
        finally:
            self.samples_f.close()
            self.steps_f.close()
            if self.cfg["mode"] == "loopback":
                subprocess.run(["pkill", "-f", "iperf3 -s"], check=False)
        print(f"Done -> {self.out.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m greenp1.sweep configs/<file>.yaml")
    Sweep(sys.argv[1]).run()
