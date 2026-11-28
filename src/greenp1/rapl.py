"""Intel RAPL package-energy sampler (Linux powercap) with counter-wraparound handling."""
from __future__ import annotations

import glob
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


def _read_int(p: Path) -> int:
    return int(p.read_text().strip())


def pkg_temp_c() -> float | None:
    """Package temperature from the x86_pkg_temp thermal zone, if present."""
    for tz in glob.glob("/sys/class/thermal/thermal_zone*"):
        try:
            if Path(tz, "type").read_text().strip() == "x86_pkg_temp":
                return _read_int(Path(tz, "temp")) / 1000.0
        except OSError:
            continue
    return None


def core_freq_mhz(core: int) -> float | None:
    p = Path(f"/sys/devices/system/cpu/cpu{core}/cpufreq/scaling_cur_freq")
    try:
        return _read_int(p) / 1000.0
    except OSError:
        return None


class RaplCounter:
    def __init__(self, domain: str = "/sys/class/powercap/intel-rapl:0"):
        self.dir = Path(domain)
        self.energy_file = self.dir / "energy_uj"
        self.max_uj = _read_int(self.dir / "max_energy_range_uj")
        self.name = (self.dir / "name").read_text().strip()
        _read_int(self.energy_file)  # fail early if not readable

    def read_uj(self) -> int:
        return _read_int(self.energy_file)

    def delta_uj(self, prev: int, cur: int) -> int:
        return cur - prev if cur >= prev else cur + self.max_uj - prev


@dataclass
class Sample:
    t: float          # seconds since sampler start
    energy_j: float   # energy in this interval
    power_w: float    # mean power in this interval
    pkg_temp_c: float | None
    freqs: dict[int, float | None] = field(default_factory=dict)


class RaplSampler:
    """Background thread sampling RAPL at a fixed rate. Call start(), then stop() -> list[Sample]."""

    def __init__(self, counter: RaplCounter, hz: float = 1.0, monitor_cores: list[int] | None = None):
        self.c = counter
        self.period = 1.0 / hz
        self.cores = monitor_cores or []
        self._stop = threading.Event()
        self._samples: list[Sample] = []
        self._thr = threading.Thread(target=self._run, daemon=True)
        self.t0 = 0.0

    def _run(self) -> None:
        prev_e = self.c.read_uj()
        prev_t = time.monotonic()
        self.t0 = prev_t
        nxt = prev_t + self.period
        while not self._stop.is_set():
            time.sleep(max(0.0, nxt - time.monotonic()))
            nxt += self.period
            cur_e, cur_t = self.c.read_uj(), time.monotonic()
            dj = self.c.delta_uj(prev_e, cur_e) / 1e6
            dt = cur_t - prev_t
            self._samples.append(Sample(
                t=cur_t - self.t0, energy_j=dj, power_w=dj / dt if dt > 0 else 0.0,
                pkg_temp_c=pkg_temp_c(), freqs={k: core_freq_mhz(k) for k in self.cores},
            ))
            prev_e, prev_t = cur_e, cur_t

    def start(self) -> "RaplSampler":
        self._thr.start()
        return self

    def stop(self) -> list[Sample]:
        self._stop.set()
        self._thr.join()
        return self._samples


if __name__ == "__main__":  # quick self-test: uv run python -m greenp1.rapl
    s = RaplSampler(RaplCounter(), hz=1).start()
    time.sleep(5.2)
    for x in s.stop():
        print(f"t={x.t:5.1f}s  P={x.power_w:6.2f} W  temp={x.pkg_temp_c}")
