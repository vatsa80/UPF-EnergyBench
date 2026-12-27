"""Extra statistics requested in review: effect sizes, Holm correction, exclusion sensitivity, and the
150-200 Mb/s dip (generator baseline, CPU frequency and temperature).

Usage: python scripts/review_stats.py <results dir containing runs/ and summary/excluded_steps.csv> <out dir>
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RES, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
steps = pd.concat([pd.read_csv(p).assign(run=p.parent.name) for p in sorted((RES / "runs").glob("*/steps.csv"))],
                  ignore_index=True)
exc = pd.read_csv(RES / "summary" / "excluded_steps.csv")
key = ["run", "rep", "load_pct"]
steps["excluded"] = steps.set_index(key).index.isin(exc.set_index(key).index)
print("excluded rows matched:", int(steps.excluded.sum()))
steps = steps[steps.load_pct > 0]
gen = steps[steps.experiment == "E0b"].groupby("load_pct").mean_power_w.mean()
steps["epb_net"] = (steps.mean_power_w - steps.load_pct.map(gen)) * steps.measure_s / steps.delivered_mbit


def welch(a, b):
    t = stats.ttest_ind(a, b, equal_var=False)
    return a.mean() - b.mean(), float(t.pvalue)


def hedges_g(a, b):
    na, nb = len(a), len(b)
    sp = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    d = (a.mean() - b.mean()) / sp
    return d * (1 - 3 / (4 * (na + nb) - 9))


def holm(p):
    p = np.asarray(p)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0
    for k, i in enumerate(order):
        run = max(run, (m - k) * p[i])
        adj[i] = min(1, run)
    return adj


def compare(exp, A, B, col, total_mbps, use_exc=True):
    d = steps[steps.experiment == exp]
    if use_exc:
        d = d[~d.excluded]
    rows = []
    for L in sorted(d.load_pct.unique()):
        a = d[(d.label == A) & (d.load_pct == L)][col]
        b = d[(d.label == B) & (d.load_pct == L)][col]
        diff, p = welch(a, b)
        rows.append(dict(exp=exp, metric=col, mbps=total_mbps * L / 100, nA=len(a), nB=len(b),
                         diff=diff, pct=100 * diff / b.mean(), p=p, g=hedges_g(a, b)))
    r = pd.DataFrame(rows)
    r["p_holm"] = holm(r.p)
    return r


out = []
labels = steps.groupby("experiment").label.unique()
print(labels.to_dict())
out.append(compare("E1", "eupf", "gtp5g", "mean_power_w", 500))
out.append(compare("E1", "eupf", "gtp5g", "epb_net", 500))
out.append(compare("E1", "eupf", "gtp5g", "mean_power_w", 500, use_exc=False).assign(metric="mean_power_w_noexcl"))
e2l = list(labels["E2"]); e3l = list(labels["E3"])
out.append(compare("E2", [x for x in e2l if "2" in x][0], [x for x in e2l if "1" in x][0], "mean_power_w", 500))
out.append(compare("E3", [x for x in e3l if "ded" in x][0], [x for x in e3l if "sha" in x][0], "mean_power_w", 450))
res = pd.concat(out, ignore_index=True)
res.to_csv(OUT / "review_stats.csv", index=False)
pd.set_option("display.width", 200)
print(res.round(4).to_string())

# dip: generator-only baseline and E1 means per load
e0b = steps[steps.experiment == "E0b"].groupby("load_pct")[["mean_power_w", "max_temp_c", "min_freq_mhz"]].mean()
e1m = steps[(steps.experiment == "E1") & ~steps.excluded].groupby(["label", "load_pct"])[
    ["mean_power_w", "max_temp_c", "min_freq_mhz", "achieved_mbps", "loss_pct"]].mean()
print("\nE0b by load\n", e0b.round(2).to_string())
print("\nE1 by load\n", e1m.round(2).to_string())
e2m = steps[steps.experiment == "E2"].groupby(["label", "load_pct"])[["mean_power_w", "min_freq_mhz", "max_temp_c"]].mean()
print("\nE2 by load\n", e2m.round(2).to_string())
e0b.to_csv(OUT / "e0b_by_load.csv")

# per-second samples (one session per datapath): mean frequency of generator cores and package temperature
for s in sorted((RES / "runs").glob("*/samples.csv")):
    x = pd.read_csv(s)
    x = x[x.phase == "measure"]
    fc = [c for c in x.columns if c.startswith("freq_mhz_")]
    gcols = [c for c in fc if c.split("_c")[-1] in {"6", "7", "8", "9", "10", "11"}]
    ucols = [c for c in fc if c.split("_c")[-1] in {"2", "3"}]
    t = x.groupby("load_pct").agg(power=("power_w", "mean"), temp=("pkg_temp_c", "mean"))
    t["gen_core_mhz"] = x.groupby("load_pct")[gcols].mean().mean(axis=1)
    t["upf_core_mhz"] = x.groupby("load_pct")[ucols].mean().mean(axis=1)
    print("\n", s.parent.name, "\n", t.round(1).to_string())
    t.to_csv(OUT / f"samples_{s.parent.name}.csv")
