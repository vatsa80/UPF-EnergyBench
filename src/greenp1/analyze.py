"""Build paper tables and figures from all runs in results/runs/.

Usage:  uv run python -m greenp1.analyze
Writes results/summary/*.csv, results/summary/notes.md and results/figures/*.png (see results/README.md).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RUNS, SUM, FIG = ROOT / "results" / "runs", ROOT / "results" / "summary", ROOT / "results" / "figures"
STYLES = ["o-", "s--", "^-.", "d:"]


def ci95(x: pd.Series) -> float:
    x = x.dropna()
    return float(stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan


def load_steps() -> pd.DataFrame:
    frames = [pd.read_csv(p).assign(run=p.parent.name) for p in sorted(RUNS.glob("*/steps.csv"))]
    if not frames:
        raise SystemExit("no runs found in results/runs/")
    df = pd.concat(frames, ignore_index=True)
    df["epb_j_per_mbit"] = df["energy_j"] / df["delivered_mbit"].replace(0, np.nan)
    return df


def agg(df: pd.DataFrame, col: str) -> pd.DataFrame:
    g = df.groupby(["label", "load_pct"])[col]
    return g.agg(mean="mean", ci=ci95, n="count").reset_index()


def r2(x, y, deg) -> float:
    p = np.polyfit(x, y, deg)
    yhat = np.polyval(p, x)
    ss_res, ss_tot = np.sum((y - yhat) ** 2), np.sum((y - np.mean(y)) ** 2)
    return float(1 - ss_res / ss_tot) if ss_tot > 0 else np.nan


def main() -> None:
    SUM.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    df = load_steps()
    notes = ["# Analysis notes", ""]

    thr = df[df["throttled"].astype(str).str.lower() == "true"]
    notes.append(f"- Throttled steps flagged: {len(thr)}"
                 + (f" ({', '.join(sorted(set(thr['run'])))})" if len(thr) else ""))

    # generator-only baseline (E0b), mean power per load step
    gen = df[df["experiment"] == "E0b"].groupby("load_pct")["mean_power_w"].mean()
    host_idle = df[df["experiment"] == "E0a"]["mean_power_w"].mean()
    notes.append(f"- Host idle (E0a): {host_idle:.2f} W" if pd.notna(host_idle) else "- Host idle (E0a): not run")
    notes.append(f"- Generator baseline (E0b) steps: {len(gen)}" if len(gen) else
                 "- Generator baseline (E0b): not run -> net power not computed")

    def net(d: pd.DataFrame) -> pd.DataFrame:
        d = d.copy()
        base = d["load_pct"].map(gen) if len(gen) else np.nan
        # idle rows (load 0) have no generator; subtract host idle so all values are 'above host idle'
        d["net_power_w"] = np.where(d["load_pct"] == 0, d["mean_power_w"] - host_idle,
                                    d["mean_power_w"] - base)
        return d

    # ---------------- E1: datapath comparison ----------------
    e1 = net(df[df["experiment"] == "E1"])
    if len(e1):
        pw = agg(e1, "mean_power_w").rename(columns={"mean": "power_w", "ci": "power_ci"})
        npw = agg(e1, "net_power_w").rename(columns={"mean": "net_power_w", "ci": "net_power_ci"})
        if len(gen):  # energy per bit on power above baseline (isolates the 5GC/UPF share)
            e1["epb_j_per_mbit"] = e1["net_power_w"] * e1["measure_s"] / e1["delivered_mbit"].replace(0, np.nan)
        epb = agg(e1[e1["load_pct"] > 0], "epb_j_per_mbit").rename(columns={"mean": "epb", "ci": "epb_ci"})
        curves = pw.merge(npw[["label", "load_pct", "net_power_w", "net_power_ci"]], on=["label", "load_pct"])
        curves = curves.merge(epb[["label", "load_pct", "epb", "epb_ci"]], on=["label", "load_pct"], how="left")
        curves.to_csv(SUM / "e1_curves.csv", index=False)

        use = "net_power_w" if len(gen) else "power_w"
        rows = []
        for lab, c in curves.groupby("label"):
            c = c.sort_values("load_pct")
            traf = c[c["load_pct"] > 0]
            x, y = traf["load_pct"].to_numpy(float), traf[use].to_numpy(float)
            p_idle = c.loc[c["load_pct"] == 0, use]
            p_max = c.loc[c["load_pct"] == c["load_pct"].max(), use]
            slope = np.polyfit(x, y, 1)[0] * 10 if len(x) > 1 else np.nan
            ok = e1[(e1["label"] == lab) & (e1["loss_pct"] < 1.0)]
            rows.append({
                "datapath": lab, "power_basis": use,
                "P_idle_W": float(p_idle.iloc[0]) if len(p_idle) else np.nan,
                "P_max_W": float(p_max.iloc[0]) if len(p_max) else np.nan,
                "slope_W_per_10pct": slope,
                "R2_linear": r2(x, y, 1) if len(x) > 2 else np.nan,
                "R2_quadratic": r2(x, y, 2) if len(x) > 3 else np.nan,
                "EPB_20pct_J_per_Mbit": c.loc[c["load_pct"] == 20, "epb"].mean(),
                "EPB_80pct_J_per_Mbit": c.loc[c["load_pct"] == 80, "epb"].mean(),
                "max_tput_lt1pct_loss_Mbps": ok["achieved_mbps"].max() if len(ok) else np.nan,
            })
        t2 = pd.DataFrame(rows)
        t2["idle_ratio"] = t2["P_idle_W"] / t2["P_max_W"]
        t2.to_csv(SUM / "table2_datapath.csv", index=False)

        fig, ax = plt.subplots(figsize=(5, 3.4))
        for i, (lab, c) in enumerate(curves.groupby("label")):
            ci_col = "net_power_ci" if use == "net_power_w" else "power_ci"
            ax.errorbar(c["load_pct"], c[use], yerr=c[ci_col], fmt=STYLES[i % 4], color="k",
                        capsize=3, label=lab, mfc="white" if i else "k")
        ax.set_xlabel("Load (% of max throughput)")
        ax.set_ylabel("Power above baseline (W)" if use == "net_power_w" else "Package power (W)")
        ax.grid(alpha=.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "fig2_power_vs_load.png", dpi=300)

        fig, ax = plt.subplots(figsize=(5, 3.4))
        for i, (lab, c) in enumerate(curves[curves["load_pct"] > 0].groupby("label")):
            ax.errorbar(c["load_pct"], c["epb"], yerr=c["epb_ci"], fmt=STYLES[i % 4], color="k",
                        capsize=3, label=lab, mfc="white" if i else "k")
        ax.set_xlabel("Load (% of max throughput)")
        ax.set_ylabel("Energy per bit (J/Mbit)")
        ax.grid(alpha=.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "fig3_epb_vs_load.png", dpi=300)
    else:
        t2 = pd.DataFrame()
        notes.append("- E1 not run yet")

    # ---------------- E2: 1 vs 2 UPF ----------------
    e2 = df[(df["experiment"] == "E2") & (df["load_pct"] > 0)]
    if len(e2) and e2["label"].nunique() == 2:
        a = agg(e2, "mean_power_w").pivot(index="load_pct", columns="label", values="mean")
        one, two = sorted(a.columns, key=lambda s: ("2" in s, s))
        a["diff_two_minus_one_W"] = a[two] - a[one]
        cheaper = a.index[a["diff_two_minus_one_W"] < 0]
        be = int(cheaper.min()) if len(cheaper) else "none"
        a.assign(break_even_load_pct=be).to_csv(SUM / "e2_breakeven.csv")
        notes.append(f"- E2 break-even ({two} cheaper than {one}): {be}")
        fig, ax = plt.subplots(figsize=(5, 3.4))
        e2a = agg(e2, "mean_power_w")
        for i, lab in enumerate([one, two]):
            c = e2a[e2a["label"] == lab]
            ax.errorbar(c["load_pct"], c["mean"], yerr=c["ci"], fmt=STYLES[i], color="k", capsize=3,
                        label=lab, mfc="white" if i else "k")
        if be != "none":
            ax.axvline(be, color="grey", ls=":", label=f"break-even {be}%")
        ax.set_xlabel("Total load (% of max throughput)")
        ax.set_ylabel("Package power (W)")
        ax.grid(alpha=.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "fig4_breakeven.png", dpi=300)
    else:
        notes.append("- E2 not run yet (needs exactly two labels, e.g. 1upf and 2upf)")

    # ---------------- E3: dedicated vs shared ----------------
    e3 = df[(df["experiment"] == "E3") & (df["load_pct"] > 0)]
    gain_txt = "n/a"
    if len(e3) and {"dedicated", "shared"} <= set(e3["label"]):
        s = e3.groupby(["load_pct", "label"])["energy_j"].agg(["mean", ci95]).unstack("label")
        out = pd.DataFrame({
            "E_dedicated_J": s[("mean", "dedicated")], "E_dedicated_ci": s[("ci95", "dedicated")],
            "E_shared_J": s[("mean", "shared")], "E_shared_ci": s[("ci95", "shared")],
        })
        out["sharing_gain_pct"] = (out["E_dedicated_J"] - out["E_shared_J"]) / out["E_dedicated_J"] * 100
        out.to_csv(SUM / "e3_sharing.csv")
        gain_txt = f"{out['sharing_gain_pct'].mean():.1f}% (range {out['sharing_gain_pct'].min():.1f}" \
                   f"-{out['sharing_gain_pct'].max():.1f}%)"
        fig, ax = plt.subplots(figsize=(5, 3.4))
        xs = np.arange(len(out))
        ax.bar(xs - .2, out["E_dedicated_J"], .4, yerr=out["E_dedicated_ci"], color="0.3", capsize=3,
               label="3 dedicated UPFs")
        ax.bar(xs + .2, out["E_shared_J"], .4, yerr=out["E_shared_ci"], color="0.8", edgecolor="k",
               capsize=3, label="1 shared UPF")
        ax.set_xticks(xs, [f"mix {int(i)}" for i in out.index])
        ax.set_ylabel("Energy per measurement window (J)")
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "fig5_sharing.png", dpi=300)
    else:
        notes.append("- E3 not run yet (needs labels 'dedicated' and 'shared')")

    # ---------------- Table 3: repeatable tests ----------------
    t3 = []
    for _, r in t2.iterrows():
        t3.append({"test": "T1 idle power", "item": r["datapath"],
                   "result": f"P_idle={r['P_idle_W']:.2f} W, idle ratio={r['idle_ratio']:.2f}"})
        better = (r["R2_quadratic"] - r["R2_linear"]) > 0.02
        t3.append({"test": "T2 linearity", "item": r["datapath"],
                   "result": f"R2 lin={r['R2_linear']:.3f}, quad={r['R2_quadratic']:.3f} -> "
                             + ("curved (quadratic clearly better)" if better else "linear is adequate")})
    t3.append({"test": "T4 sharing gain", "item": "E3", "result": gain_txt})
    pd.DataFrame(t3).to_csv(SUM / "table3_tests.csv", index=False)

    (SUM / "notes.md").write_text("\n".join(notes) + "\n")
    print("\n".join(notes))
    print(f"Wrote {SUM.relative_to(ROOT)}/ and {FIG.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
