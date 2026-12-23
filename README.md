# mertskills

Agent skills for scientific work: figures, manuscript prose, peer review and
talks. Each top-level folder is one skill with its own `SKILL.md`.

| Skill | What it does |
|---|---|
| `figure-forge` | Publication-quality matplotlib figures: each panel's message decided before its chart, compact multi-panel layouts with aligned letters, colour-blind-checked palettes, automatic layout checks, and Manhattan and locus zoom plots with credible sets. |
| `paper-prose` | Writes and revises English manuscripts directly in Word: a claim outline kept in step with the manuscript, Nature-style prose without AI tells, tracked changes kept consistent across the paper, and references verified by PMID or DOI. |
| `peer-review` | Writes and checks peer-review reports, reviewer-form answers and Chinese thesis evaluations. |
| `slide-studio` | Academic decks on one fixed template, brief or formal, built from a YAML spec, linted, rendered for QA, and delivered as Google Slides or PowerPoint. |

## Install

Install with [APM](https://microsoft.github.io/apm/) (Agent Package Manager):

```bash
brew install apm
```

Every skill in this repo, for Claude Code, Codex and Antigravity (`agy`):

```bash
apm install -g Jianhua-Wang/mertskills --target claude,codex,agy
```

`-g` installs for your user instead of one project. Each agent gets its own copy:

| Agent | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/` |
| Antigravity | `~/.gemini/config/skills/` |

If `~/.codex/skills` is a link to `~/.claude/skills`, Codex already reads Claude
Code's copy. Leave `codex` out, or Codex lists every skill twice:

```bash
apm install -g Jianhua-Wang/mertskills --target claude,agy
```

One skill only (run it again with another name to add more):

```bash
apm install -g Jianhua-Wang/mertskills --skill slide-studio --target claude,codex,agy
```

To go from single skills to the whole repo, uninstall first, then install every skill.

APM refuses to install over a skill folder or link that it did not create, such
as one from `npx skills` or a link to a clone. Remove that one first.

## Update

Updates come from GitHub, so a change must be pushed first. Then, on each machine:

```bash
apm update -g
```

Add `--dry-run` to see what would change. This covers every package installed with
`apm install -g`, not only this repo. Don't edit the installed copies; edit the
clone and push.

## Uninstall

```bash
apm uninstall -g Jianhua-Wang/mertskills
```

## Developing a skill

```bash
git clone https://github.com/Jianhua-Wang/mertskills.git ~/mertskills
```

Edit in the clone, push, then run `apm update -g`. To try an edit before pushing,
ask the agent to read the skill from the clone, for example
`~/mertskills/slide-studio/SKILL.md`.

## Requirements

- `slide-studio` scripts run with [uv](https://docs.astral.sh/uv/) and declare
  their own dependencies. The scripts in `paper-prose` and `peer-review` run
  with Python 3. `peer-review` also needs PyMuPDF, Pillow, openpyxl and
  python-docx for some file types.
- `figure-forge` needs Python 3 with matplotlib, NumPy and pandas.
- `slide-studio` renders decks for QA with Microsoft PowerPoint on macOS, or
  LibreOffice as a fallback. Its fonts, Arial and DengXian, ship with
  Microsoft Office.
- `slide-studio` delivers to Google Slides by default. It needs the Google Slides
  connector and the `gcloud` CLI, signed in once with
  `gcloud auth login --enable-gdrive-access`.
