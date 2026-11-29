"""Fig. 1 — GREEN-UPF measurement framework (same visual style as the CAS paper figure).

Usage:  uv run python scripts/make_fig1_framework.py
Writes results/figures/fig1_framework.png (300 dpi) and fig1_framework.pdf (vector, for submission).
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

# palette (matches CAS figure)
BLUE, BLUE_EDGE = "#1f5aa6", "#173f75"
GREEN, GREEN_EDGE = "#1d6b51", "#134a38"
LBLUE, LBLUE_EDGE = "#bcdcf5", "#1f5aa6"
LAV, LAV_EDGE = "#dccbf0", "#6b4a9e"
ORANGE, ORANGE_EDGE = "#ffc08a", "#e07b22"
RED = "#a31515"
PURPLE = "#5b4ea0"
GREY = "#555555"

fig, ax = plt.subplots(figsize=(11.6, 6.2))
ax.set_xlim(0, 14)
ax.set_ylim(0.3, 7.4)
ax.axis("off")


def box(x, y, w, h, fc, ec, lines, txt="black", ls="-", lw=2.0, sizes=(13, 10.5)):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=3))
    n = len(lines)
    for i, t in enumerate(lines):
        yy = y + h / 2 + (n - 1) * 0.17 - i * 0.34
        ax.text(x + w / 2, yy, t, ha="center", va="center", color=txt, zorder=4,
                fontsize=sizes[0] if i == 0 else sizes[1], fontweight="bold" if i == 0 else "normal")


def arrow(x1, y1, x2, y2, color="black", ls="-", lw=1.8):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), zorder=2,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, ls=ls, mutation_scale=16))


def line(xs, ys, color="black", ls="-", lw=1.8):
    ax.plot(xs, ys, color=color, ls=ls, lw=lw, zorder=2, solid_capstyle="round")


def red_label(x, y, t):
    ax.text(x, y, t, ha="center", va="center", color=RED, fontsize=11.5, fontweight="bold", zorder=5,
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=RED, lw=1.6))


# title
ax.text(7, 7.1, "GREEN-UPF: Energy Measurement of the free5GC User Plane (single host)",
        ha="center", va="center", fontsize=15.5, fontweight="bold")

# --- regions ---------------------------------------------------------------
ax.add_patch(Rectangle((2.7, 3.0), 5.0, 2.45, fill=False, ec=PURPLE, lw=1.8, ls=(0, (5, 3)), zorder=1))
ax.text(2.82, 5.22, "user plane under test: one UPF datapath per run", ha="left", va="center",
        fontsize=10.5, style="italic", color="#333333")
ax.add_patch(Rectangle((2.7, 0.75), 7.25, 1.75, fill=False, ec="#888888", lw=1.3, ls=(0, (1, 2)), zorder=1))
ax.text(9.85, 0.55, "control plane and run scenarios (identical for both datapaths)", ha="right",
        va="center", fontsize=10.5, style="italic", color="#444444")

# --- boxes -----------------------------------------------------------------
ax.text(0.85, 5.0, "Simulated RAN", ha="center", fontsize=11.5, fontweight="bold", color=BLUE)
box(0.2, 3.65, 1.85, 1.05, BLUE, BLUE_EDGE, ["UERANSIM", "gNB + UEs", "iperf3 client"], txt="white")

box(3.0, 3.45, 1.95, 1.3, GREEN, GREEN_EDGE, ["UPF-A", "go-upf + gtp5g", "(kernel module)"], txt="white")
box(5.45, 3.45, 1.95, 1.3, LBLUE, LBLUE_EDGE, ["UPF-B", "eUPF", "(eBPF/XDP)"])
red_label(5.2, 4.98, "RQ1: J/Mbit, A vs B")

box(8.3, 3.65, 1.65, 1.05, LAV, LAV_EDGE, ["Data network", "iperf3 server"])

box(10.65, 3.55, 2.3, 1.25, ORANGE, ORANGE_EDGE, ["Measurement", "RAPL energy, 1 Hz", "throughput, loss, temp"])
box(10.65, 1.15, 2.3, 1.25, GREEN, GREEN_EDGE, ["GREEN-UPF", "controller + analysis", "(E0–E3, T1/T2/T4)"],
    txt="white")

box(2.95, 1.05, 3.25, 1.05, "white", GREY, ["free5GC control plane", "AMF · SMF · NRF · AUSF · UDM · PCF"],
    sizes=(12, 10))
box(6.55, 1.05, 3.15, 1.05, "white", GREY, ["Run scenarios", "E2: 1 vs 2 UPFs   E3: 3 slices"],
    ls=(0, (4, 2)), sizes=(12, 10))
red_label(7.4, 2.32, "RQ2")
red_label(8.85, 2.32, "RQ3")

# --- interfaces ------------------------------------------------------------
arrow(2.05, 4.15, 3.0, 4.15)
ax.text(2.5, 4.32, "N3", ha="center", fontsize=12, fontweight="bold")
arrow(7.7, 4.15, 8.3, 4.15)
ax.text(8.0, 4.32, "N6", ha="center", fontsize=12, fontweight="bold")
ax.text(5.2, 4.1, "or", ha="center", va="center", fontsize=11, style="italic", color="#333333")

line([4.6, 4.6], [2.1, 2.85], color=GREY, ls=(0, (4, 2)))
arrow(4.6, 2.8, 4.6, 3.0, color=GREY)
ax.text(4.75, 2.65, "N4", ha="left", fontsize=12, fontweight="bold", color="#333333")

line([1.1, 1.1, 2.95], [3.65, 1.55, 1.55], color=GREY)
arrow(2.6, 1.55, 2.95, 1.55, color=GREY)
ax.text(1.95, 1.7, "N2", ha="center", fontsize=12, fontweight="bold", color="#333333")

arrow(9.95, 4.15, 10.65, 4.15)
ax.text(10.3, 4.32, "stats", ha="center", fontsize=11)
arrow(11.8, 3.55, 11.8, 2.4, color=ORANGE_EDGE, lw=2.0)
ax.text(11.9, 2.98, "per-step\nenergy", ha="left", va="center", fontsize=10)

# load-sweep loop (controller -> RAN), like the CAS scaling-decision path
line([12.95, 13.45, 13.45, 1.75, 1.75], [1.75, 1.75, 6.35, 6.35, 5.0], ls=(0, (5, 3)), lw=2.0)
arrow(1.75, 5.05, 1.75, 4.72, lw=2.0)
ax.text(7.3, 6.58, "load sweep: 0–100% of max rate, 3–5 repetitions per step",
        ha="center", fontsize=12.5, fontweight="bold", style="italic")

fig.tight_layout()
fig.savefig(OUT / "fig1_framework.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "fig1_framework.pdf", bbox_inches="tight")
print("wrote", OUT / "fig1_framework.png", "and .pdf")
