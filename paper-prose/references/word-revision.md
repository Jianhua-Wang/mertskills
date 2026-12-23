# Word files: drafting, tracked changes, consistency

The Word file is the manuscript. Write into it directly; don't draft in Markdown
and convert, and never regenerate a `.docx` that already exists, because that
destroys the author's edits, comments and citation fields.

`T` below is `uv run <skill>/scripts/docx_tool.py`. `T --help` gives the full
edit format.

## New document

Write the blocks to a JSON file in a scratch folder and run
`T new manuscript.docx --from blocks.json`. From then on, change it with `edit`.

## Revising an existing document

1. **Read all of it:** `T show paper.docx`. This prints numbered paragraphs,
   pending changes as if accepted, and the comments. Even a one-line request
   needs the whole paper read once, or the next step is guesswork.
2. **Map the impact before editing** (below). If the paper has an outline, start
   from `outline.py impact` (`outline.md`); the search here catches the rest.
3. **Write one edit list** holding the requested change and every change that
   follows from it, then:

   ```bash
   T edit paper.docx --edits edits.json -o paper_revised.docx
   ```

   Every edit is a tracked change under the name "Jianhua" (the default; don't
   change it unless asked), so each one can be accepted or rejected. Comments
   carry the same name, so the report must list the ones you added. Prefer `old`/`new` for small changes. For a later round,
   edit the revised file and write it back with `--force`; earlier changes stay
   pending.
4. **Sweep, then re-read** (below).
5. **Report** what was asked, what else changed because of it, and what is left
   for the author to decide.

Rules:

- Citations from EndNote or Zotero show as `[[1: (Smith, 2020)]]`. Keep the
  marker and the live field survives. Use `drop` only when the citation should
  go. Never edit manuscript files with other tools that rewrite paragraphs: they
  destroy these fields for good.
- "Locked" paragraphs (bibliography, table of contents) are generated. The
  author refreshes them in Word.
- Text in footnotes, headers and text inside images cannot be edited with the
  tool. `find` reports notes and headers; tell the author what to change there.
- Leave comments by others in place. Answer one with a `comment` on the same
  paragraph.
- If the file is open in Word, ask the author to save and close it first.

## Consistency: every change has consequences

A change in one place is finished only when the whole paper agrees with it.
Contradictions between sections are the most common damage a revision does.

**Before editing,** name what changes (a result, number, method, dataset, term,
claim, figure) and list how the paper refers to it: full name, abbreviation,
synonyms, its figure and table, its numbers, and words such as "both", "three
analyses", "as described above". Then search for all of them at once:

```bash
T find paper.docx "MR-?Egger" "pleiotropy" "sensitivity anal" "Fig(ure|\.) 4" "three (methods|analyses)"
```

| Change | Also check |
|---|---|
| **Analysis or result removed** | Its Methods, abstract and Introduction preview, Discussion, figure, table and legend, supplement, its limitations, software and data statements; references cited only there |
| **Item removed or added** | Counts ("four cohorts", "First... Second..."), "both", "respectively" lists, figure, table and equation numbers |
| **Number changed** | Abstract, text, tables, legends; percentages, fold changes and totals computed from it; adjectives that depended on it ("most", "nearly half") |
| **Term or name changed** | Everywhere, including headings, legends, table headers and abbreviations |
| **Claim weakened or strengthened** | Title, abstract, headings, end of the Introduction, Discussion, conclusion |
| **Text moved or cut** | Abbreviations defined there, "above/below", first citation of figures, transitions on both sides |
| **Method detail changed** | Results that quote it, legends (n, test, error bars), sample sizes, the supplement |

Decide each hit: change it, or leave it for a reason. Put the changes that
clearly follow into the same edit list. When a consequence is the author's
decision (dropping a whole figure, a conclusion that no longer holds), don't
make it silently: add a `comment` there and list it in the report.

**After editing,** run the same `find` on the revised file. Every remaining hit
needs a reason. Then read `T show` from start to end, checking that the abstract,
Results, Discussion and legends still tell the same story with the same numbers,
and that nothing refers to something that is gone. If that turns up another
change, repeat until a full read finds nothing.
