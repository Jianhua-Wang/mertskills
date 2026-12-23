# The outline: the paper's map

A paper is planned and changed at the level of claims, then written. The outline
is a tree from the message of the paper down to single claims, each tied to its
evidence and to the paragraphs that state it. It is a permanent file kept beside
the manuscript: `paper.docx` has `paper_outline.md`. Never treat it as scratch.

`O` is `uv run <skill>/scripts/outline.py`; `T` is `uv run <skill>/scripts/docx_tool.py`.
`O --help` shows the file format.

## What goes in

- `Message:` the paper in one sentence.
- One `##` per section, with the manuscript's own section names.
- Claims from coarse to fine. The lowest level is one point a reader should
  accept, about one paragraph or less. **Stop there.** Sentences, transitions and
  wording belong to the manuscript; repeating them here means writing twice.
- For Results, write what was asked and what was found. For Methods, one line per
  procedure. For the Discussion, one line per argument or limitation.
- Under a claim: `evidence:` (figure, table, analysis), `refs:` (PMID or DOI),
  `see:` (claims elsewhere that repeat it, depend on it, or qualify it), `todo:`.
  `see` is what makes consistency checkable, so link the abstract, the
  Discussion, and the Methods to the results they rest on.
- IDs: a section letter and numbers (`A1`, `I2`, `M3`, `R2.1`, `D4`). Never
  renumber or reuse one; order in the file is order in the paper.

Write claims in the language the user thinks in; the manuscript stays English.
A claim without evidence is marked `todo`, not filled in.

## New paper

1. Collect the results, then build the tree top-down with the user: message,
   sections, claims, evidence. Settle the Results first; the rest follows them.
2. Test it before writing: do the claims add up to the message, does each have
   evidence, is anything there that the message doesn't need?
3. `O map paper_outline.md` draws the mind map. Show it and get agreement.
4. Write from the leaves. Give each paragraph its IDs with `"claims"` in
   `docx_tool.py`; one paragraph may carry several, and one claim may span
   several paragraphs.
5. `O check paper_outline.md paper.docx`, then `O sync`.

## Existing manuscript without an outline

Build one the first time a change goes beyond wording. Read the paper, write the
point of each paragraph as it **is**, not as it should be, group the points into
a tree, and link the paragraphs:
`[{"p": 12, "claims": ["R2.1"]}, ...]` with `T edit`. Links are hidden bookmarks,
not tracked changes. Show the user the tree together with what it reveals:
paragraphs with two points or none, claims without evidence, repeats, gaps in the
argument. Fix those only if the user agrees.

## Changing the paper

| Request | Do |
|---|---|
| Wording, grammar, length, same claims | Edit the manuscript only, then `O sync` |
| A claim, result, number, order, or scope changes | Outline first, below |

1. `O impact paper_outline.md R2.1 --docx paper.docx` lists every claim that is
   tied to it and the paragraphs that state them.
2. Edit the outline: the claim and everything in the impact list that must follow.
   Show the user the changed lines and what they imply. For a small change they
   spelled out themselves, go on without waiting; otherwise get agreement first.
3. Make the tracked changes in the manuscript to match, with the `find` sweep in
   `word-revision.md` for wording the outline doesn't cover.
4. `O check`, fix what it reports, then `O sync`. Update the mind map if one is kept.

**The user edited in Word.** Start every session on a paper with
`O check paper_outline.md paper.docx`. For each `CHANGED`, read the paragraph: if
only the wording moved, sync; if the point moved, tell the user what now differs
and ask which side is right. `UNPLANNED` paragraphs need a claim or a reason to
exist; `UNWRITTEN` claims need text or removal. Don't run `sync` to silence a
report nobody has looked at.

**The outline may be wrong.** When writing shows that the logic doesn't hold, stop
and change the outline with the user instead of bending the text to fit it.
