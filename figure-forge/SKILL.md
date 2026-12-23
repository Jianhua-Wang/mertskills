---
name: figure-forge
description: Boss's standards and tools for publication-quality scientific figures in matplotlib. Decides each panel's message before its chart type, draws clean panels with nothing hidden, composes compact multi-panel figures with aligned letters, checks colour blindness and layout by script, and has ready-made Manhattan and locus zoom plots with fine-mapping credible sets as hollow circles. Use whenever creating, refining, composing or finalizing a manuscript figure, panel, or its legend — 画图 / 论文图 / 组图 / 改图 / 配色 / Manhattan / 曼哈顿图 / locus zoom / LocusZoom / regional plot / credible set / fine-mapping 图.
---

# Figure Forge

Scientific figures for high-tier journals. This skill is self-contained: for
manuscript figures use its rules, palettes and scripts, not those of general
chart or dashboard skills.

Figure text and code are in **English**. Talk to Boss in **Chinese**.

## 1. Message first, chart second

Before any code, write one line per panel and show Boss:

| Panel | Message (one sentence) | What must stand out | Chart and why |
|---|---|---|---|

- The message is a finding or comparison, not a topic: "Method A finds smaller
  sets", not "set sizes".
- Choose the chart, scale, order, colour and size that make the highlighted thing
  the first thing seen. If the usual chart hides it, choose another.
- A panel with two messages becomes two panels. A panel with none is dropped.
- When the request already fixes the panel and its message, state the line and go on.

## 2. Workflow

1. Agree the panel table above.
2. Get the data. Draw from saved panel-input tables, such as
   `panel_inputs/fig2a.tsv`. If they need remote compute, extract them there
   first. Never invent, simulate or approximate a value.
3. Copy `scripts/figstyle.py` (and `scripts/gwas_plots.py` if needed) beside the
   figure scripts. If the project already has a style module, use that one. Set
   its palette block.
4. Write **one function per panel** that draws into the axes it is given. Render
   each panel alone until its message is clear.
5. Compose (section 5).
6. `save_png` runs `audit`, which reports covered data, overlapping or cut text,
   tiny text, thin axes and large blanks. Fix what it reports, then open the PNG
   and look. The audit cannot judge whether the message is clear.
7. Show Boss PNGs until he says 定稿. Only then `save_final` (PNG + PDF).
8. Update the legend, in-text numbers and `Fig. Nx` references (section 7), then
   `add_worklog` on the botnote task and mark it done.

`scripts/example.py` is a complete worked figure; `assets/example_figure.png` is
what it draws.

## 3. Every panel

- **Nothing is hidden.** No text, key or marker sits on data, and important marks
  are drawn last. For crowded points, make them smaller, order them so that the
  subject is on top, or change the chart. Keys go in an empty corner or beside
  the panel.
- **Axes are solid:** 1 pt spines and ticks in dark ink. Only left and bottom
  spines, no gridlines.
- **No small explanatory text by default.** No notes, sample sizes, P values,
  method names or takeaways written inside the panel; they go in the legend. Keep
  only axis labels, category names, keys, and names of things the text discusses.
  Add more only when Boss asks or the panel cannot be read without it.
- **Shortest clear label.** "Fold enrichment", not "Fold enrichment vs. genome
  background". Percent axes show %.
- **Subject strong, controls grey.**
- **Text is dark ink,** never a series colour.
- Threshold and zero lines all use `reference_line`.
- Text 7–8 pt at printed size. Nature allows 5–7 pt: `apply_rc(7, 6)`.
- If Boss cannot tell what a panel says, redesign it; don't explain it.

## 4. Colour

- One colour means one thing in the whole paper. Two unrelated things never share one.
- Take colours from `assets/palettes.json`; look at `assets/palettes.png` first.
  It holds 20 categorical, 7 sequential and 6 diverging palettes, most collected
  from published figures in Plottie. Offer Boss two or three that suit the
  message when the paper has no palette yet.
- Categories: distinct hues. Ordered values: one hue, light to dark. Values around
  a midpoint: diverging, with the neutral colour exactly at that midpoint.
- Check the colours used together:
  `python scripts/check_palette.py "#B45F3D,#355C7D,#8C949C"` or `--name bright-5`.
  Fix every FAIL. For a WARN, add a marker shape, dash or direct label.
- More than six categories: group, facet or label directly instead of adding hues.

## 5. Composing a multi-panel figure

Every panel must first work alone. Then lay out the whole figure:

- **Redraw, don't paste.** Call the panel functions on the axes of one figure at
  its final size (`new_figure("double", 165)`). Never assemble PNGs or scale
  finished panels: text and lines would end up different sizes.
- **Proportions are free.** A panel's stand-alone shape does not carry over. Give
  each the shape its data needs here: long series wide, a few categories narrow,
  many rows tall, the main result largest. Set them with
  `grid(fig, width_ratios, height_ratios)`, and let panels span rows or columns.
- **Full and compact.** Panels fill the rectangle, with even gaps just large
  enough for labels. For a blank area, first change ratios, then rearrange, then
  reduce the figure height. Do not fill it with decoration.
- **Re-check each message** after resizing: tick count, point size and key position
  often need to change.
- **Align.** Panels in a row share top and bottom edges, panels in a column share
  left edges, unless spanning.
- **Letters last.** `panel_letters(fig, {"a": ax1, "b": [ax2, ax3], ...})` puts
  letters of one row at exactly the same height and letters of one column at the
  same x. Bold, lowercase.
- Small multiples share scales, one axis label and one key.
- Nature widths are 89, 120–136 and 183 mm. For another journal, look up its
  guide and pass the width in mm.

## 6. Manhattan and locus zoom

Use `scripts/gwas_plots.py`; read `references/gwas-plots.md` before the first one.
Boss's locus zoom: points at −log10(P) coloured by r² with the lead, the lead as a
red star, and fine-mapping **credible sets as hollow circles on those same points**,
never as a separate track.

## 7. Honest data, synced text

- Show uncertainty where the claim depends on it, and say in the legend what it is.
- Choose the statistic from the data: distribution, ties, pairing, dependence and
  sample size. Keep pairs paired. Correct for multiple tests, and draw stars only
  from corrected P values. Compare units of unequal size only after normalizing.
- Say in the legend when an axis is cut or capped, or points are left out.
- After locking, recompute every number and N in the legend and text from the
  panel-input tables. Panels with different filters have different N.
- Update every `Fig. Nx` reference when panels move.
- Drafts go in `draft/`. Ask Boss before replacing a final figure.

## Before locking

Go through `references/prelock_checklist.md`.
