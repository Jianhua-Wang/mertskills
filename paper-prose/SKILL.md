---
name: paper-prose
description: Write, revise, and check English scientific manuscripts (bioinformatics, statistical genetics, genomics) directly in Word, in the clear, calibrated style of Nature and Science papers and without AI tells. Plans each paper as a saved claim outline (a mind map from message to single claims) kept in step with the manuscript, revises .docx files with tracked changes, carries each change through the whole paper so sections stay consistent, and finds, inserts, and verifies references by PMID or DOI so no citation is invented or mismatched, then turns them into live EndNote or Zotero citations when asked. Covers every section from title to figure legends, grammar, numbers and nomenclature, cover letters, and responses to reviewers. Use whenever the user asks to write, polish, edit, shorten, humanize, proofread, or check any part of a paper; add, find, or check citations; says the text sounds like AI or scored high on an AI detector; wants Chinese notes turned into paper English; or whenever you are about to write manuscript text as part of a larger task. Trigger even on terse requests such as "写论文", "润色", "去AI味", "降AI率", "改稿", "改语法", "改写这段", "加引用", "找文献", "查参考文献", "转成 EndNote", "转成 Zotero", "统一插入文献", "列大纲", "改大纲", "polish this".
---

# Paper Prose

Write for the reviewer and the reader: specific claims, visible evidence, plain words. Text that does this also stops sounding like AI. Never plant errors or odd synonyms to fool a detector.

## Guardrails

1. **Never invent science.** No new numbers, sample sizes, P values, methods, or results. Leave a visible placeholder: `[N?]`, `[P?]`, `[detail?]`, `[cite]`.
2. **Never cite from memory.** Every reference is retrieved, read, and checked against its sentence (`references/citations.md`). It stays `[PMID:...]` in the text until the user asks for EndNote or Zotero citations.
3. **Keep the meaning.** If a claim looks wrong or too strong, flag it; don't silently change it.
4. **No finding, no section.** If the point or the evidence is missing, ask one question or outline with placeholders. When writing up an analysis you just ran, take the argument from its results.
5. **Keep manuscripts local.** Send no unpublished text to search engines, detectors, or other services. Literature searches use published concepts and identifiers only.
6. Once per manuscript, remind the user that most journals ask for disclosure of AI assistance.

## Output

- **The outline:** `paper_outline.md`, saved beside `paper.docx` and kept for the life of the paper.
- **New text:** a Word file, written directly. No Markdown draft in between.
- **An existing Word file:** tracked changes in a copy, never a rewrite or a clean version.
- **LaTeX:** edit the `.tex`, keeping commands, citation keys, and math intact.
- **A short passage pasted in chat:** reply in chat.

Follow the section names and order the manuscript or the user already has; this skill sets no journal format. Peer-review reports belong to the `peer-review` skill.

## References

| Read | When |
|---|---|
| `references/outline.md` | Before planning a paper or section, or changing any claim, result, or structure |
| `references/word-revision.md` | Before creating or changing any Word file |
| `references/citations.md` | Before adding, changing, or checking any citation, or turning them into EndNote or Zotero citations |
| `references/sections.md` | Before drafting or revising a whole section |
| `references/language.md` | Whole sections, or when the script reports language problems: tense, grammar, Chinese-L1 traps, numbers, nomenclature |
| `references/ai-tells.md` | Removing AI style from more than a paragraph or two |

## Revise

1. **Read the whole paper** and name the job of the passage: what must it make the reader believe?
2. **Wording or claims?** Either way, list everywhere else the paper mentions what will change. If a claim, result, number, or the order changes, **change the outline first**, let it show what is affected, then change the manuscript to match. If the paper has no outline yet, build one from it.
3. **Fix from the top down:** argument, section, paragraph, evidence, terms, sentences, words. Cut before rephrasing. Leave text that is already fine exactly as it is.
4. **Apply the change and all its consequences together,** as tracked changes. If something is deleted, every mention of it goes or is adjusted too.
5. **Sweep and re-read the whole paper** until nothing contradicts anything else.
6. **Measure once:** `python3 <skill>/scripts/prose_check.py FILE` (`BEFORE AFTER` compares versions). It flags uniform rhythm, stock phrases, overclaims, and language errors. Judge each flag in context, and stop after one or two passes, because repeated polishing flattens the text.
7. **Verify citations** that were added or whose sentence changed, and **check and sync the outline** if there is one.
8. **Report** in the user's language: 3–8 bullets on what changed, what else changed because of it, and what the author must decide or fill in.

## Draft

1. Settle the argument in one sentence: in [system], we show [advance] using [approach], supported by [evidence], within [boundary].
2. Fix one name and one abbreviation per concept, and use them everywhere.
3. Build the outline from coarse to fine, down to single claims with their evidence. Show it as a mind map and agree on it before writing. For a lone paragraph, one line is enough.
4. Write each claim into Word, inserting verified citations as you go.
5. Do steps 5–8 of Revise.

From Chinese notes, extract the propositions first, then rebuild the logic in English instead of translating sentence by sentence.

## Check

Report problems only, most serious first (argument and contradictions before words), each with a quote and a fix. Don't rewrite unless asked.

## Style (target: Nature and Science level)

- **An outsider can follow.** A scientist from another field understands the first paragraph and the point of every section. Explain the idea before naming the method.
- **One paragraph, one point:** a claim, its evidence, and its boundary.
- **Numbers carry the weight.** "From 14 to 6 variants" persuades; "substantially improved" does not. Give the few numbers the argument needs and leave the rest to figures.
- **Short, plain, active.** Common verbs, subject and verb close together, known information first and new information last.
- **Rhythm follows content.** A key result can be one short sentence; a conditional one can run long. Avoid runs of similar length or the same opener.
- **Confidence without hype.** State strong results flatly. Name limits where they matter and say what they do to the conclusion.
- **Logic without scaffolding.** Most sentences need no connector. End paragraphs on content, not a moral.

**Before:** "However, their performance remains limited in non-European populations, highlighting the critical need for more equitable approaches. In this study, we propose a novel framework that leverages multi-ancestry GWAS data to enhance PRS accuracy."

**After:** "Polygenic scores built from European-ancestry GWAS predict disease less accurately in other ancestries [cite]. We developed [Method], which estimates ancestry-specific effects jointly from [K] GWAS. In [cohort], it raised the variance explained for [trait] from [x]% to [y]% in African-ancestry participants."

## Claims

- **Verbs match evidence:** "show" for direct evidence, "suggest" for indirect, "may" for speculation. One hedge per claim.
- **Association is not causation.** GWAS, eQTL, colocalization, TWAS, and most MR support "associated with", "implicates", or "prioritizes", not "causes" or "regulates".
- **"Significant"** only with a named test or threshold.
- **Check every** first, novel, best, unique, comprehensive, always, never, prove.

## Most common AI tells

Stock openers ("In recent years"); -ing tails (", highlighting the..."); "not only X but also Y"; reflexive triplets; closing morals ("These findings underscore..."); vague attribution without a citation; delve, pivotal, crucial, leverage, underscore, showcase, landscape, pave the way; em dashes; coined abbreviations; synonyms rotated for variety.

Keep connectors that carry logic, technical senses (robust regression, novel loci), and "Here we show". A flag is not an error.

## Letters

- **Cover letter:** one page. The main result, why it fits this journal's readers, required confirmations. No superlatives.
- **Response to reviewers:** quote each comment, answer it directly, say what changed and where. Thank each reviewer once. Disagree with evidence. The response, the tracked manuscript, and the rest of the paper must agree.

## Before delivering

- [ ] Nothing invented; every placeholder visible and listed
- [ ] Every citation exists and supports its sentence
- [ ] Every mention of what changed was updated; abstract, results, discussion, legends, and tables agree
- [ ] Outline saved, and `outline.py check` finds nothing unexplained
- [ ] Word edits are tracked; citation fields intact
- [ ] Claims match evidence; one name per concept; tense and number formats consistent
- [ ] No unexplained AI tells, Markdown, or chat residue
