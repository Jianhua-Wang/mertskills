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

Install with the [`skills`](https://www.npmjs.com/package/skills) CLI (needs
Node.js). `-g` installs for your user instead of one project, and each `-a`
adds an agent. The commands below install for both Claude Code and Codex: one
copy goes to `~/.agents/skills/`, and each agent gets a symlink to it, in
`~/.claude/skills/` and `~/.codex/skills/`.

One skill:

```bash
npx skills add Jianhua-Wang/mertskills --skill slide-studio -g -a claude-code -a codex -y
```

Every skill in this repo:

```bash
npx skills add Jianhua-Wang/mertskills --skill '*' -g -a claude-code -a codex -y
```

For one agent only, drop the other `-a`. To see what the repo offers without
installing anything, run `npx skills add Jianhua-Wang/mertskills --list`.

## Update

Updates come from GitHub, so a change reaches other machines only after it is
pushed. Claude Code and Codex share one copy, so one update covers both.

To update every skill from this repo, run the install command again:

```bash
npx skills add Jianhua-Wang/mertskills --skill '*' -g -a claude-code -a codex -y
```

It replaces each installed skill with the version on GitHub and installs any
skill added to the repo since. Edits made to an installed copy are lost.

To update one skill:

```bash
npx skills update slide-studio -g
```

`npx skills update -g` with no name updates every global skill on the machine,
including skills from other repos. It does not install skills that are new to
this repo.

## Developing a skill

On the machine where you edit the skills, link the clone into each agent's
skill folder so edits take effect at once:

```bash
git clone https://github.com/Jianhua-Wang/mertskills.git ~/mertskills
```

```bash
ln -s ~/mertskills/slide-studio ~/.claude/skills/slide-studio
```

```bash
ln -s ~/mertskills/slide-studio ~/.codex/skills/slide-studio
```

A linked skill updates with `git pull`, not `npx skills update`. Don't install
the same skill both ways on one machine: the install command repoints the link
at its own copy, so edits in the clone stop taking effect.

## Requirements

- `slide-studio` scripts run with [uv](https://docs.astral.sh/uv/) and declare
  their own dependencies. The scripts in `paper-prose` and `peer-review` run
  with Python 3. `peer-review` also needs PyMuPDF, Pillow, openpyxl and
  python-docx for some file types.
- `slide-studio` renders decks for QA with Microsoft PowerPoint on macOS, or
  LibreOffice as a fallback. Its fonts, Arial and DengXian, ship with
  Microsoft Office.
- `slide-studio` delivers to Google Slides by default. It needs the Google Slides
  connector and the `gcloud` CLI, signed in once with
  `gcloud auth login --enable-gdrive-access`.
