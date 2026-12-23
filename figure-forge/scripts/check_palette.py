#!/usr/bin/env python3
"""Check a categorical palette for a figure printed on white. No dependencies.

    python check_palette.py "#355C7D,#B45F3D,#8C949C"
    python check_palette.py --name plottie-1          # from assets/palettes.json
    python check_palette.py --list

Every pair is compared, because any two series can end up side by side.
Distances are OKLab x 100.

  FAIL  two colours too close in normal vision (< 12)
  FAIL  two colours too close for red- or green-blind readers (< 6)
  FAIL  a colour nearly invisible on white (contrast < 1.5)
  WARN  colour-blind distance 6-10: also use a marker shape, dash or direct label
  WARN  contrast on white < 3: fine for filled areas, too weak for thin lines/points
  WARN  same grey when printed in black and white: also use a shape, dash or label

Exit status 1 if anything FAILs. Not for sequential maps, where neighbours are
meant to be close.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

NORMAL_FAIL, CVD_FAIL, CVD_WARN = 12.0, 6.0, 10.0
CONTRAST_FAIL, CONTRAST_WARN, GREY_WARN = 1.5, 3.0, 6.0
PALETTES = Path(__file__).resolve().parent.parent / "assets" / "palettes.json"

# Machado et al. 2009, severity 1.0, applied to linear RGB
CVD = {
    "red-blind": ((0.152286, 1.052583, -0.204868),
                  (0.114503, 0.786281, 0.099216),
                  (-0.003882, -0.048116, 1.051998)),
    "green-blind": ((0.367322, 0.860646, -0.227968),
                    (0.280085, 0.672501, 0.047413),
                    (-0.011820, 0.042940, 0.968881)),
}


def linear(hex_colour: str) -> tuple[float, ...]:
    h = hex_colour.strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
        raise ValueError(f"not a #RRGGBB colour: {hex_colour!r}")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def simulate(rgb, kind):
    return tuple(min(1.0, max(0.0, sum(m * v for m, v in zip(row, rgb)))) for row in CVD[kind])


def oklab(rgb):
    r, g, b = rgb
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def luminance(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def distance(a, b):
    return 100 * sum((x - y) ** 2 for x, y in zip(oklab(a), oklab(b))) ** 0.5


def check(colours: list[str]) -> dict:
    """Return {'fail': [...], 'warn': [...], 'normal': min, 'cvd': min}."""
    rgb = [linear(c) for c in colours]
    fail, warn, normal_all, cvd_all = [], [], [], []
    for c, v in zip(colours, rgb):
        contrast = 1.05 / (luminance(v) + 0.05)
        if contrast < CONTRAST_FAIL:
            fail.append(f"{c}: contrast on white {contrast:.1f}, nearly invisible")
        elif contrast < CONTRAST_WARN:
            warn.append(f"{c}: contrast on white {contrast:.1f}, use for fills, not thin marks")
    for i, j in itertools.combinations(range(len(rgb)), 2):
        pair = f"{colours[i]} / {colours[j]}"
        normal = distance(rgb[i], rgb[j])
        by_kind = {k: distance(simulate(rgb[i], k), simulate(rgb[j], k)) for k in CVD}
        kind = min(by_kind, key=by_kind.get)
        cvd = by_kind[kind]
        normal_all.append(normal)
        cvd_all.append(cvd)
        if normal < NORMAL_FAIL:
            fail.append(f"{pair}: too similar in normal vision ({normal:.1f})")
        if cvd < CVD_FAIL:
            fail.append(f"{pair}: too similar when {kind} ({cvd:.1f})")
        elif cvd < CVD_WARN:
            warn.append(f"{pair}: close when {kind} ({cvd:.1f}), add a non-colour cue")
        greys = [oklab((luminance(v),) * 3)[0] * 100 for v in (rgb[i], rgb[j])]
        if abs(greys[0] - greys[1]) < GREY_WARN:
            warn.append(f"{pair}: same grey in black-and-white print, add a non-colour cue")
    return {"fail": fail, "warn": warn,
            "normal": min(normal_all, default=100.0), "cvd": min(cvd_all, default=100.0)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("colours", nargs="?", help='comma-separated, e.g. "#355C7D,#B45F3D"')
    ap.add_argument("--name", help="a categorical palette in assets/palettes.json")
    ap.add_argument("--list", action="store_true", help="list the palettes in assets/palettes.json")
    a = ap.parse_args()
    if a.list or a.name:
        data = json.loads(PALETTES.read_text())
        if a.list:
            for kind, group in data.items():
                for name, p in group.items():
                    print(f"{kind:12} {name:16} {' '.join(p['colors'])}")
            return 0
        if a.name not in data["categorical"]:
            ap.error(f"no categorical palette {a.name!r}; see --list")
        colours = data["categorical"][a.name]["colors"]
    elif a.colours:
        colours = [c.strip() for c in a.colours.split(",") if c.strip()]
    else:
        ap.error("give colours, --name or --list")
    try:
        r = check(colours)
    except ValueError as e:
        ap.error(str(e))
    for level in ("fail", "warn"):
        for line in r[level]:
            print(f"{level.upper()}  {line}")
    print(f"{'FAIL' if r['fail'] else 'PASS'}: {len(colours)} colours, closest pair "
          f"{r['normal']:.1f} normal / {r['cvd']:.1f} colour-blind")
    return 1 if r["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
