"""Figure 2: one-second CPU package power through one E1 sweep (repetition 1 of one run).

Usage: python scripts/make_fig_trace.py results/runs/<run>/samples.csv [out_stem]
Each load step is 30 s warm-up + 120 s measurement, then a 10 s cool-down that is not sampled.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.family": "serif",
                     "font.serif": ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"],
                     "font.size": 11.5, "axes.labelsize": 11.5, "legend.fontsize": 10.5,
                     "axes.grid": True, "grid.alpha": 0.3})
C_B, C_GEN = "#1f5aa6", "#888888"
STEP_S, GAP_S, MAX_MBPS = 150, 10, 500

src = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.parent / "fig_trace"
d = pd.read_csv(src)
d = d[(d.rep == 1) & (d.t <= STEP_S)]          # the last sample of a step falls into the cool-down
loads = sorted(d.load_pct.unique())

fig, ax = plt.subplots(figsize=(7.2, 3.3))
for k, load in enumerate(loads):
    g = d[d.load_pct == load].sort_values("t")
    off = k * (STEP_S + GAP_S)
    m0 = g[g.phase == "measure"].t.min()
    ax.axvspan(off + m0, off + STEP_S, color=C_B, alpha=0.07, lw=0)
    ax.axvspan(off + STEP_S, off + STEP_S + GAP_S, color=C_GEN, alpha=0.15, lw=0)
    ax.plot(off + g.t, g.power_w, color=C_B, lw=1.1)
    ax.text(off + STEP_S / 2, 1.02, f"{load * MAX_MBPS // 100}", transform=ax.get_xaxis_transform(),
            ha="center", va="bottom", fontsize=10)
ax.text(0, 1.11, "Offered load (Mb/s)", transform=ax.transAxes, fontsize=10.5)
ax.set_xlim(0, len(loads) * (STEP_S + GAP_S))
ax.set_ylim(0, max(12, d.power_w.max() * 1.05))
ax.set_xlabel("Time (s)")
ax.set_ylabel("CPU package power (W)")
from matplotlib.patches import Patch  # noqa: E402
ax.legend(handles=[plt.Line2D([], [], color=C_B, lw=1.2, label="package power, 1 s samples"),
                   Patch(color=C_B, alpha=0.15, label="120 s measurement window"),
                   Patch(color=C_GEN, alpha=0.3, label="cool-down (not sampled)")],
          loc="lower right", frameon=True, framealpha=0.9)
fig.tight_layout()
for ext in ("png", "pdf"):
    fig.savefig(f"{out}.{ext}", dpi=300)
print("wrote", out)
