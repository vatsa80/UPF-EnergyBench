"""Paper A figures 2-5 (MDPI, serif, grayscale-safe), built from results/runs with configs/exclusions.yaml applied.

Usage:  uv run python scripts/make_paper_figures.py
Writes results/figures/paper_fig{2,3,4,5}.png (300 dpi) and .pdf (vector), plus results/summary/paper_stats.csv
(per-load differences with Welch 95% CI, the numbers quoted in the paper text).
Offered load is shown in Mb/s: E1/E2 max 500 Mb/s total, E3 max 450 Mb/s total.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from greenp1.analyze import apply_exclusions, load_steps  # noqa: E402

FIG, SUM = ROOT / "results" / "figures", ROOT / "results" / "summary"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "serif",
                     "font.serif": ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"],
                     "font.size": 12, "axes.titlesize": 12.5, "axes.labelsize": 12.5, "legend.fontsize": 11,
                     "xtick.labelsize": 11.5, "ytick.labelsize": 11.5, "axes.linewidth": 0.9,
                     "axes.grid": True, "grid.alpha": 0.3})
C_A, C_B, C_GEN = "#1d6b51", "#1f5aa6", "#888888"   # green / blue as in Figure 1, grey for baselines


def ci95(x: pd.Series) -> float:
    x = x.dropna()
    return float(stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan


def welch(a: pd.Series, b: pd.Series) -> tuple[float, float, float, float]:
    """mean(a)-mean(b), Welch 95% CI low/high, p."""
    va, vb, na, nb = a.var(ddof=1), b.var(ddof=1), len(a), len(b)
    se = np.sqrt(va / na + vb / nb)
    df = se ** 4 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    d = a.mean() - b.mean()
    q = stats.t.ppf(0.975, df)
    return d, d - q * se, d + q * se, float(stats.ttest_ind(a, b, equal_var=False).pvalue)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)


def mean_ci(d: pd.DataFrame, col: str) -> pd.DataFrame:
    return d.groupby("load_pct")[col].agg(m="mean", ci=ci95, n="count").reset_index()


df, _ = apply_exclusions(load_steps())
df = df[df["load_pct"] > 0]
gen = df[df["experiment"] == "E0b"].groupby("load_pct")["mean_power_w"].mean()
rows = []

# ---------------- E1 ----------------
e1 = df[df["experiment"] == "E1"].copy()
e1["mbps"] = e1["target_mbps"]
e1["epb_net"] = (e1["mean_power_w"] - e1["load_pct"].map(gen)) * e1["measure_s"] / e1["delivered_mbit"]
g, e = e1[e1.label == "gtp5g"], e1[e1.label == "eupf"]
x = sorted(e1["load_pct"].unique())
mb = [500 * v / 100 for v in x]
for L in x:
    d, lo, hi, p = welch(e[e.load_pct == L].mean_power_w, g[g.load_pct == L].mean_power_w)
    de, loe, hie, pe = welch(e[e.load_pct == L].epb_net, g[g.load_pct == L].epb_net)
    rows.append(dict(exp="E1", load_pct=L, mbps=500 * L / 100, diff_W=d, ci_lo=lo, ci_hi=hi, p=p,
                     diff_pct=100 * d / g[g.load_pct == L].mean_power_w.mean(),
                     epb_diff_pct=100 * de / g[g.load_pct == L].epb_net.mean(), epb_p=pe))
s1 = pd.DataFrame(rows)

fig, ax = plt.subplots(figsize=(6.2, 4.4))
for lab, d_, c, mk, ls in [("gtp5g (kernel module)", g, C_A, "s", "--"), ("eUPF (eBPF/XDP, native)", e, C_B, "o", "-")]:
    m = mean_ci(d_, "mean_power_w")
    ax.errorbar(m.load_pct * 5, m.m, yerr=m.ci, fmt=mk + ls, color=c, mfc="white" if mk == "s" else c,
                capsize=3.5, lw=2.0, ms=6.5, label=lab)
ax.plot([v * 5 for v in gen.index], gen.values, ":", color=C_GEN, lw=1.8, marker="^", ms=4,
        label="traffic generator only (E0b)")
host_idle = load_steps().query("experiment == 'E0a'")["mean_power_w"].mean()
ax.axhline(host_idle, color=C_GEN, lw=1.0, ls="-.", label=f"host idle (E0a), {host_idle:.2f} W")
ax.set_xlabel("Offered load (Mb/s)")
ax.set_ylabel("CPU package power (W)")
ax.set_ylim(0, None)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, frameon=False, columnspacing=1.2)
save(fig, "paper_fig2")

fig, (a1, a2) = plt.subplots(1, 2, figsize=(8.4, 3.6))
a1.axhline(0, color="black", lw=0.8)
a1.errorbar(s1.mbps, s1.diff_W, yerr=[s1.diff_W - s1.ci_lo, s1.ci_hi - s1.diff_W], fmt="o-", color=C_B,
            capsize=3.5, lw=2.0, ms=6)
a1.set_xlabel("Offered load (Mb/s)")
a1.set_ylabel("eUPF − gtp5g (W)")
a1.set_title("(a) Package-power difference, 95% CI")
for lab, d_, c, mk, ls in [("gtp5g", g, C_A, "s", "--"), ("eUPF", e, C_B, "o", "-")]:
    m = mean_ci(d_, "epb_net")
    a2.errorbar(m.load_pct * 5, m.m * 1000, yerr=m.ci * 1000, fmt=mk + ls, color=c,
                mfc="white" if mk == "s" else c, capsize=3.5, lw=2.0, ms=6, label=lab)
a2.set_xlabel("Offered load (Mb/s)")
a2.set_ylabel("Energy per bit (mJ/Mbit)")
a2.set_title("(b) Energy per bit above generator baseline")
a2.legend()
save(fig, "paper_fig3")


# ---------------- E2 / E3 (same layout) ----------------
def pair_figure(exp, la, lb, name_a, name_b, maxr, col, ylabel, fname, diff_label):
    d = df[df["experiment"] == exp]
    A, B = d[d.label == la], d[d.label == lb]
    out = []
    for L in sorted(d.load_pct.unique()):
        dd, lo, hi, p = welch(B[B.load_pct == L][col], A[A.load_pct == L][col])
        out.append(dict(exp=exp, load_pct=L, mbps=maxr * L / 100, diff_W=dd / (120 if col == "energy_j" else 1),
                        ci_lo=lo / (120 if col == "energy_j" else 1), ci_hi=hi / (120 if col == "energy_j" else 1),
                        p=p, diff_pct=100 * dd / A[A.load_pct == L][col].mean()))
    s = pd.DataFrame(out)
    fig, (b1, b2) = plt.subplots(1, 2, figsize=(8.4, 3.6))
    for lab, d_, c, mk, ls in [(name_a, A, C_A, "s", "--"), (name_b, B, C_B, "o", "-")]:
        m = mean_ci(d_, "mean_power_w")
        b1.errorbar(m.load_pct * maxr / 100, m.m, yerr=m.ci, fmt=mk + ls, color=c, mfc="white" if mk == "s" else c,
                    capsize=3.5, lw=2.0, ms=6, label=lab)
    b1.set_xlabel("Total offered load (Mb/s)")
    b1.set_ylabel(ylabel)
    b1.set_title("(a) Package power")
    b1.legend(loc="lower right")
    b2.axhline(0, color="black", lw=0.8)
    b2.errorbar(s.mbps, s.diff_W, yerr=[s.diff_W - s.ci_lo, s.ci_hi - s.diff_W], fmt="o-", color=C_B,
                capsize=3.5, lw=2.0, ms=6)
    b2.set_xlabel("Total offered load (Mb/s)")
    b2.set_ylabel(diff_label)
    b2.set_title("(b) Difference, 95% CI")
    save(fig, fname)
    return s


s2 = pair_figure("E2", "1upf", "2upf", "1 UPF (both flows)", "2 UPFs (one flow each)", 500, "mean_power_w",
                 "CPU package power (W)", "paper_fig4", "2 UPFs − 1 UPF (W)")
s3 = pair_figure("E3", "shared", "dedicated", "1 shared UPF", "3 dedicated UPFs", 450, "mean_power_w",
                 "CPU package power (W)", "paper_fig5", "dedicated − shared (W)")
pd.concat([s1, s2, s3]).to_csv(SUM / "paper_stats.csv", index=False)
print(pd.concat([s1, s2, s3]).round(4).to_string(index=False))
