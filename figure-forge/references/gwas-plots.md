# Manhattan and locus zoom

Functions are in `scripts/gwas_plots.py`; its docstring lists the input columns.

## Locus zoom

```python
fig, axes = locus_figure({"SuSiE": df1, "ABF+COJO": df2}, genes=genes, chrom=12)
```

One panel per method, ancestry or trait, stacked on one position axis, with a gene
track at the bottom. Pass `{"": df}` for a single panel. Inside a larger figure,
create the other axes first, then call `draw_locus(fig, gs[1:, 0], panels, ...)`.

**What the reader sees**

| Mark | Meaning |
|---|---|
| Filled point | variant at its position and −log10(P), coloured by r² with the lead |
| Red star | lead variant |
| Hollow circle on a point | that variant is in a credible set; one colour per set |
| Two nested circles | the variant is in two sets |
| Dashed line | P = 5 × 10⁻⁸ |

**Rules**

- Circles sit on the P-value points of the method that produced the set. Boss
  rejected a separate credible-set track.
- The same signal keeps the same colour in every panel. Tools number their sets
  independently, so first match sets across tools (shared variants or LD) and give
  matching sets the same `cs` label. Never assume that CS1 of two tools is the same signal.
- r² must be with the lead shown, from the LD reference that matches the data.
  With several ancestries, say in the legend whose LD it is.
- All panels use the same lead and region. Choose the region so that all credible
  sets fit with some margin.
- Default colours are light-to-dark blue, so strong LD stands out and circles stay
  visible. `ld="locuszoom"` gives the familiar LocusZoom colours; circles are
  harder to see on those.
- Up to six sets. With more, show the sets the text discusses or split the locus.
- Genes: usually protein-coding only, same genome build as the variants. In a
  crowded region keep the genes that matter and say so in the legend.
- PIP panel, recombination rate and annotation tracks only when the message needs
  them. Never put recombination rate on a second y axis by default.
- Heed the printed warnings: set members without a P value are not drawn, r² ≠ 1 at
  the lead means the LD belongs to another variant.

**Legend must state:** lead variant, build, LD source, method and coverage of the
credible sets, what the number in brackets counts (variants drawn in the set).

## Manhattan

```python
manhattan(ax, gwas, loci=[(10, 112998590, "TCF7L2"), (9, 22134095, "")])
```

- Two quiet alternating blues; only the loci the paper discusses get the accent
  colour and an italic gene name. Do not name every hit.
- Best as a full-width panel, 45–60 mm tall.
- P values that underflow to 0 are refused: compute −log10(P) from beta/SE and pass
  `mlog10p`.
- If one peak flattens the rest, set `cap=`. Capped variants become triangles on the
  top edge. State the cap in the legend.
- Below P = 1e-5, points that share a pixel are drawn once. Everything above is
  always drawn.
- Points are embedded as an image in the PDF to keep it small; axes and text stay
  editable.
- The nearest gene is only a name for the locus. Do not present it as causal.
