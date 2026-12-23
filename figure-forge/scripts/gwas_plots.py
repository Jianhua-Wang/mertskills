"""Manhattan and locus zoom panels. Copy next to figstyle.py.

    fig, axes = locus_figure({"SuSiE": df1, "ABF+COJO": df2}, genes=genes, chrom=12)
    axes = draw_locus(fig, gs[1, 0], {"SuSiE": df1})      # inside a larger figure
    manhattan(ax, gwas, loci=[(10, 112998590, "TCF7L2")])

Locus table, one row per variant:
    pos      base-pair position
    p        P value, or mlog10p = -log10(P) when P underflows to 0
    r2       LD r2 with the lead variant
    cs       credible set: empty, 1, "CS1", or "1,2" for a variant in two sets
Gene table: name, start, end, strand ("+"/"-"), optional exons [(start, end), ...]
GWAS table: chrom, pos, and p or mlog10p.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from matplotlib.gridspec import GridSpecFromSubplotSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator

import figstyle as S

GWS = -np.log10(5e-8)
LD_LABELS = ["< 0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "≥ 0.8"]
LD_COLORS = {
    # light to dark in one hue: strong LD stands out, ring colours stay free
    "blues": ["#C9D3DE", "#9FBBD6", "#6A9AC8", "#3873AE", "#123F75"],
    # the colours of the LocusZoom website
    "locuszoom": ["#357EBD", "#46B8DA", "#5CB85C", "#EEA236", "#D43F3A"],
}
LD_MISSING = "#E3E3E3"
LEAD_COLOR = "#E3211C"
CS_COLORS = ["#E66100", "#009E73", "#111111", "#E0A800", "#5C3317", "#006D4F"]  # distinct from each other and from the blues


def _mlog10p(df: pd.DataFrame, what: str) -> np.ndarray:
    if "mlog10p" in df:
        return df["mlog10p"].to_numpy(float)
    p = df["p"].to_numpy(float)
    if (p <= 0).any():
        raise ValueError(f"{what}: {(p <= 0).sum()} P values are 0 (underflow). "
                         "Give mlog10p computed from beta/SE instead.")
    return -np.log10(p)


def _cs_labels(value) -> list[str]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []
    parts = [v.strip() for v in re.split(r"[,;|]", str(value))]
    out = []
    for v in parts:
        v = re.sub(r"\.0$", "", v)
        if v and v.lower() not in {"0", "-1", "na", "nan", "none"}:
            out.append(f"CS{v}" if v.isdigit() else v)
    return out


def _natural(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def _locus_panel(ax, df, name, lead, cs_colors, ld, point, region):
    d = df.copy()
    d["_y"] = _mlog10p(d, name)
    d["_cs"] = d["cs"].map(_cs_labels) if "cs" in d else [[] for _ in range(len(d))]
    d = d[d["pos"].between(*region)]
    lost = d["_y"].isna()
    if (n := int(d.loc[lost, "_cs"].map(bool).sum())):
        print(f"WARNING {name}: {n} credible-set variants have no P value and are not drawn")
    d = d[~lost]

    at_lead = d.loc[d["pos"] == lead, "r2"]
    if len(at_lead) and at_lead.notna().any() and at_lead.max() < 0.99:
        print(f"WARNING {name}: r2 at the lead is {at_lead.max():.2f}, not 1. "
              "Is r2 relative to a different variant?")
    if not len(at_lead):
        print(f"WARNING {name}: the lead variant is absent, so no star is drawn")

    # weak LD first, strong LD on top
    colours = np.array(LD_COLORS[ld])
    d = d.sort_values("r2", na_position="first")
    r2 = d["r2"].to_numpy(float)
    c = np.full(len(d), LD_MISSING, dtype=object)
    ok = np.isfinite(r2)
    c[ok] = colours[np.clip((r2[ok] * 5 + 1e-9).astype(int), 0, 4)]
    ax.scatter(d["pos"] / 1e6, d["_y"], s=point, c=list(c), linewidths=0, zorder=2, rasterized=True)

    star = d[d["pos"] == lead].nlargest(1, "_y")
    ax.scatter(star["pos"] / 1e6, star["_y"], s=point * 6, marker="*", c=LEAD_COLOR,
               edgecolors="white", linewidths=0.5, zorder=6)

    # hollow rings on the P-value points; a variant in two sets gets two rings
    sizes = {}
    for x, y, sets in zip(d["pos"] / 1e6, d["_y"], d["_cs"]):
        for k, cs in enumerate(sorted(sets, key=_natural)):
            sizes[cs] = sizes.get(cs, 0) + 1
            ax.scatter(x, y, s=point * (3.0 + 3.6 * k), facecolors="none",
                       edgecolors=cs_colors[cs], linewidths=1.2, zorder=5)
    S.reference_line(ax, GWS)
    ax.set_ylim(0, max(d["_y"].max() * 1.10, GWS * 1.15))
    ax.set_xlim(region[0] / 1e6, region[1] / 1e6)
    ax.yaxis.set_major_locator(MaxNLocator(4, integer=True))
    S.clean_axis(ax)
    return sizes, d[["pos", "_y"]].to_numpy(float)


def _place_keys(ax, ld_key, cs_key, xy) -> None:
    """Keys go in upper corners that hold no data, else beside the panel."""
    box = ax.get_window_extent()
    pt = ax.figure.dpi / 72
    at = ax.transData.transform(np.column_stack([xy[:, 0] / 1e6, xy[:, 1]]))
    fx, fy = (at[:, 0] - box.x0) / box.width, (at[:, 1] - box.y0) / box.height
    gws = (ax.transData.transform((0, GWS))[1] - box.y0) / box.height

    def free(handles, side):
        w = (max(len(re.sub(r"[$]", "", h.get_label())) for h in handles) * 3.7 + 24) * pt / box.width
        h = (len(handles) * 10.5 + 8) * pt / box.height
        hit = fx > 1 - w - 0.02 if side == "right" else fx < w + 0.04
        return h < 0.95 and not (hit & (fy > 1 - h - 0.03)).any() and not (1 - h - 0.02 < gws < 1)

    def put(handles, side, more=False):
        anchor, loc = {"right": ((1.0, 1.0), "upper right"), "left": ((0.02, 1.0), "upper left"),
                       "outside": ((1.01, 1.0), "upper left")}[side]
        leg = ax.legend(handles=handles, loc=loc, bbox_to_anchor=anchor, borderaxespad=0,
                        handletextpad=0.3, labelspacing=0.3, handlelength=1.2)
        if more:                               # keep this one when the next legend is made
            ax.add_artist(leg)

    both = ld_key + cs_key
    if not both:
        return
    for side in ("right", "left"):
        if free(both, side):
            return put(both, side)
    if ld_key and cs_key:
        for one, two in (("left", "right"), ("right", "left")):
            if free(ld_key, one) and free(cs_key, two):
                put(ld_key, one, more=True)
                return put(cs_key, two)
    put(both, "outside")


def gene_track(ax, genes: pd.DataFrame, region, fontsize: float = 7) -> int:
    """Gene bodies, exons and italic names, packed so that no names collide."""
    fig = ax.figure
    width_in = ax.get_position().width * fig.get_figwidth()
    per_pt = (region[1] - region[0]) / (width_in * 72)
    rows: list[float] = []
    g = genes[(genes["end"] >= region[0]) & (genes["start"] <= region[1])].sort_values("start")
    for r in g.itertuples():
        a, b = max(r.start, region[0]), min(r.end, region[1])
        label = f"{r.name} →" if r.strand == "+" else f"← {r.name}"
        half = 0.32 * fontsize * len(label) * per_pt
        mid = min(max((a + b) / 2, region[0] + half), region[1] - half)
        lo, hi = min(a, mid - half), max(b, mid + half)
        row = next((i for i, end in enumerate(rows) if lo > end + 6 * per_pt), len(rows))
        if row == len(rows):
            rows.append(hi)
        rows[row] = hi
        ax.plot([a / 1e6, b / 1e6], [-row, -row], color=S.INK_SECONDARY, lw=1.0, solid_capstyle="butt")
        for s, e in (getattr(r, "exons", None) or []):
            if e >= region[0] and s <= region[1]:
                ax.add_patch(Rectangle((s / 1e6, -row - 0.14), (e - s) / 1e6, 0.28,
                                       fc=S.INK_SECONDARY, ec=S.INK_SECONDARY, lw=0.4))
        ax.text(mid / 1e6, -row + 0.2, label, ha="center", va="bottom", fontsize=fontsize, style="italic")
    ax.set_ylim(-max(len(rows), 1) + 0.6, 0.85)
    ax.set_xlim(region[0] / 1e6, region[1] / 1e6)
    ax.set_yticks([])
    S.clean_axis(ax)
    ax.spines["left"].set_visible(False)
    return len(rows)


def draw_locus(fig, spec, panels: dict, *, genes=None, chrom=None, lead=None,
               region=None, ld: str = "blues", point: float = 11) -> list:
    """Stacked association panels with credible sets as hollow rings.

    ``panels`` maps a title (method, ancestry, trait) to its table; pass
    {"": df} for one untitled panel. A credible set keeps its colour across panels,
    so give the SAME cs label to sets that represent the same signal. ``lead`` is
    the variant r2 refers to (default: smallest P in the first panel). Keys go in
    an empty corner, or beside the panel when there is none. In a larger figure,
    create the other axes first. Returns the axes, top to bottom.
    """
    first = next(iter(panels.values()))
    if lead is None:
        lead = int(first["pos"].iloc[int(np.nanargmax(_mlog10p(first, "first panel")))])
    if region is None:
        region = (min(d["pos"].min() for d in panels.values()), max(d["pos"].max() for d in panels.values()))
    labels = sorted({cs for d in panels.values() if "cs" in d for v in d["cs"] for cs in _cs_labels(v)},
                    key=_natural)
    if len(labels) > len(CS_COLORS):
        raise ValueError(f"{len(labels)} credible sets but {len(CS_COLORS)} distinct ring colours. "
                         "Show fewer sets, or split the locus.")
    cs_colors = dict(zip(labels, CS_COLORS))

    n = len(panels)
    heights = [1.0] * n + ([0.3] if genes is not None else [])
    inner = GridSpecFromSubplotSpec(len(heights), 1, subplot_spec=spec, height_ratios=heights)
    axes, keys = [], []
    missing = any(d["r2"].isna().any() for d in panels.values())
    for i, (name, df) in enumerate(panels.items()):
        ax = fig.add_subplot(inner[i], sharex=axes[0] if axes else None)
        axes.append(ax)
        sizes, xy = _locus_panel(ax, df, name or "locus", lead, cs_colors, ld, point, region)
        if name:
            ax.set_title(name, loc="left", pad=3)
        cs_key, key = [Line2D([], [], marker="o", ls="", mfc="none", mec=cs_colors[c], mew=1.2, ms=5.5,
                          label=f"{c} ({sizes[c]})") for c in labels if c in sizes], []
        if i == 0:
            key = [Line2D([], [], marker="*", ls="", color=LEAD_COLOR, mec="white", mew=0.4, ms=8, label="Lead")]
            key += [Line2D([], [], marker="o", ls="", color=c, mec="none", ms=4.5, label=f"$r$\u200a² {t}")
                    for c, t in list(zip(LD_COLORS[ld], LD_LABELS))[::-1]]
            if missing:
                key.append(Line2D([], [], marker="o", ls="", color=LD_MISSING, ms=4.5, label="$r$\u200a² missing"))
        keys.append((ax, key, cs_key, xy))
        if i < n - 1 or genes is not None:
            ax.tick_params(labelbottom=False)
        ax.set_ylabel("$-\\log_{10}(P)$")
    if genes is not None:
        axes.append(fig.add_subplot(inner[n], sharex=axes[0]))
    axes[-1].set_xlabel(f"Chromosome {chrom} position (Mb)" if chrom else "Position (Mb)")
    fig.canvas.draw()                          # real sizes, for the keys and gene names
    for args in keys:
        _place_keys(*args)
    if genes is not None:
        fig.canvas.draw()
        rows = gene_track(axes[-1], genes, region)
        inner.set_height_ratios([1.0] * n + [0.15 * rows + 0.06])
    axes[-1].xaxis.set_major_locator(MaxNLocator(5))
    return axes


def locus_figure(panels: dict, *, width="double", panel_mm: float = 38, genes=None, **kw):
    """A stand-alone locus zoom. Returns (fig, axes)."""
    height = panel_mm * len(panels) + (panel_mm * 0.4 if genes is not None else 0) + 12
    fig = S.new_figure(width, height, letters=False)
    return fig, draw_locus(fig, S.grid(fig, [1], [1])[0], panels, genes=genes, **kw)


def _chrom_key(c) -> tuple:
    c = re.sub(r"^chr", "", str(c), flags=re.I).removesuffix(".0").upper()
    c = {"23": "X", "24": "Y", "25": "XY", "26": "MT", "M": "MT"}.get(c, c)
    return (int(c), "") if c.isdigit() else (99, c)


def manhattan(ax, df: pd.DataFrame, *, loci=None, window: int = 500_000,
              colors=("#2F5D8A", "#A9BDD1"), accent="#D55E00", cap: float | None = None,
              point: float = 3) -> None:
    """Genome-wide -log10(P).

    ``loci``: (chrom, pos, label) for the loci the paper talks about. They get the
    accent colour and an italic name; use label "" to colour without naming.
    ``cap``: if a few peaks flatten the rest, clip there; clipped variants become
    triangles on the top edge. State the cap in the legend.
    """
    d = pd.DataFrame({"key": df["chrom"].map({c: _chrom_key(c) for c in df["chrom"].unique()}),
                      "pos": df["pos"].to_numpy(float), "y": _mlog10p(df, "GWAS")}).dropna()
    keys = sorted(d["key"].unique())
    length = d.groupby("key")["pos"].max()
    gap = length.sum() * 0.004
    offset, start = {}, 0.0
    for k in keys:
        offset[k] = start
        start += length[k] + gap
    total = start - gap
    d["x"] = d["pos"] + d["key"].map(offset)
    d["odd"] = d["key"].map({k: i % 2 for i, k in enumerate(keys)})
    top = d["y"].max()
    clipped = d.iloc[0:0]
    if cap and top > cap:
        clipped = d[d["y"] > cap]
        print(f"manhattan: {len(clipped)} variants above {cap:g} drawn as triangles; say so in the legend")
        d.loc[d["y"] > cap, "y"] = np.nan
        top = cap

    # Below P = 1e-5 many points share a pixel: keep one per pixel, all the rest above
    low = d["y"] < 5
    cell = (d["x"] / total * 3000).astype("int64") * 1000 + (d["y"].fillna(0) * 40).astype("int64")
    d = d[~low | ~cell.where(low).duplicated()]
    for i in (0, 1):
        s = d[d["odd"] == i]
        ax.scatter(s["x"], s["y"], s=point, c=colors[i], linewidths=0, rasterized=True, zorder=2)

    names = []
    for chrom, pos, label in loci or []:
        k = _chrom_key(chrom)
        near = lambda t: t[(t["key"] == k) & ((t["pos"] - pos).abs() <= window)]
        hit, over = near(d), near(clipped)
        if hit.empty and over.empty:
            raise ValueError(f"locus {label or pos}: no variant within {window:,} bp on chromosome {chrom}")
        hit = hit[hit["y"] >= 3]
        ax.scatter(hit["x"], hit["y"], s=point * 1.8, c=accent, linewidths=0, zorder=3, rasterized=True)
        if label:
            peak = top if len(over) else hit["y"].max()
            names.append([pos + offset[k], peak, label])
    for i, s in clipped.groupby("odd"):
        in_locus = np.zeros(len(s), bool)
        for chrom, pos, _ in loci or []:
            in_locus |= ((s["key"] == _chrom_key(chrom)) & ((s["pos"] - pos).abs() <= window)).to_numpy()
        ax.scatter(s["x"], np.full(len(s), top), s=point * 6, marker="^",
                   c=np.where(in_locus, accent, colors[i]), linewidths=0, zorder=4, clip_on=False)

    S.reference_line(ax, GWS)
    ax.set_xlim(-gap, total + gap)
    ax.set_ylabel("$-\\log_{10}(P)$")
    ax.set_xlabel("Chromosome")
    ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
    S.clean_axis(ax)
    ax.figure.canvas.draw()
    width_pt = ax.get_position().width * ax.figure.get_figwidth() * 72
    per_pt = total / width_pt
    height_pt = ax.get_position().height * ax.figure.get_figheight() * 72

    # chromosome numbers that fit
    ticks, last = [], -np.inf
    for k in keys:
        mid = offset[k] + length[k] / 2
        text = str(k[0]) if k[1] == "" else k[1]
        half = (len(text) * 2.0 + 1.5) * per_pt
        if mid - half > last:
            ticks.append((mid, text))
            last = mid + half
    ax.set_xticks([t[0] for t in ticks], [t[1] for t in ticks])
    ax.tick_params(axis="x", length=0)

    # names: flat above the peak when they fit, otherwise upright
    names.sort()
    fs = 7
    flat = all(b[0] - a[0] > (len(a[2]) + len(b[2])) * 0.32 * fs * per_pt for a, b in zip(names, names[1:]))
    if names and flat:
        ax.set_ylim(0, top * 1.02 / (1 - (fs + 6) / height_pt))
        for x, y, t in names:
            half = len(t) * 0.32 * fs * per_pt
            ax.annotate(t, (min(max(x, half), total - half), y), xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=fs, style="italic")
    elif names:
        step = (fs + 2.5) * per_pt
        if step * len(names) > total:
            raise ValueError(f"{len(names)} names do not fit; label only the loci the text discusses")
        xs = [n[0] for n in names]
        for _ in range(500):                   # push neighbours apart evenly
            moved = False
            for i in range(len(xs) - 1):
                short = step - (xs[i + 1] - xs[i])
                if short > step * 1e-3:
                    xs[i] -= short / 2
                    xs[i + 1] += short / 2
                    moved = True
            shift = max(0, step / 2 - xs[0]) - max(0, xs[-1] - (total - step / 2))
            xs = [x + shift for x in xs] if shift else xs
            if not moved:
                break
        text_pt = [len(n[2]) * 0.62 * fs + 2 for n in names]
        ymax = top * 1.05
        for _ in range(4):                     # label heights depend on ymax and back
            unit = ymax / height_pt
            bases = []
            for (x, y, t), xt, tall in zip(names, xs, text_pt):
                base = y + (5 if abs(xt - x) < per_pt else 12) * unit
                near = np.sort(d.loc[(d["x"] - xt).abs() < step * 0.6, "y"].dropna().to_numpy())
                for v in near:                 # climb over any taller neighbour
                    if base - 2 * unit < v < base + tall * unit:
                        base = v + 6 * unit
                bases.append(base)
            ymax = max(top * 1.05, max(b + tall * unit for b, tall in zip(bases, text_pt)))
        for (x, y, t), xt, base in zip(names, xs, bases):
            if abs(xt - x) >= per_pt:
                ax.plot([x, xt], [y + 3 * unit, base - 1.5 * unit], color=S.INK_MUTED, lw=0.7, zorder=1)
            ax.text(xt, base, t, rotation=90, ha="center", va="bottom", fontsize=fs, style="italic")
        ax.set_ylim(0, ymax)
    else:
        ax.set_ylim(0, top * 1.05)
    ax.set_yticks([t for t in ax.get_yticks() if 0 <= t <= top * 1.02])
    ax.spines["left"].set_bounds(0, max(top, GWS))
    ax.set_ylabel(ax.get_ylabel(), y=top / ax.get_ylim()[1] / 2)
