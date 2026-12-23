"""Shared figure style for one manuscript. Copy next to the figure scripts.

Every panel of every figure imports colours, type sizes, axes, layout and export
from this one file, so the same thing looks the same everywhere.

PER MANUSCRIPT, EDIT ONLY THE "Palette" BLOCK. Name each colour after what it
stands for in the paper, take colours from assets/palettes.json (preview:
assets/palettes.png) or from the palette the user names, then run
check_palette.py on them.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.gridspec import GridSpec

# ==========================================================================
# Palette  (edit per manuscript)
# ==========================================================================
COLORS = {
    "subject": "#B45F3D",   # what the paper argues about: the strongest colour
    "second": "#355C7D",
    "control": "#8C949C",   # controls and references: grey, so they recede
}
# A second cue per series, so identity survives greyscale and colour blindness
MARKERS = {"subject": "o", "second": "s", "control": "^"}
DASHES = {"subject": "-", "second": (0, (4, 1.6)), "control": (0, (1, 1.2))}

# ==========================================================================
# Ink and rule tokens  — text NEVER wears a series colour  (reuse verbatim)
# ==========================================================================
INK = "#1A1A1A"            # primary text
INK_SECONDARY = "#4D4D4D"  # secondary text
INK_MUTED = "#8A8A8A"      # reference lines, de-emphasised annotation
RULE = "#C8C8C8"           # hairline grid, if ever used
SURFACE = "#FFFFFF"        # figure/axes background


# ==========================================================================
# Typography and rc  (reuse verbatim)
# ==========================================================================
AXIS_LW = 1.0      # spines and ticks, in points
GUIDE_LW = 0.9     # threshold and zero lines


def apply_rc(label_pt: float = 8, tick_pt: float = 7) -> None:
    """House typography and axes. For Nature, whose limit is 7 pt: apply_rc(7, 6).

    Arial comes first because on macOS Helvetica ships as a .ttc collection from
    which matplotlib cannot pick the bold face: bold silently renders regular.
    """
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica Neue", "Helvetica", "DejaVu Sans"],
            "mathtext.fontset": "custom",
            "mathtext.rm": "sans",
            "mathtext.it": "sans:italic",
            "mathtext.bf": "sans:bold",
            "font.size": label_pt,
            "axes.labelsize": label_pt,
            "axes.titlesize": label_pt,
            "xtick.labelsize": tick_pt,
            "ytick.labelsize": tick_pt,
            "legend.fontsize": tick_pt,
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "axes.edgecolor": INK,
            "axes.linewidth": AXIS_LW,
            "xtick.major.width": AXIS_LW,
            "ytick.major.width": AXIS_LW,
            "xtick.major.size": 3.5,
            "ytick.major.size": 3.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "lines.linewidth": 1.5,
            "legend.frameon": False,
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "savefig.dpi": 400,
            "pdf.fonttype": 42,   # editable text in the PDF, not outlines
            "ps.fonttype": 42,
        }
    )


def clean_axis(ax: plt.Axes, grid_axis: str | None = None) -> None:
    """Drop the top/right box; optionally add a recessive grid behind the marks.

    Default is NO grid. Pass ``grid_axis="y"`` only when a
    magnitude comparison genuinely needs a reading aid, and it goes *behind* the
    data.
    """
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if grid_axis:
        ax.set_axisbelow(True)
        ax.grid(axis=grid_axis, color=RULE, linewidth=0.5, alpha=0.7)


def reference_line(ax: plt.Axes, y=0.0, *, horizontal: bool = True) -> None:
    """The one house style for a zero-line / threshold: dashed, muted, on top.

    Every guide line in every figure looks identical and sits ABOVE the marks it
    annotates, so it reads as "guide, not data".
    """
    kw = dict(color=INK_MUTED, lw=GUIDE_LW, ls=(0, (3, 2)), zorder=5)
    (ax.axhline if horizontal else ax.axvline)(y, **kw)


# ==========================================================================
# Multi-panel layout
# ==========================================================================
MM = 1 / 25.4
WIDTH_MM = {"single": 89, "1.5": 120, "double": 183}   # Nature; check other journals


def new_figure(width: str | float, height_mm: float, *, h_pad_pt: float = 5,
               w_pad_pt: float = 4, letters: bool = True) -> plt.Figure:
    """A figure at its final printed size. ``width`` is a WIDTH_MM key or mm.

    Text is then the size it will be in print. Spacing between panels is handled
    by constrained layout; ``letters`` keeps a strip at the top for panel letters.
    """
    w = WIDTH_MM[width] if isinstance(width, str) else width
    fig = plt.figure(figsize=(w * MM, height_mm * MM), layout="constrained")
    top = 12 / 72 / fig.get_figheight() if letters else 0
    fig.get_layout_engine().set(h_pad=h_pad_pt / 72, w_pad=w_pad_pt / 72,
                                hspace=0, wspace=0, rect=(0, 0, 1, 1 - top))
    return fig


def grid(fig: plt.Figure, width_ratios, height_ratios) -> GridSpec:
    """Grid whose columns and rows get the share of space each panel needs."""
    return GridSpec(len(height_ratios), len(width_ratios), figure=fig,
                    width_ratios=width_ratios, height_ratios=height_ratios)


def panel_letters(fig: plt.Figure, panels: dict, fontsize: float = 10) -> None:
    """Bold a, b, c... aligned across the figure. Call last, once all is drawn.

    ``panels`` maps a letter to an Axes, or to the list of Axes that make up one
    panel. Panels whose tops line up form a row and get letters at the SAME
    height; panels whose left edges line up form a column and get the same x.
    """
    fig.canvas.draw()
    fig.set_layout_engine("none")          # freeze, so letters stay put
    renderer = fig.canvas.get_renderer()
    inv = fig.transFigure.inverted()
    info = {}
    for letter, axes in panels.items():
        axes = list(axes) if isinstance(axes, (list, tuple, np.ndarray)) else [axes]
        boxes = [inv.transform_bbox(ax.get_tightbbox(renderer)) for ax in axes]
        pos = [ax.get_position() for ax in axes]
        info[letter] = {
            "left": min(b.x0 for b in boxes), "ink_top": max(b.y1 for b in boxes),
            "ax_left": min(p.x0 for p in pos), "ax_top": max(p.y1 for p in pos),
        }

    def cluster(key, tol):
        groups = []
        for letter in sorted(info, key=lambda k: info[k][key]):
            if groups and info[letter][key] - info[groups[-1][-1]][key] <= tol:
                groups[-1].append(letter)
            else:
                groups.append([letter])
        return groups

    x, y = {}, {}
    for group in cluster("ax_left", 5 * MM / fig.get_figwidth()):
        for k in group:
            x[k] = max(0.0, min(info[j]["left"] for j in group))
    for group in cluster("ax_top", 5 * MM / fig.get_figheight()):
        for k in group:
            y[k] = max(info[j]["ink_top"] for j in group) + 1 / 72 / fig.get_figheight()
    for k in panels:
        fig.text(x[k], y[k], k, fontsize=fontsize, fontweight="bold", color=INK,
                 ha="left", va="bottom", gid="panel-letter")


def _largest_blank(boxes, n=120) -> float:
    """Share of the figure taken by the largest rectangle no panel touches."""
    free = np.ones((n, n), bool)
    for b in boxes:
        x0, x1 = np.clip([np.floor(b.x0 * n), np.ceil(b.x1 * n)], 0, n).astype(int)
        y0, y1 = np.clip([np.floor(b.y0 * n), np.ceil(b.y1 * n)], 0, n).astype(int)
        free[y0:y1, x0:x1] = False
    best, height = 0, np.zeros(n, int)
    for row in free:
        height = np.where(row, height + 1, 0)
        stack = []
        for i, h in enumerate([*height, 0]):
            start = i
            while stack and stack[-1][1] > h:
                start, top = stack.pop()
                best = max(best, top * (i - start))
            stack.append((start, h))
    return best / n**2


def audit(fig: plt.Figure) -> list[str]:
    """Measure what the eye misses: hidden, clipped, thin, tiny or wasted space.

    Prints and returns the problems. It does not replace looking at the PNG.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    canvas, inv = fig.bbox, fig.transFigure.inverted()
    out, texts, blocks = [], [], []
    axes = [ax for ax in fig.axes if ax.get_visible()]

    def add_text(t, ax=None):
        if t.get_visible() and t.get_text().strip():
            texts.append((t, t.get_window_extent(renderer), ax))

    for t in fig.texts:
        add_text(t)
    for t in (fig._suptitle, fig._supxlabel, fig._supylabel):
        if t is not None and t not in fig.texts:
            add_text(t)
    for ax in axes:
        for t in (ax.title, ax._left_title, ax._right_title):
            add_text(t)
        if ax.axison:
            for t in (ax.xaxis.label, ax.yaxis.label):
                add_text(t)
            for axis, lim in ((ax.xaxis, ax.get_xlim()), (ax.yaxis, ax.get_ylim())):
                lo, hi = sorted(lim)
                for tick in axis.get_major_ticks():
                    if lo <= tick.get_loc() <= hi:
                        add_text(tick.label1)
                        add_text(tick.label2)
            for side, sp in ax.spines.items():
                if sp.get_visible() and sp.get_linewidth() < 0.8:
                    out.append(f"thin axis line ({sp.get_linewidth():g} pt) on {side}")
        for t in ax.texts:
            add_text(t, ax)
        legends = [c for c in ax.get_children() if type(c).__name__ == "Legend"]
        for leg in legends:
            blocks.append(("legend", leg.get_window_extent(renderer), ax))
            for t in leg.get_texts():
                add_text(t)

    for t, b, ax in texts:
        name = repr(t.get_text()[:30])
        if b.x0 < canvas.x0 - 1 or b.y0 < canvas.y0 - 1 or b.x1 > canvas.x1 + 1 or b.y1 > canvas.y1 + 1:
            out.append(f"text cut off at the figure edge: {name}")
        if t.get_fontsize() < 5:
            out.append(f"text below 5 pt: {name}")
        if ax is not None:
            blocks.append((f"text {name}", b, ax))
    for (t1, b1, _), (t2, b2, _) in combinations(texts, 2):
        w = min(b1.x1, b2.x1) - max(b1.x0, b2.x0)
        h = min(b1.y1, b2.y1) - max(b1.y0, b2.y0)
        if w > 1 and h > 1:
            out.append(f"overlapping text: {t1.get_text()[:30]!r} and {t2.get_text()[:30]!r}")

    for ax in axes:
        points = []
        for c in ax.collections:
            if c.get_visible() and len(c.get_offsets()) and type(c).__name__ == "PathCollection":
                points.append(c.get_offset_transform().transform(np.ma.filled(c.get_offsets(), np.nan)))
        for ln in ax.lines:
            if ln.get_visible() and ln.get_marker() not in ("None", None, "", " "):
                points.append(ln.get_transform().transform(np.column_stack(ln.get_data())))
        if not points:
            continue
        xy = np.vstack(points)
        for name, b, owner in blocks:
            n = int(((xy[:, 0] > b.x0 - 2) & (xy[:, 0] < b.x1 + 2)
                     & (xy[:, 1] > b.y0 - 2) & (xy[:, 1] < b.y1 + 2)).sum())
            if n:
                out.append(f"{name} covers {n} data points")

    if len(axes) > 1:
        boxes = [inv.transform_bbox(b) for name, b, _ in blocks if name == "legend"]
        for ax in axes:                        # a key beside a panel must not hide the gap under it
            legends = [c for c in ax.get_children() if type(c).__name__ == "Legend"]
            for leg in legends:
                leg.set_in_layout(False)
            boxes.append(inv.transform_bbox(ax.get_tightbbox(renderer)))
            for leg in legends:
                leg.set_in_layout(True)
        blank = _largest_blank(boxes)
        if blank > 0.04:
            out.append(f"blank block of {blank:.0%} of the figure: resize or rearrange panels")

    out = list(dict.fromkeys(out))
    print("audit: clean" if not out else "audit:\n  " + "\n  ".join(out))
    return out


# ==========================================================================
# Statistics helpers  (reuse verbatim)
# ==========================================================================
def stars(p: float) -> str:
    """Significance marker. Feed an ALREADY-CORRECTED p-value."""
    if not np.isfinite(p):
        return "n.s."
    if p < 1e-3:
        return "***"
    if p < 1e-2:
        return "**"
    if p < 5e-2:
        return "*"
    return "n.s."


def bootstrap_mean_samples(
    values: np.ndarray,
    n_boot: int = 2000,
    seed: int = 1,
    batch: int = 250,
) -> np.ndarray:
    """Bootstrap distribution of the mean, batched to bound peak memory.

    Returns the full array of ``n_boot`` resampled means so a caller can draw its
    shape (a box of the bootstrap distribution) rather than only an interval.
    Prefer this over a normal approximation when the data are skewed.
    """
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    n = values.size
    if n == 0:
        return np.array([])
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    done = 0
    while done < n_boot:
        size = min(batch, n_boot - done)
        idx = rng.integers(0, n, size=(size, n))
        means[done : done + size] = values[idx].mean(axis=1)
        done += size
    return means


def bootstrap_ci(
    values: np.ndarray,
    n_boot: int = 2000,
    ci: float = 95.0,
    seed: int = 1,
    batch: int = 250,
) -> tuple[float, float, float]:
    """Mean with a percentile bootstrap CI (see ``bootstrap_mean_samples``)."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return np.nan, np.nan, np.nan
    means = bootstrap_mean_samples(values, n_boot=n_boot, seed=seed, batch=batch)
    lo, hi = np.percentile(means, [(100 - ci) / 2, 100 - (100 - ci) / 2])
    return float(values.mean()), float(lo), float(hi)


def paired_bootstrap_ratio_samples(
    numerator: np.ndarray,
    denominator: np.ndarray,
    n_boot: int = 2000,
    seed: int = 1,
    batch: int = 250,
) -> np.ndarray:
    """Bootstrap distribution of the percent difference of two paired means.

    When the same unit is measured in two conditions, resample over UNITS (rows)
    to keep the pairing intact. Returns the full array of ``n_boot`` resampled
    percent differences so a caller can draw its shape, not only its interval.
    """
    num = np.asarray(numerator, dtype=float)
    den = np.asarray(denominator, dtype=float)
    keep = np.isfinite(num) & np.isfinite(den)
    num, den = num[keep], den[keep]
    n = num.size
    if n == 0:
        return np.array([])
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot, dtype=float)
    done = 0
    while done < n_boot:
        size = min(batch, n_boot - done)
        idx = rng.integers(0, n, size=(size, n))
        out[done : done + size] = (
            num[idx].mean(axis=1) / den[idx].mean(axis=1) - 1.0
        ) * 100.0
        done += size
    return out


def paired_bootstrap_ratio_ci(
    numerator: np.ndarray,
    denominator: np.ndarray,
    n_boot: int = 2000,
    ci: float = 95.0,
    seed: int = 1,
    batch: int = 250,
) -> tuple[float, float, float]:
    """Percent difference of two paired means, with a paired bootstrap CI.

    Point estimate is the ratio of the full-sample means; the interval is a
    percentile interval of the bootstrap distribution.
    """
    num = np.asarray(numerator, dtype=float)
    den = np.asarray(denominator, dtype=float)
    keep = np.isfinite(num) & np.isfinite(den)
    if not keep.any():
        return np.nan, np.nan, np.nan
    out = paired_bootstrap_ratio_samples(num, den, n_boot=n_boot, seed=seed, batch=batch)
    lo, hi = np.percentile(out, [(100 - ci) / 2, 100 - (100 - ci) / 2])
    point = (num[keep].mean() / den[keep].mean() - 1.0) * 100.0
    return float(point), float(lo), float(hi)


# ==========================================================================
# Output
# ==========================================================================
def save_png(fig: plt.Figure, path, dpi: int = 400) -> None:
    """While iterating: audit, then PNG only, at the exact figure size."""
    audit(fig)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    print(f"wrote {path}")


def save_final(fig: plt.Figure, stem, dpi: int = 400) -> None:
    """After the user approves: PNG preview plus vector PDF, same stem."""
    audit(fig)
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    png, pdf = Path(f"{stem}.png"), Path(f"{stem}.pdf")
    fig.savefig(png, dpi=dpi)
    fig.savefig(pdf, dpi=dpi)
    plt.close(fig)
    print(f"wrote {png} + {pdf.name}")
