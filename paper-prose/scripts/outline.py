# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.2", "lxml>=5"]
# ///
"""Keep a paper's claim outline and its Word manuscript in step.

Usage:
    uv run outline.py check OUTLINE.md [PAPER.docx]        structure, coverage, drift
    uv run outline.py impact OUTLINE.md ID [ID ...] [--docx PAPER.docx]
    uv run outline.py map OUTLINE.md [-o MAP.html]         mind map for the browser
    uv run outline.py sync OUTLINE.md PAPER.docx           record that the two now agree

Format:
    # Working title
    Message: the paper in one sentence

    ## Results
    - R2 Joint analysis gives smaller credible sets
      - R2.1 Median size falls from [a] to [b] in simulations
        - evidence: Fig. 2a; Supplementary Table 3
        - refs: PMID:35853082
        - see: A1, D1
        - todo: rerun with 5 causal variants

IDs never change once given, even when claims move or are deleted. `see` works in
both directions. `sync` stores a fingerprint of every linked paragraph in a comment
at the end of the outline, so `check` can tell which ones were edited since.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docx_tool as W  # noqa: E402

ID = r"[A-Z]+\d*(?:\.\d+)*"
ITEM = re.compile(rf"^(\s*)[-*] ({ID})[:.]?\s+(.*)$")
ATTR = re.compile(r"^\s*[-*] (evidence|refs|see|todo)\s*:\s*(.*)$", re.I)
SYNC = re.compile(r"\n*<!-- sync\b(.*?)-->\s*$", re.S)
MIN_WORDS = 12         # shorter untagged paragraphs are captions, labels and the like


@dataclass
class Claim:
    id: str
    text: str
    section: str
    indent: int
    parent: str | None = None
    attrs: dict[str, list[str]] = field(default_factory=dict)


def split(v: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,；，]", v) if x.strip()]


def load(path: Path) -> tuple[str, str, dict[str, Claim], dict[str, str], list[str]]:
    raw = path.read_text(encoding="utf-8")
    m = SYNC.search(raw)
    marks = dict(x.split("=", 1) for x in m.group(1).split()) if m else {}
    title = message = section = ""
    claims: dict[str, Claim] = {}
    stack: list[Claim] = []
    errors = []
    for n, line in enumerate(SYNC.sub("", raw).splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("<!--"):
            continue
        if line.startswith("## "):
            section, stack = line[3:].strip(), []
        elif line.startswith("# "):
            title = line[2:].strip()
        elif line.lower().startswith("message:"):
            message = line.split(":", 1)[1].strip()
        elif a := ATTR.match(line):
            if stack:
                key = a.group(1).lower()
                vals = [a.group(2).strip()] if key == "todo" else split(a.group(2))
                stack[-1].attrs.setdefault(key, []).extend(v for v in vals if v)
            else:
                errors.append(f"line {n}: attribute before any claim")
        elif c := ITEM.match(line):
            indent = len(c.group(1).expandtabs(4))
            while stack and stack[-1].indent >= indent:
                stack.pop()
            cl = Claim(c.group(2), c.group(3).strip(), section, indent, stack[-1].id if stack else None)
            if cl.id in claims:
                errors.append(f"line {n}: {cl.id} is used twice")
            claims[cl.id] = cl
            stack.append(cl)
        else:
            errors.append(f"line {n}: not a claim with an ID, nor an attribute: {line.strip()[:60]}")
    for c in claims.values():
        errors += [f"{c.id}: see {s} does not exist" for s in c.attrs.get("see", []) if s not in claims]
    return title, message, claims, marks, errors


@dataclass
class Para:
    n: int
    text: str
    ids: list[str]
    body: bool


def manuscript(path: Path) -> list[Para]:
    doc = W.Document(str(path))
    paras = W.paragraphs(doc.element.body)
    lock = W.locked(paras)
    out = []
    refs = False
    for i, p in enumerate(paras, 1):
        units = W.read_units(p)
        # a citation counts as the papers it cites, not as the number it happens to show
        papers = {u.num: "; ".join(ids) for u in units if u.kind == "object" and (ids := W.cited(u.els))}
        text = re.sub(r"\[\[(\d+): (.*?)\]\]", lambda m: f"[{papers[int(m[1])]}]" if int(m[1]) in papers else m[2],
                      W.to_markup(units)).strip()
        if not text:
            continue
        style = W.style_name(doc, p)
        head = bool(re.match(r"heading|title|subtitle|caption|toc|bibliography", style, re.I))
        if head:
            refs = bool(re.match(r"references|bibliography|literature cited", text.strip("*"), re.I))
        table = any(W.local(a) == "tc" for a in p.iterancestors())
        out.append(Para(i, text, W.claims_of(p), not (head or refs or table or i in lock)))
    return out


def fingerprints(paras: list[Para]) -> dict[str, str]:
    """Per claim, so moving a paragraph is not a change but rewording it is."""
    text: dict[str, list[str]] = {}
    for p in paras:
        for i in p.ids:
            text.setdefault(i, []).append(re.sub(r"\s+", " ", p.text))
    return {i: hashlib.sha1("\n".join(t).encode()).hexdigest()[:10] for i, t in text.items()}


def short(s: str, n: int = 110) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


def cmd_check(args) -> int:
    title, message, claims, marks, errors = load(args.outline)
    if not message:
        errors.append("no 'Message:' line: the paper has no one-sentence point yet")
    parents = {c.parent for c in claims.values()}
    leaves = [c for c in claims.values() if c.id not in parents]
    for e in errors:
        print("ERROR", e)
    for c in leaves:
        if c.section.lower().startswith("result") and not c.attrs.get("evidence"):
            print(f"NOTE  {c.id} has no evidence: {short(c.text)}")
    for c in claims.values():
        for t in c.attrs.get("todo", []):
            print(f"TODO  {c.id}: {t}")
    if args.docx:
        paras = manuscript(args.docx)
        used = {i for p in paras for i in p.ids}
        for c in leaves:
            if c.id not in used:
                print(f"UNWRITTEN  {c.id} has no paragraph: {short(c.text)}")
        for p in paras:
            for i in p.ids:
                if i not in claims:
                    print(f"ORPHAN     [{p.n}] carries {i}, which is not in the outline: {short(p.text)}")
            if p.body and not p.ids and len(p.text.split()) >= MIN_WORDS:
                print(f"UNPLANNED  [{p.n}] belongs to no claim: {short(p.text)}")
        now = fingerprints(paras)
        for i in claims:
            if i in now and i in marks and now[i] != marks[i]:
                where = ", ".join(f"[{p.n}]" for p in paras if i in p.ids)
                print(f"CHANGED    {i} was edited in the manuscript since the last sync: {where}")
        if not marks:
            print("NOTE  never synced: edits made in Word cannot be detected yet")
    print(f"{len(claims)} claims, {len(leaves)} at the lowest level, {len(errors)} error(s)")
    return int(bool(errors))


def cmd_impact(args) -> int:
    _, _, claims, _, _ = load(args.outline)
    if missing := [i for i in args.ids if i not in claims]:
        sys.exit(f"ERROR not in the outline: {', '.join(missing)}")
    why: dict[str, list[str]] = {i: ["the change itself"] for i in args.ids}

    def add(i: str, reason: str) -> None:
        if i not in args.ids and reason not in why.setdefault(i, []):
            why[i].append(reason)

    def above(i: str):
        while i := claims[i].parent:
            yield i

    targets = list(args.ids)
    for c in claims.values():
        for up in above(c.id):
            if up in args.ids and c.id not in targets:
                targets.append(c.id)
                add(c.id, f"part of {up}")
    for i in targets:
        c = claims[i]
        for up in above(i):
            add(up, f"rests on {i}")
        for o in claims.values():
            if o.id == i:
                continue
            if o.id in c.attrs.get("see", []) or i in o.attrs.get("see", []):
                add(o.id, f"linked with {i}")
            for key in ("evidence", "refs"):
                for v in sorted(set(c.attrs.get(key, [])) & set(o.attrs.get(key, []))):
                    add(o.id, f"also uses {v}")
    paras = manuscript(args.docx) if args.docx else []
    for i in [c for c in claims if c in why]:
        print(f"{i}  {claims[i].text}\n    why: {'; '.join(why[i])}")
        for p in paras:
            if i in p.ids:
                print(f"    [{p.n}] {short(p.text, 160)}")
    print(f"\n{len(why)} claim(s). Wording the outline does not know about still needs `docx_tool.py find`.")
    return 0


def cmd_sync(args) -> int:
    _, _, claims, _, errors = load(args.outline)
    if errors:
        sys.exit("ERROR fix the outline first:\n" + "\n".join(errors))
    now = fingerprints(manuscript(args.docx))
    raw = SYNC.sub("", args.outline.read_text(encoding="utf-8")).rstrip()
    marks = [f"{i}={h}" for i, h in now.items() if i in claims]
    args.outline.write_text(raw + "\n\n<!-- sync\n" + "\n".join(marks) + "\n-->\n", encoding="utf-8")
    print(f"synced {len(marks)} claim(s) with {args.docx.name}")
    return 0


PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s</title><style>
body{font:14px/1.45 -apple-system,"Segoe UI","PingFang SC",sans-serif;margin:24px;color:#1a1a1a;background:#fff}
ul{list-style:none;margin:0;padding:0 0 0 36px;display:flex;flex-direction:column;justify-content:center;position:relative}
ul::before{content:"";position:absolute;left:0;top:50%%;width:36px;border-top:1.5px solid #b8c0d0}
li{display:flex;align-items:center;position:relative;padding:5px 0 5px 22px}
li::before{content:"";position:absolute;left:0;top:50%%;width:22px;border-top:1.5px solid #b8c0d0}
li::after{content:"";position:absolute;left:0;top:0;bottom:0;border-left:1.5px solid #b8c0d0}
li:first-child::after{top:50%%}li:last-child::after{bottom:50%%}li:only-child::after{display:none}
.root{display:flex;align-items:center;width:max-content}
.n{border:1px solid #c9d0de;border-radius:8px;padding:7px 11px;width:max-content;max-width:290px;background:#fff}
.n.p{cursor:pointer}.n.shut{background:#eef1f8}.n.shut::after{content:" +";color:#002fa7;font-weight:700}
.n.shut+ul{display:none}.root>.n{background:#002fa7;color:#fff;font-weight:600;max-width:240px}
.s>.n{font-weight:600;background:#eef1f8}b{color:#002fa7;margin-right:4px}
small{display:block;color:#5f6673}small.t{color:#b34700}
</style></head><body><div class="root">%s</div><script>
document.querySelectorAll('.n').forEach(n=>{if(n.nextElementSibling){n.classList.add('p');
n.onclick=()=>n.classList.toggle('shut')}})</script></body></html>
"""


def cmd_map(args) -> int:
    title, message, claims, _, _ = load(args.outline)
    e = html.escape

    def node(c: Claim) -> str:
        notes = "".join(f'<small{" class=t" if k == "todo" else ""}>{k}: {e("; ".join(v))}</small>'
                        for k, v in c.attrs.items() if v)
        kids = "".join(node(k) for k in claims.values() if k.parent == c.id)
        return f'<li><div class="n"><b>{c.id}</b>{e(c.text)}{notes}</div>{f"<ul>{kids}</ul>" if kids else ""}</li>'
    secs = ""
    for s in dict.fromkeys(c.section for c in claims.values()):
        kids = "".join(node(c) for c in claims.values() if c.section == s and c.parent is None)
        secs += f'<li class="s"><div class="n">{e(s)}</div><ul>{kids}</ul></li>'
    root = f'<div class="n">{e(title or args.outline.stem)}<br><span style="font-weight:400">{e(message)}</span></div>'
    out = args.out or args.outline.with_suffix(".html")
    out.write_text(PAGE % (e(title), f"{root}<ul>{secs}</ul>"), encoding="utf-8")
    print(f"wrote {out}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("check")
    p.add_argument("outline", type=Path)
    p.add_argument("docx", type=Path, nargs="?")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("impact")
    p.add_argument("outline", type=Path)
    p.add_argument("ids", nargs="+")
    p.add_argument("--docx", type=Path)
    p.set_defaults(fn=cmd_impact)
    p = sub.add_parser("map")
    p.add_argument("outline", type=Path)
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(fn=cmd_map)
    p = sub.add_parser("sync")
    p.add_argument("outline", type=Path)
    p.add_argument("docx", type=Path)
    p.set_defaults(fn=cmd_sync)
    args = ap.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
