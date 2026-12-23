#!/usr/bin/env python3
"""Worked example on SIMULATED data: a four-panel figure and a locus zoom.

    python example.py OUTDIR

Shows the pattern to copy: one function per panel that draws into the axes it is
given, then one layout that sizes the panels for the whole figure.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import figstyle as S
from gwas_plots import draw_locus, locus_figure, manhattan

rng = np.random.default_rng(7)


def fake_gwas():
    mb = [248, 242, 198, 190, 182, 171, 159, 145, 138, 134, 135, 133, 114, 107, 102, 90, 83, 80, 59, 64, 47, 51]
    peaks = {(1, 60): 14, (2, 27): 22, (3, 12): 19, (6, 20): 31, (8, 118): 34, (10, 112): 58, (11, 2): 24,
             (11, 92): 17, (12, 66): 12, (16, 53): 27, (19, 19): 15}
    parts = []
    for c, m in enumerate(mb, 1):
        pos = np.sort(rng.integers(0, m * 10**6, m * 90))
        y = rng.exponential(1 / np.log(10), len(pos))
        for (pc, at), h in peaks.items():
            if pc == c:
                d = np.abs(pos - at * 1e6)
                near = d < 4e5
                y[near] += h * np.exp(-d[near] / 1.1e5) * rng.uniform(0.2, 1, near.sum())
                y[np.argmin(d)] = h
        parts.append(pd.DataFrame({"chrom": c, "pos": pos, "mlog10p": y}))
    return pd.concat(parts)


def fake_loci():
    """The same variants tested by two methods, which disagree on the sets."""
    pos = np.sort(rng.choice(np.arange(65_900_000, 66_500_000), 900, replace=False))
    block = np.repeat(rng.uniform(0.1, 1, 60), 15)
    r2 = np.clip(block * np.exp(-np.abs(pos - 66_180_000) / 7e4) * rng.uniform(0.75, 1.05, 900), 0, 0.99)
    lead = int(np.argmin(np.abs(pos - 66_180_000)))
    r2[lead] = 1
    other = np.exp(-np.abs(pos - 66_390_000) / 2.0e4) * np.repeat(rng.uniform(0.3, 1, 90), 10)
    y = 26 * r2 + 10 * other + rng.exponential(0.45, 900)
    y[lead] = 28
    d = pd.DataFrame({"pos": pos, "mlog10p": y, "r2": r2, "cs": ""})
    a, b = d.copy(), d.copy()
    a.loc[np.argsort(-r2)[:5], "cs"] = "1"
    a.loc[np.argsort(-other)[:6], "cs"] = "2"
    b.loc[np.argsort(-r2)[:14], "cs"] = "1"
    return a, b


GENES = pd.DataFrame([
    ("GENE1", 65_930_000, 66_010_000, "+", [(65_930_000, 65_934_000), (65_970_000, 65_973_000), (66_006_000, 66_010_000)]),
    ("GENE2", 66_120_000, 66_260_000, "-", [(66_120_000, 66_126_000), (66_190_000, 66_193_000), (66_256_000, 66_260_000)]),
    ("GENE3", 66_275_000, 66_300_000, "+", [(66_275_000, 66_279_000), (66_296_000, 66_300_000)]),
    ("GENE4", 66_370_000, 66_430_000, "+", [(66_370_000, 66_374_000), (66_425_000, 66_430_000)]),
], columns=["name", "start", "end", "strand", "exons"])


def panel_effects(ax):
    names = ["LOCUS A", "LOCUS B", "LOCUS C", "LOCUS D", "LOCUS E", "LOCUS F"]
    beta, se = np.array([0.31, 0.22, 0.17, 0.11, 0.08, 0.02]), 0.03
    y = np.arange(len(names))[::-1]
    c = [S.COLORS["subject"] if b - 1.96 * se > 0 else S.COLORS["control"] for b in beta]
    ax.errorbar(beta, y, xerr=1.96 * se, fmt="none", ecolor=c, elinewidth=1.4)
    ax.scatter(beta, y, c=c, s=22, zorder=3)
    S.reference_line(ax, 0, horizontal=False)
    ax.set_yticks(y, names)
    ax.set_xlabel("Effect size (95% CI)")


def panel_power(ax):
    n = np.linspace(10, 400, 60)
    for key, label, k in (("subject", "Method A", 70), ("second", "Method B", 130), ("control", "Baseline", 260)):
        v = 1 - np.exp(-n / k)
        ax.plot(n, v, color=S.COLORS[key], ls=S.DASHES[key], label=label)
    ax.set_xlabel("Sample size (thousands)")
    ax.set_ylabel("Power")
    ax.set_ylim(0, 1.02)
    ax.legend(loc="lower right")


def main(out: Path):
    S.apply_rc()
    a_locus, b_locus = fake_loci()

    fig = S.new_figure("double", 165)
    gs = S.grid(fig, width_ratios=[2.1, 1], height_ratios=[0.8, 1, 1])
    ax_a = fig.add_subplot(gs[0, :])
    ax_c, ax_d = fig.add_subplot(gs[1, 1]), fig.add_subplot(gs[2, 1])
    panel_effects(ax_c)
    panel_power(ax_d)
    axes_b = draw_locus(fig, gs[1:, 0], {"Method A": a_locus, "Method B": b_locus}, genes=GENES, chrom=12)
    manhattan(ax_a, fake_gwas(), loci=[(2, 27e6, "GENE5"), (3, 12e6, "GENE6"), (6, 20e6, "GENE7"),
              (8, 118e6, "GENE8"), (10, 112e6, "GENE9"), (11, 2e6, "GENE10"), (11, 92e6, "GENE11"),
              (12, 66e6, "GENE2"), (16, 53e6, "GENE12"), (19, 19e6, "GENE13")])
    S.panel_letters(fig, {"a": ax_a, "b": axes_b, "c": ax_c, "d": ax_d})
    S.save_png(fig, out / "example_figure.png", dpi=300)

    for ld in ("blues", "locuszoom"):
        fig, _ = locus_figure({"": a_locus}, genes=GENES, chrom=12, width=120, panel_mm=55, ld=ld)
        S.save_png(fig, out / f"example_locus_{ld}.png", dpi=300)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
