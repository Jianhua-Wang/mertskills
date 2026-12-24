# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.2", "lxml>=5"]
# ///
"""Turn every [PMID:...] / [DOI:...] in a Word manuscript into live EndNote or Zotero citations.

Usage:
    uv run cite_fields.py FILE --to endnote|zotero -o OUT.docx [--style nature] [--no-space]
                          [--fix fixes.json] [--dry-run] [--force]

Each citation becomes the field that EndNote or Zotero writes itself, with the full
record inside, so nobody needs the papers in a library. Records come from PubMed,
Crossref or DataCite; nothing is guessed. Afterwards open OUT.docx in Word and click
"Update Citations and Bibliography" (EndNote tab) or "Refresh" (Zotero tab): that
numbers the citations and builds the reference list.

--style     Zotero only: a style ID such as nature or cell. Without it, Zotero asks.
            In EndNote, choose the style in Word.
--no-space  drop the space before each citation, for superscript numbers
--fix       corrections for records the databases have wrong or incomplete:
            {"DOI:10.1093/biomet/10.4.507": {"title": "...", "authors": ["Fisher, R. A."],
             "year": 1915, "journal": "...", "volume": "10", "issue": "4", "pages": "507-521"}}
            A group author has no comma: "GTEx Consortium".
--dry-run   print the report and write nothing

FILE is never changed. Run the tool again on OUT.docx after adding new [PMID:...]
to it; existing fields stay as they are. Exit code 1: nothing was written.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import string
import sys
import zlib
from html import escape
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docx_tool as W  # noqa: E402
import refs as R  # noqa: E402

GAP = "\x00"                    # anything in a run that is not text
DB_ID = "paperprosecitationfields000000000000"     # matches no real library, so EndNote reads the field
REF_TYPE = {"article-journal": ("Journal Article", 17), "article": ("Journal Article", 17), "book": ("Book", 6),
            "chapter": ("Book Section", 5), "paper-conference": ("Conference Proceedings", 10),
            "report": ("Report", 27), "thesis": ("Thesis", 32), "dataset": ("Dataset", 59)}
HEAD = re.compile(r"(?:\d+\.?\s*)?(?:references|bibliography|literature cited)\s*:?$", re.I)
FIX_KEYS = {"title": "title", "journal": "container-title", "volume": "volume", "issue": "issue",
            "pages": "page", "publisher": "publisher", "doi": "DOI"}


class Stop(Exception):
    pass


# ==========================================================================
# Finding the markers
# ==========================================================================

def live_text(p) -> list[tuple]:
    """(character, its w:t or None, offset) for text outside fields and pending deletions."""
    out, depth = [], 0
    for r in p.iter(qn("w:r")):
        if next((a for a in r.iterancestors() if W.local(a) == "p"), None) is not p:
            continue                                       # a text box inside this paragraph
        up = r.getparent()
        if any(W.local(a) in ("del", "moveFrom") for a in r.iterancestors()):
            continue
        plain = up is p or (W.local(up) == "ins" and up.getparent() is p)
        for c in r:
            tag = W.local(c)
            if tag == "fldChar":
                depth += {"begin": 1, "end": -1}.get(c.get(qn("w:fldCharType")), 0)
                out.append((GAP, None, 0))
            elif tag == "t" and not depth and plain:
                out += [(ch, c, i) for i, ch in enumerate(c.text or "")]
            elif tag not in ("rPr", "lastRenderedPageBreak"):
                out.append((GAP, None, 0))
    return out


def groups(text: str) -> list[tuple[int, int, list, list]]:
    """(start, end, ids, malformed); brackets with only space between them are one citation."""
    out: list = []
    for m in R.BRACKET.finditer(text):
        ids, bad = R.split_ids(m.group(1))
        if out and not text[out[-1][1]:m.start()].strip(" \u00a0"):
            a, _, i0, b0 = out.pop()
            out.append((a, m.end(), i0 + [i for i in ids if i not in i0], b0 + bad))
        else:
            out.append((m.start(), m.end(), list(dict.fromkeys(ids)), bad))
    return out


# ==========================================================================
# Records
# ==========================================================================

def load_records(ids: list, fixes: dict) -> dict:
    """Identifier -> record. The same paper cited by PMID and by DOI gives the same record."""
    recs = R.resolve(ids)
    bad = [f"{k[0]}:{k[1]} {'could not be looked up: ' + r if isinstance(r, str) else 'does not exist'}"
           for k, r in recs.items() if not isinstance(r, dict)]
    if bad:
        raise Stop("\n".join(bad))
    linked = {r["pmid"] for k, r in recs.items() if k[0] == "DOI" and r.get("pmid")}
    known = R.pubmed(sorted(linked)) if linked else {}
    out, same = {}, {}
    for k, r in recs.items():
        if k[0] == "DOI" and r.get("pmid") in known:
            r = known[r["pmid"]]
        key = r.get("pmid") or (r.get("doi") or k[1]).lower()
        out[k] = same.setdefault(key, {**r, "key": key, "csl": dict(r["csl"]), "fixed": []})
    for raw, new in fixes.items():
        k = R.parse_id(raw)
        if k not in out:
            raise Stop(f"--fix: {raw} is not cited in the manuscript")
        csl = out[k]["csl"]
        for name, v in new.items():
            if name == "authors":
                csl["author"] = [dict(zip(("family", "given"), map(str.strip, a.split(",", 1)))) if "," in a
                                 else {"literal": a.strip()} for a in v]
            elif name == "year":
                csl["issued"] = {"date-parts": [[int(v)]]}
            elif name in FIX_KEYS:
                csl[FIX_KEYS[name]] = str(v)
                if name == "journal":
                    csl.pop("container-title-short", None)
                    csl.pop("journalAbbreviation", None)
            else:
                raise Stop(f"--fix: unknown field {name!r}; use authors, year, {', '.join(FIX_KEYS)}")
            out[k]["fixed"].append(name)
    return out


def reuse(body, recs: dict) -> int:
    """A paper that already has a field keeps that record, or the reference list shows it twice."""
    old: dict = {}
    for p in W.paragraphs(body):
        if any(True for _ in p.iter(qn("w:fldChar"))):
            for u in W.read_units(p):
                for i, raw in W.cited_items(u.els) if u.kind == "object" else []:
                    if isinstance(raw, dict) or "<record>" in raw:
                        for k in (i["pmid"], i["doi"].lower()):
                            if k:
                                old.setdefault(k, raw)
    n = 0
    for r in {id(r): r for r in recs.values()}.values():
        r["raw"] = old.get(r.get("pmid") or "") or old.get((r["csl"].get("DOI") or "").lower())
        n += r["raw"] is not None
    return n


def year_of(c: dict) -> str:
    return str((c.get("issued", {}).get("date-parts") or [[""]])[0][0])


def name_of(a: dict) -> str:
    return a.get("literal") or a.get("family", "")


def problems(r: dict) -> list[str]:
    c, out = r["csl"], []
    if r["retracted"]:
        out.append("RETRACTED")
    if c["type"] == "article":
        out.append("preprint" + (f", now published as {r['published']}" if r.get("published") else ""))
    need = {"title": c.get("title"), "authors": c.get("author"), "year": year_of(c)}
    if c["type"] == "article-journal":
        need |= {"journal": c.get("container-title"), "volume": c.get("volume"), "pages": c.get("page")}
    if gone := [k for k, v in need.items() if not v]:
        out.append("no " + ", ".join(gone))
    if caps := [k for k, v in (("title", c.get("title", "")), ("author", name_of((c.get("author") or [{}])[0])))
                if v.isupper() and len(v) > 4]:
        out.append(" and ".join(caps) + " in capitals")
    if r["source"] != "PubMed":
        out.append(f"from {r['source']}, compare it with the paper")
    return out


def line(r: dict) -> str:
    c = r["csl"]
    a = c.get("author") or []
    who = name_of(a[0]) + (" et al." if len(a) > 2 else f" & {name_of(a[1])}" if len(a) == 2 else "") if a else "?"
    where = c.get("container-title-short") or c.get("container-title") or c.get("publisher") or "?"
    vol = c.get("volume", "") + (f"({c['issue']})" if c.get("issue") else "") + (f":{c['page']}" if c.get("page") else "")
    return f"{who} {year_of(c) or '?'}. {c.get('title', '?')}. {where} {vol}".rstrip()


# ==========================================================================
# Fields
# ==========================================================================

def label(rs: list[dict]) -> str:
    """Readable until EndNote or Zotero formats the citation."""
    who = [f"{name_of((r['csl'].get('author') or [{'literal': '?'}])[0])} {year_of(r['csl'])}" for r in rs]
    return f"({'; '.join(who)})"


def number(r: dict) -> int:
    """A record number that is the same for a paper in every run and manuscript."""
    return int(r["pmid"]) if r.get("pmid") else 10**9 + zlib.crc32(r["key"].encode()) % 10**9


def endnote(rs: list[dict]) -> str:
    x = lambda s: escape(str(s), quote=False)
    tag = lambda t, v: f"<{t}>{x(v)}</{t}>" if v else ""

    def person(a: dict) -> str:
        if g := a.get("literal"):          # EndNote's notation for a name that must not be inverted
            return g.replace(",", ",,", 1) if "," in g else g + ","
        return ", ".join(v for v in (a.get("family"), a.get("given"), a.get("suffix")) if v)

    out = []
    for i, r in enumerate(rs):
        shown = f"<DisplayText>{x(label(rs))}</DisplayText>" if i == 0 else ""
        if r.get("raw"):
            cite = re.sub(r"<(DisplayText|Prefix|Suffix|Pages)>.*?</\1>", "", r["raw"], flags=re.S)
            cite = re.sub(r"<Cite [^>]*>", "<Cite>", cite)
            out.append(cite.replace("<record>", shown + "<record>", 1))
            continue
        c, n = r["csl"], number(r)
        people = [person(a) for a in c.get("author", [])]
        first = name_of((c.get("author") or [{}])[0])
        journal = c.get("container-title-short") or c.get("container-title", "")
        page = c.get("page") or (c["DOI"].split("/", 1)[1] if c["type"] == "article" and c.get("DOI") else "")
        kind, code = REF_TYPE.get(c["type"], ("Generic", 13))
        out.append(
            f"<Cite><Author>{x(first)}</Author><Year>{year_of(c)}</Year><RecNum>{n}</RecNum>"
            f'{shown}<record><rec-number>{n}</rec-number><foreign-keys><key app="EN" db-id="{DB_ID}" timestamp="0">{n}'
            f'</key></foreign-keys><ref-type name="{kind}">{code}</ref-type><contributors><authors>'
            + "".join(tag("author", p) for p in people) + "</authors></contributors><titles>"
            + tag("title", c.get("title")) + tag("secondary-title", journal) + "</titles>"
            + (f"<periodical>{tag('full-title', journal)}</periodical>" if code == 17 else "")
            + tag("pages", page) + tag("volume", c.get("volume")) + tag("number", c.get("issue"))
            + f"<dates>{tag('year', year_of(c))}</dates>" + tag("publisher", c.get("publisher") if code != 17 else "")
            + tag("accession-num", r.get("pmid")) + "<urls></urls>" + tag("electronic-resource-num", c.get("DOI"))
            + "</record></Cite>")
    return f" ADDIN EN.CITE <EndNote>{''.join(out)}</EndNote>"


def zotero(rs: list[dict]) -> str:
    text = label(rs)
    twice = ("container-title", "container-title-short", "journalAbbreviation")      # a preprint's server is its publisher
    items = [{k: r["raw"][k] for k in ("id", "uris", "itemData") if k in r["raw"]} if r.get("raw") else
             {"id": r["key"], "itemData": {"id": r["key"], **{
                  k: v for k, v in r["csl"].items() if r["csl"]["type"] != "article" or k not in twice}},
              "uris": [f"https://pubmed.ncbi.nlm.nih.gov/{r['pmid']}" if r.get("pmid") else f"https://doi.org/{r['key']}"]}
             for r in rs]
    data = {"citationID": "".join(random.choices(string.ascii_letters + string.digits, k=8)),
            "properties": {"formattedCitation": text, "plainCitation": text, "noteIndex": 0},
            "citationItems": items,
            "schema": "https://github.com/citation-style-language/schema/raw/master/csl-citation.json"}
    return " ADDIN ZOTERO_ITEM CSL_CITATION " + json.dumps(data, ensure_ascii=False) + " "


def field_runs(instr: str, text: str, rpr=None) -> list:
    out = []
    for kind in ("begin", "instr", "separate", "text", "end"):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        if kind in ("instr", "text"):
            el = OxmlElement("w:instrText" if kind == "instr" else "w:t")
            el.text = instr if kind == "instr" else text
            el.set(qn("xml:space"), "preserve")
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        r.append(el)
        out.append(r)
    return out


def cut(t, k: int):
    """Split the run holding w:t at character k; return the w:t that now starts at k."""
    run = t.getparent()
    right = OxmlElement("w:r")
    if (rpr := run.find(qn("w:rPr"))) is not None:
        right.append(copy.deepcopy(rpr))
    rest = OxmlElement("w:t")
    rest.text, t.text = t.text[k:], t.text[:k]
    for x in (rest, t):
        x.set(qn("xml:space"), "preserve")
    right.append(rest)
    for sib in list(t.itersiblings()):
        right.append(sib)
    run.addnext(right)
    return rest


def replace(chars: list, a: int, b: int, instr: str, text: str, no_space: bool) -> None:
    """Swap characters a..b of one paragraph for a field, in place. Work from the end backwards."""
    if len({c[1].getparent().getparent() for c in chars[a:b]}) > 1:
        raise Stop("a citation is only partly inside a tracked change: accept or reject the changes first")
    t, k = chars[b - 1][1:]
    if k + 1 < len(t.text) or t.getnext() is not None:
        cut(t, k + 1)
    t0, k0 = chars[a][1:]
    before = t0.getprevious()
    first = cut(t0, k0) if k0 or (before is not None and W.local(before) != "rPr") else t0
    run = first.getparent()
    last = run if t is t0 else t.getparent()
    gone = [run]
    while gone[-1] is not last:
        gone.append(next(s for s in gone[-1].itersiblings() if W.local(s) == "r"))
    rpr = copy.deepcopy(run.find(qn("w:rPr")))
    if rpr is not None:
        for name in ("vertAlign", "highlight"):
            for el in rpr.findall(qn(f"w:{name}")):
                rpr.remove(el)
    for r in field_runs(instr, text, rpr):
        run.addprevious(r)
    for r in gone:
        r.getparent().remove(r)
    if no_space:
        while a and chars[a - 1][0] in " \u00a0":
            a -= 1
            tt, kk = chars[a][1:]
            tt.text = tt.text[:kk]


# ==========================================================================
# The document around the citations
# ==========================================================================

def instructions(root) -> str:
    return " ".join(i.text or "" for i in root.iter(qn("w:instrText")))


def add_bibliography(doc, to: str) -> str:
    code = " ADDIN EN.REFLIST " if to == "endnote" else \
        ' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY '
    if ("EN.REFLIST" if to == "endnote" else "ZOTERO_BIBL") in instructions(doc.element.body):
        return "the reference list field that was already there"
    par = OxmlElement("w:p")
    for r in field_runs(code, "[Update the citations in Word to build this list]"):
        par.append(r)
    heads = [p for p in doc.element.body.iter(qn("w:p"))
             if HEAD.match(W.visible_text(p).strip()) and not any(W.local(a) == "tc" for a in p.iterancestors())]
    if heads:
        after = heads[-1].getnext()
        heads[-1].addnext(par)
        typed = (after is not None and W.local(after) == "p" and W.visible_text(after).strip()
                 and not W.style_name(doc, after).lower().startswith("heading"))
        return "under the existing References heading" + (
            "; text already stood there, check whether an old typed list must go" if typed else "")
    names = {s.name for s in doc.styles}
    doc.add_paragraph("References", style="Heading 1" if "Heading 1" in names else None)._p.addnext(par)
    return "at the end, under a new References heading"


def zotero_prefs(doc, style: str) -> None:
    """Zotero keeps the style of a document in custom properties of at most 255 characters."""
    ns = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
    vt = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
    pkg = doc.part.package
    part = next((r.target_part for r in pkg.rels.values() if r.reltype == RT.CUSTOM_PROPERTIES), None)
    root = etree.fromstring(part.blob) if part is not None else etree.Element(f"{{{ns}}}Properties", nsmap={None: ns, "vt": vt})
    for p in list(root):
        if (p.get("name") or "").startswith("ZOTERO_PREF_"):
            root.remove(p)
    session = "".join(random.choices(string.ascii_letters + string.digits, k=8))
    url = style if style.startswith("http") else f"http://www.zotero.org/styles/{style}"
    data = (f'<data data-version="3" zotero-version="7.0"><session id="{session}"/><style id="{escape(url)}" '
            'hasBibliography="1" bibliographyStyleHasBeenSet="0"/><prefs><pref name="fieldType" value="Field"/>'
            "</prefs></data>")
    pid = max([int(p.get("pid", 1)) for p in root] + [1])
    for n in range(0, len(data), 255):
        pid += 1
        p = etree.SubElement(root, f"{{{ns}}}property", fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}",
                             pid=str(pid), name=f"ZOTERO_PREF_{n // 255 + 1}")
        etree.SubElement(p, f"{{{vt}}}lpwstr").text = data[n:n + 255]
    blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    if part is not None:
        part._blob = blob
    else:
        kind = "application/vnd.openxmlformats-officedocument.custom-properties+xml"
        pkg.relate_to(Part(PackURI("/docProps/custom.xml"), kind, blob, pkg), RT.CUSTOM_PROPERTIES)


def convert(args) -> None:
    doc = Document(str(args.file))
    body = doc.element.body
    other, name = ("ZOTERO_ITEM", "Zotero") if args.to == "endnote" else ("EN.CITE", "EndNote")
    if other in instructions(body):
        raise Stop(f"the manuscript already has {name} citations, and the two cannot be mixed: use --to {name.lower()}")
    jobs, wrong = [], []
    for n, p in enumerate(W.paragraphs(body), 1):
        chars = live_text(p)
        found = groups("".join(c[0] for c in chars))
        for a, b, ids, bad in found:
            wrong += [f"[{n}] not a PMID or DOI: {x.replace(GAP, '?')}" for x in bad]
            if any(c[1] is None for c in chars[a:b]):
                wrong.append(f"[{n}] something other than text inside a citation")
        if found:
            jobs.append((n, chars, found))
        whole = len(R.BRACKET.findall(W.visible_text(p)))
        if whole > sum(len(R.BRACKET.findall("".join(c[0] for c in chars[a:b]))) for a, b, _, _ in found):
            wrong.append(f"[{n}] a citation sits in a link, a field or half a tracked change: {W.visible_text(p)[:90]}")
    if wrong:
        raise Stop("\n".join(wrong))
    if not jobs:
        raise Stop("no [PMID:...] or [DOI:...] in the text")
    fixes = json.loads(args.fix.read_text(encoding="utf-8")) if args.fix else {}
    recs = load_records([i for _, _, f in jobs for g in f for i in g[2]], fixes)

    kept = reuse(body, recs)
    make = endnote if args.to == "endnote" else zotero
    for n, chars, found in jobs:
        for a, b, ids, _ in reversed(found):
            rs = list({recs[i]["key"]: recs[i] for i in ids}.values())
            try:
                replace(chars, a, b, make(rs), label(rs), args.no_space)
            except Stop as e:
                raise Stop(f"[{n}] {e}") from None
    where = add_bibliography(doc, args.to)
    if args.to == "zotero" and args.style:
        zotero_prefs(doc, args.style)

    papers = list({r["key"]: r for r in recs.values()}.values())
    look = [(r, [] if r["raw"] else problems(r)) for r in papers]
    total = sum(len(f) for _, _, f in jobs)
    print(f"{total} citation(s), {len(papers)} paper(s): {sum(not p for _, p in look) - kept} complete from PubMed, "
          f"{sum(bool(p) for _, p in look)} to check"
          + (f", {kept} already cited in a field, whose record is kept" if kept else ""))
    for r, p in look:
        if p:
            i = f"PMID:{r['pmid']}" if r.get("pmid") else f"DOI:{r['csl'].get('DOI', r['key'])}"
            print(f"\nCHECK  {i}  {'; '.join(p)}" + (f"  (corrected: {', '.join(r['fixed'])})" if r["fixed"] else "")
                  + f"\n       {line(r)}")
    print(f"\nreference list: {where}")
    if left := R.OPEN.findall(W.visible_text(body)):
        print(f"WARNING  {len(left)} open placeholder(s) left as text: {', '.join(sorted(set(left)))}")
    if any(True for _ in body.iter(qn("w:ins"), qn("w:del"))):
        print("WARNING  tracked changes are still pending; accept or reject them before updating the citations")
    if doc.settings.element.find(qn("w:trackRevisions")) is not None:
        print("WARNING  Track Changes is on; turn it off before updating the citations")
    for rel in doc.part.rels.values():
        kind = rel.reltype.rsplit("/", 1)[-1]
        if kind in ("footnotes", "endnotes", "header", "footer") and not rel.is_external \
                and R.BRACKET.search(W.visible_text(etree.fromstring(rel.target_part.blob))):
            print(f"WARNING  citations in {kind} were not converted; insert those in Word")
    if args.dry_run:
        print("dry run: nothing was written")
        return
    doc.save(str(args.out))
    button = '"Update Citations and Bibliography" in the EndNote tab' if args.to == "endnote" else '"Refresh" in the Zotero tab'
    print(f"wrote {args.out}; open it in Word and click {button}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--to", choices=("endnote", "zotero"), required=True)
    ap.add_argument("-o", "--out", type=Path)
    ap.add_argument("--style")
    ap.add_argument("--no-space", action="store_true")
    ap.add_argument("--fix", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="replace OUT.docx if it exists")
    args = ap.parse_args()
    if not args.dry_run:
        if not args.out:
            ap.error("-o OUT.docx is required")
        if args.out.resolve() == args.file.resolve():
            ap.error("write to a new file; the version with [PMID:...] is still needed")
        if args.out.exists() and not args.force:
            ap.error(f"{args.out} exists; use --force to replace it")
    try:
        convert(args)
    except (Stop, R.Unavailable, ValueError) as e:
        sys.exit(f"ERROR {e}\nnothing was written")


if __name__ == "__main__":
    main()
