# Citations: find, insert, verify

A citation is wrong in two ways: the paper does not exist, or it exists but does
not say what the sentence says. The second is more common and harder to notice.
Both count as fabrication.

## Format

Put the identifier in square brackets where the citation belongs, before the
full stop:

- `[PMID:35853082]`, or `[DOI:10.1371/journal.pgen.1010299]` when there is no PMID
- several: `[PMID:35853082; PMID:32865107]`

Use square brackets, not braces: EndNote reads `{...}` as its own temporary
citation. Prefer the PMID, and use one identifier per paper throughout. If the
manuscript already has EndNote or Zotero fields, leave those and use this format
only for new citations.

**Citations stay in this form while the paper is written and reviewed.** The
identifiers are easy to check, move and delete. Turn them into EndNote or Zotero
citations only when the user asks for it, usually once the text is nearly final
(last section). Don't do it, or propose it, after every round.

## Find

`R` is `python3 <skill>/scripts/refs.py`. It queries PubMed, Europe PMC
(including preprints), Crossref and DataCite. No API key is needed.

1. **Never cite from memory.** A remembered paper is a search query. The
   identifier must be copied from a record retrieved in this session.
2. `R search "keywords" --abstracts`. Add `--cited` to find the original or
   standard paper. Europe PMC syntax works: `TITLE:"..."`, `AUTH:"Wang G"`,
   `PUB_YEAR:2020`. Use web search for what these miss, then confirm the
   identifier with `R get`.
3. Choose the source that fits the claim: the original paper for a method or a
   finding, a review only for a broad statement, the published version over the
   preprint, never a retracted paper.
4. Search with published concepts only. Don't send sentences or unpublished
   results from the manuscript.
5. If nothing found supports the claim, leave `[cite]` and tell the author. Don't
   settle for the closest paper.

## Verify: two passes

**Pass 1, when inserting.** Read the abstract, and the full text when the claim
is more specific than the abstract:
`R passages 35853082 "allele flip" "LD mismatch"`. Point to the sentence in the
paper that supports the claim. No such sentence, no citation.

**Pass 2, when the text is finished.** Run `R check paper.docx`. It confirms that
each identifier exists, flags retractions, and prints each citing sentence
beside the record it points to. Judge every pair afresh, from the printed
evidence and not from memory of pass 1. If subagents are available, give this
pass to a fresh one with only the `check` output, since it has no stake in the
choices.

For each pair ask:

- Is it the same subject: organism, population, trait, method?
- Is it the same direction and strength? "Associated" is not "causes".
- Is the number in that paper, with that meaning?
- Did this paper show it, or only cite someone else? Then cite the original.
- In a group citation, does each paper support the sentence?

| Verdict | Action |
|---|---|
| Supported | Keep |
| Partly | Reword the sentence to what the paper shows, or cite another paper |
| Not supported | Remove it, search again, or leave `[cite]` |
| Cannot tell (no abstract or open full text) | Keep only with `[verify citation]` beside it, and list it for the author |

`NOT CHECKED` means a service did not answer. Run it again; don't treat it as
verified or as fake.

`check` reads only `[PMID:...]` and `[DOI:...]`. For citations that already sit
in EndNote or Zotero fields, look up the ones whose sentence changed with
`R search`, and say that the rest were not checked.

**Report** each new citation in one line: claim, paper (first author, year,
identifier), and the supporting finding. List every `[cite]` and
`[verify citation]` left open.

## Turn into EndNote or Zotero citations

Only when the user asks. If they didn't say which program, ask, because one
manuscript cannot hold both. No computer use is needed: `cite_fields.py` writes the
same fields the two programs write, with the full record inside each, so neither
the author nor a co-author needs the papers in a library.

1. **Get the text ready.** Ask the user to accept or reject the tracked changes and
   turn Track Changes off. Run `R check` (pass 2) and settle what it reports. If the
   paper has an outline, `outline.py check` should be clean.
2. **See what needs attention,** without writing anything:

   ```bash
   uv run <skill>/scripts/cite_fields.py paper.docx --to endnote --dry-run
   ```

   PubMed records are complete and match what EndNote itself imports. `CHECK` lists
   the rest: preprints, records from Crossref or DataCite, missing volume or pages,
   titles in capitals, retractions. Compare each with the publisher's page. Crossref
   has misspelt titles of old papers. Put corrections in a JSON file for `--fix`
   (`--help` shows the format), never from memory. If a preprint is now published,
   tell the user; switching to the published version is a new citation to verify.
3. **Convert:**

   ```bash
   uv run <skill>/scripts/cite_fields.py paper.docx --to endnote -o paper_endnote.docx --fix fixes.json
   uv run <skill>/scripts/cite_fields.py paper.docx --to zotero --style nature -o paper_zotero.docx --fix fixes.json
   ```

   Add `--no-space` when the journal prints citations as superscript numbers. If the
   paper has an outline, run `outline.py sync` with the new file. Keep the
   `[PMID:...]` version, which is the one that can still be checked.
4. **The user finishes in Word:** choose the journal's style and click "Update
   Citations and Bibliography" (EndNote tab), or keep Zotero open and click "Refresh"
   (Zotero tab). Until then the citations show as "(Zou 2022)".
5. **Report** the number of citations and papers, every `CHECK` line that is still
   open, and what stayed text: books, websites and software without a PMID or DOI,
   and `[cite]`. The user inserts those by hand in EndNote or Zotero.

**Later changes** go into the converted file. Existing citations show as `[[1: ...]]`
and survive edits (`word-revision.md`). Add new ones as `[PMID:...]`, then run
`cite_fields.py` on that file again: it converts only the new ones, and the next
update renumbers everything.
