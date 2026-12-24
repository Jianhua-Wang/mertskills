# Changelog

One version covers every skill in this repo. See [Versions](README.md#versions).

## 1.1.0 - 2026-12-24

- `paper-prose`: `cite_fields.py` turns every `[PMID:...]` and `[DOI:...]` in a
  finished manuscript into live EndNote or Zotero citations and lists the records
  that need a look. Citations stay plain text until you ask for this.
- `paper-prose`: the outline check compares the papers a citation refers to, so
  renumbering no longer counts as a change to the paragraph.
- `paper-prose`: old DOIs that end in `;2` are no longer reported as missing.

## 1.0.0 - 2026-12-23

First tagged release, with four skills:

- `figure-forge`: publication-quality matplotlib figures, with Manhattan and locus
  zoom plots.
- `paper-prose`: English manuscripts written and revised in Word.
- `peer-review`: peer-review reports, reviewer forms and thesis evaluations.
- `slide-studio`: academic slides on one fixed template.
