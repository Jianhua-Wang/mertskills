# mertskills

Agent skills for scientific work: figures, manuscript prose, peer review and
talks. Each top-level folder is one skill with its own `SKILL.md`.

| Skill | What it does |
|---|---|
| `figure-forge` | Publication-quality matplotlib figures: each panel's message decided before its chart, compact multi-panel layouts with aligned letters, colour-blind-checked palettes, automatic layout checks, and Manhattan and locus zoom plots with credible sets. |
| `paper-prose` | Writes and revises English manuscripts directly in Word: a claim outline kept in step with the manuscript, Nature-style prose without AI tells, tracked changes kept consistent across the paper, and references verified by PMID or DOI, then converted to live EndNote or Zotero citations on request. |
| `peer-review` | Writes and checks peer-review reports, reviewer-form answers and Chinese thesis evaluations. |
| `slide-studio` | Academic decks on one fixed template, brief or formal, built from a YAML spec, linted, rendered for QA, and delivered as Google Slides or PowerPoint. |

## Install

Install with [APM](https://microsoft.github.io/apm/) (Agent Package Manager):

```bash
brew install apm
```

Every skill in this repo, for Claude Code, Codex and Antigravity (`agy`):

```bash
apm install -g 'Jianhua-Wang/mertskills#^1.0.0' --target claude,codex,agy
```

`#^1.0.0` follows the newest 1.x release; see [Versions](#versions). `-g` installs
for your user instead of one project. Each agent gets its own copy:

| Agent | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/` |
| Antigravity | `~/.gemini/config/skills/` |

If `~/.codex/skills` is a link to `~/.claude/skills`, Codex already reads Claude
Code's copy. Leave `codex` out, or Codex lists every skill twice:

```bash
apm install -g 'Jianhua-Wang/mertskills#^1.0.0' --target claude,agy
```

One skill only (run it again with another name to add more):

```bash
apm install -g 'Jianhua-Wang/mertskills#^1.0.0' --skill slide-studio --target claude,codex,agy
```

To go from single skills to the whole repo, uninstall first, then install every skill.

APM refuses to install over a skill folder or link that it did not create, such
as one from `npx skills` or a link to a clone. Remove that one first.

## Update

Updates come from tagged releases on GitHub. On each machine:

```bash
apm update -g
```

`apm outdated -g` shows whether a newer release exists, and `--dry-run` shows what
an update would change. An update covers every package installed with
`apm install -g`, not only this repo. Don't edit the installed copies; edit the
clone and make a release.

## Versions

All skills share one version, set by a git tag such as `v1.0.0`. Changes are listed
in [CHANGELOG.md](CHANGELOG.md).

| Release | When |
|---|---|
| Patch, `1.0.1` | Typos and script fixes |
| Minor, `1.1.0` | New features or changed rules |
| Major, `2.0.0` | A skill renamed or removed, or an incompatible change |

`#^1.0.0` never moves to 2.x on its own. To stay on one release, install
`'Jianhua-Wang/mertskills#v1.0.0'` instead.

## Uninstall

```bash
apm uninstall -g Jianhua-Wang/mertskills
```

## Developing a skill

```bash
git clone https://github.com/Jianhua-Wang/mertskills.git ~/mertskills
```

Edit in the clone and push. Installed copies don't change until a release is tagged.
To try an edit before that, ask the agent to read the skill from the clone, for
example `~/mertskills/slide-studio/SKILL.md`.

To release, add the version to `CHANGELOG.md`, commit and push, then tag that commit:

```bash
git tag -a v1.1.0 -m "v1.1.0"
git push origin v1.1.0
apm update -g
```

Don't add an `apm.yml` with the version to the repo root: with the skills in
top-level folders, APM then installs none of them.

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
