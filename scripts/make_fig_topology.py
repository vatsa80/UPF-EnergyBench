"""Figure 3 — UE/slice to UPF steering in E2 and E3 (same visual style as Figure 1).

Usage:  uv run python scripts/make_fig_topology.py
Writes results/figures/fig3_topology.png (300 dpi) and .pdf.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

plt.rcParams["font.family"] = "serif"
plt.rcParams["font.serif"] = ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"]
OUT = Path(__file__).resolve().parents[1] / "results" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, BLUE_E = "#1f5aa6", "#173f75"
GREEN, GREEN_E = "#1d6b51", "#134a38"
LAV, LAV_E = "#dccbf0", "#6b4a9e"
SLICE = {"A": "#1f5aa6", "B": "#a31515", "C": "#e07b22"}


def box(ax, x, y, w, h, fc, ec, lines, txt="black", fs=(11, 9)):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.1",
                                fc=fc, ec=ec, lw=1.5, zorder=3))
    n = len(lines)
    for i, t in enumerate(lines):
        ax.text(x + w / 2, y + h / 2 + (n - 1) * 0.16 - i * 0.32, t, ha="center", va="center", color=txt,
                zorder=4, fontsize=fs[0] if i == 0 else fs[1], fontweight="bold" if i == 0 else "normal")


def arrow(ax, x1, y1, x2, y2, c):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), zorder=2,
                arrowprops=dict(arrowstyle="-|>", color=c, lw=1.8, mutation_scale=13))


def panel(ax, title, ues, upfs, routes):
    """ues: list of (key, label); upfs: list of (label, cores, y); routes: ue key -> upf index."""
    ax.set_xlim(0, 10.1)
    ax.set_ylim(-0.2, 6.05)
    ax.axis("off")
    ax.text(5, 5.8, title, ha="center", fontsize=13, fontweight="bold")
    ax.add_patch(Rectangle((0.0, 0.4), 3.3, 4.55, fill=False, ec=BLUE_E, lw=1.2, ls=(0, (4, 2))))
    ax.text(1.65, 5.1, "UERANSIM (cores 6–11)", ha="center", fontsize=10.5, style="italic", color=BLUE_E)
    ue_y = {}
    ys = {1: [2.8], 2: [3.6, 2.0], 3: [4.1, 2.8, 1.5]}[len(ues)]
    for (k, lab, svc), y in zip(ues, ys):
        box(ax, 0.12, y - 0.5, 3.06, 1.0, "white", SLICE[k], [f"UE-{k}{svc}", lab], fs=(11.5, 10.5))
        ue_y[k] = y
    for i, (lab, cores, y) in enumerate(upfs):
        box(ax, 4.4, y - 0.55, 1.8, 1.1, GREEN, GREEN_E, [lab, f"cores {cores}"], txt="white", fs=(12, 10.5))
    box(ax, 7.4, 2.25, 2.65, 1.1, LAV, LAV_E, ["Data network", "iperf3 servers"], fs=(12, 10.5))
    for k, idx in routes.items():
        uy = upfs[idx][2]
        arrow(ax, 3.18, ue_y[k], 4.4, uy + (ue_y[k] - uy) * 0.25, SLICE[k])
    for lab, cores, y in upfs:
        arrow(ax, 6.2, y, 7.4, 2.8 + (y - 2.8) * 0.3, "black")
    ax.text(3.85, 0.1, "N3 (GTP-U)", ha="center", fontsize=10.5, color="#333333")
    ax.text(6.8, 0.1, "N6", ha="center", fontsize=10.5, color="#333333")


fig, axs = plt.subplots(2, 2, figsize=(9.0, 6.4))
e2_ues = [("A", "SST1, 50%", ""), ("B", "SST2, 50%", "")]
panel(axs[0, 0], "(a) E2, one UPF", e2_ues, [("UPF1", "2–3", 2.8)], {"A": 0, "B": 0})
panel(axs[0, 1], "(b) E2, two UPFs", e2_ues, [("UPF1", "2–3", 3.6), ("UPF2", "4–5", 2.0)], {"A": 0, "B": 1})
e3_ues = [("A", "SST1, 70%", " (eMBB)"), ("B", "SST2, 20%", " (URLLC)"), ("C", "SST3, 10%", " (mMTC)")]
panel(axs[1, 0], "(c) E3, one shared UPF", e3_ues, [("UPF1", "2–3", 2.8)], {"A": 0, "B": 0, "C": 0})
panel(axs[1, 1], "(d) E3, three dedicated UPFs", e3_ues,
      [("UPF1", "2–3", 4.1), ("UPF2", "4–5", 2.8), ("UPF3", "0–1", 1.5)], {"A": 0, "B": 1, "C": 2})
fig.tight_layout(h_pad=0.8, w_pad=1.0)
fig.savefig(OUT / "fig3_topology.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "fig3_topology.pdf", bbox_inches="tight")
print("wrote", OUT / "fig3_topology.png")
