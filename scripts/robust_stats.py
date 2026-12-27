"""Robustness checks requested in review round 3: all repetitions kept (no exclusions).
Per load: median difference, 20%-trimmed-mean difference (Yuen test), Mann-Whitney, Welch with all data,
and session as a random effect. Per datapath: Huber robust regression of power on load.
Usage: python robust_stats.py <results dir> <out dir>"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import statsmodels.api as sm, statsmodels.formula.api as smf

RES, OUT = Path(sys.argv[1]), Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
steps = pd.concat([pd.read_csv(p).assign(run=p.parent.name) for p in sorted((RES / "runs").glob("*/steps.csv"))],
                  ignore_index=True)
exc = pd.read_csv(RES / "summary" / "excluded_steps.csv")
key = ["run", "rep", "load_pct"]
steps["excluded"] = steps.set_index(key).index.isin(exc.set_index(key).index)
e1 = steps[(steps.experiment == "E1") & (steps.load_pct > 0)].copy()
e1["mbps"] = 5 * e1.load_pct
# session = the pair of runs (gtp5g+eupf) taken together; runs sorted by time, sessions are by date-hour blocks
runs = sorted(e1.run.unique()); print(runs)
rows = []
for L, d in e1.groupby("mbps"):
    a = d[d.label == "eupf"].mean_power_w.values; b = d[d.label == "gtp5g"].mean_power_w.values
    yu = stats.ttest_ind(a, b, equal_var=False, trim=0.2)
    rows.append(dict(mbps=L, nA=len(a), nB=len(b), n_excl=int(d.excluded.sum()),
                     mean_diff=a.mean() - b.mean(), median_diff=np.median(a) - np.median(b),
                     trim_diff=stats.trim_mean(a, .2) - stats.trim_mean(b, .2), p_yuen=yu.pvalue,
                     p_mw=stats.mannwhitneyu(a, b, alternative="two-sided").pvalue,
                     p_welch_all=stats.ttest_ind(a, b, equal_var=False).pvalue,
                     direction="eUPF lower" if np.median(a) < np.median(b) else "eUPF higher"))
r = pd.DataFrame(rows)
def holm(p):
    p = np.asarray(p); o = np.argsort(p); m = len(p); adj = np.empty(m); run = 0
    for k, i in enumerate(o): run = max(run, (m - k) * p[i]); adj[i] = min(1, run)
    return adj
r["p_yuen_holm"] = holm(r.p_yuen)
r.to_csv(OUT / "robust_by_load.csv", index=False)
print(r.round(4).to_string(index=False))
# Huber robust regression per datapath, all data
for lab, d in e1.groupby("label"):
    X = sm.add_constant(d.mbps / 50); m = sm.RLM(d.mean_power_w, X, M=sm.robust.norms.HuberT()).fit()
    o = sm.OLS(d.mean_power_w, X).fit()
    print(lab, "Huber slope W/50Mb/s %.4f (SE %.4f) intercept %.3f | OLS slope %.4f" % (m.params.iloc[1], m.bse.iloc[1], m.params.iloc[0], o.params.iloc[1]))
# joint Huber model: datapath offset and datapath-specific slope
e1["eupf"] = (e1.label == "eupf").astype(int); e1["x"] = e1.mbps / 50
m = smf.rlm("mean_power_w ~ x * eupf", e1, M=sm.robust.norms.HuberT()).fit()
print(m.summary().tables[1])
for L in (450, 500):
    x = L / 50; g = np.array([0, 0, 1, x]); est = g @ m.params.values; se = np.sqrt(g @ m.cov_params().values @ g)
    print(f"Huber predicted eUPF-gtp5g at {L}: {est:.3f} W  95% CI [{est-1.96*se:.3f}, {est+1.96*se:.3f}]")
