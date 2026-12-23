# Pre-lock checklist

Any "no" sends the figure back to PNG iteration.

**Message**
- [ ] Each panel has one message, and it is the first thing seen.
- [ ] The panel still says it at its size in the composed figure.

**Clean**
- [ ] `audit` is clean, or each remaining line is explained to Boss.
- [ ] PNG opened and looked at: nothing covers data, nothing collides or is cut.
- [ ] No explanatory small text that Boss did not ask for.
- [ ] Axis lines 1 pt; no top or right spine; no gridlines.

**Colour**
- [ ] One colour, one meaning, across all figures of the paper.
- [ ] `check_palette.py` has no FAIL; every WARN has a shape, dash or label.

**Layout**
- [ ] Final width in mm for the journal; panels redrawn, not pasted or scaled.
- [ ] No large blank area; gaps even; ratios chosen for this figure.
- [ ] Letters in one row at the same height, in one column at the same x.

**Data**
- [ ] Statistic, correction and uncertainty suit the data and are in the legend.
- [ ] Every number and N matches the panel-input table.
- [ ] Capped axes, dropped points and missing values are stated in the legend.

**After Boss says 定稿**
- [ ] `save_final` run; bold text is bold in the PDF.
- [ ] Final files replaced only with Boss's approval.
- [ ] Legend, numbers and `Fig. Nx` references updated.
- [ ] botnote: `add_worklog`, then task `done`.
