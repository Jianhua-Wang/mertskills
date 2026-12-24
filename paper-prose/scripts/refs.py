#!/usr/bin/env python3
"""Find papers and verify citations against PubMed, Europe PMC, Crossref and DataCite.

Usage:
    refs.py search "keywords" [-n 8] [--abstracts] [--cited]   PubMed records and preprints
    refs.py get PMID|DOI [...]                         record, abstract, retraction status
    refs.py passages PMID|DOI REGEX [...]              matching open-access full-text paragraphs
    refs.py check FILE [--brief]                       every [PMID:...] / [DOI:...] in a manuscript

`check` proves that each identifier exists and prints each citing sentence next
to the record it points to. Whether the paper supports the sentence is for the
reader to judge from that evidence. Exit code 1 means an identifier is missing,
retracted, malformed or could not be looked up.

No key is needed. Search terms and identifiers leave the machine, so search with
published concepts, never with sentences from the manuscript. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
BRACKET = re.compile(r"\[\s*((?:PMID|DOI)\s*:[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*)\]", re.I)
PMID_RX = re.compile(r"^PMID\s*:\s*(\d{1,8})$", re.I)
DOI_RX = re.compile(r"^DOI\s*:\s*(?:https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", re.I)
OPEN = re.compile(r"\[(?:cite|verify citation)[^\]]*\]", re.I)
_last = 0.0


class Unavailable(Exception):
    """The service could not answer, which says nothing about the paper."""


def fetch(url: str) -> bytes | None:
    """Body, or None for 404. Retries busy servers."""
    global _last
    for attempt in range(4):
        time.sleep(max(0.0, 0.36 - (time.monotonic() - _last)))    # NCBI: 3 requests a second
        _last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": "citation-check/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = str(e)
        time.sleep(2 ** attempt)
    raise Unavailable(f"{urllib.parse.urlsplit(url).netloc}: {err}")


def clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s or "")))).strip()


def flat(el) -> str:
    return clean("".join(el.itertext())) if el is not None else ""


def bare(s: str | None) -> str:
    """Like clean, but inline tags leave no space: H<sub>2</sub>O is H2O."""
    return clean(re.sub(r"</?(?:i|b|u|em|strong|su[bp]|scp|jats:[a-z-]+)\b[^>]*>", "", html.unescape(s or "")))


def pubmed_csl(art) -> dict:
    """The full bibliographic record as CSL JSON, plus the MEDLINE journal abbreviation."""
    get = lambda path: (art.findtext(path) or "").strip()
    authors = []
    for a in art.findall("./MedlineCitation/Article/AuthorList/Author"):
        if group := flat(a.find("CollectiveName")):
            authors.append({"literal": group})
        elif a.findtext("LastName"):
            who = {"family": flat(a.find("LastName")),
                   "given": flat(a.find("ForeName")) or flat(a.find("Initials"))}
            if a.findtext("Suffix"):
                who["suffix"] = flat(a.find("Suffix"))
            authors.append(who)
    year = get(".//JournalIssue/PubDate/Year") or get(".//JournalIssue/PubDate/MedlineDate")[:4]
    pages = re.split(r"[,;]", get(".//MedlinePgn"))[0].strip()               # without "S1-3" or "discussion 9"
    if m := re.fullmatch(r"([A-Za-z]*)(\d+)-([A-Za-z]*)(\d+)", pages):     # 129-43 is 129-143
        pre, a, pre2, b = m.groups()
        pages = f"{pre}{a}-{pre2 or pre}{a[:max(0, len(a) - len(b))]}{b}"
    preprint = any(t.text == "Preprint" for t in art.findall(".//PublicationType"))
    short = get("./MedlineCitation/MedlineJournalInfo/MedlineTA")
    small = {"a", "an", "and", "for", "in", "of", "on", "the", "to"}
    full = " ".join(w if n and w in small else w[:1].upper() + w[1:]
                    for n, w in enumerate(get(".//Journal/Title").split(" : ")[0].split()))
    return prune({
        "type": "article" if preprint else "article-journal", "author": authors,
        "title": flat(art.find(".//ArticleTitle")).rstrip(".").strip("[]"),
        "container-title": full, "container-title-short": short, "journalAbbreviation": short,
        "publisher": short if preprint else "", "issued": {"date-parts": [[int(year)]]} if year.isdigit() else {},
        "volume": get(".//JournalIssue/Volume"), "issue": get(".//JournalIssue/Issue"),
        "page": "" if preprint else pages,
        "DOI": next((i.text for i in art.findall("./PubmedData/ArticleIdList/ArticleId")
                     if i.get("IdType") == "doi"), ""),
        "PMID": get("./MedlineCitation/PMID")})


def crossref_csl(m: dict) -> dict:
    first = lambda k: bare((m.get(k) or [""])[0])
    kind = {"journal-article": "article-journal", "posted-content": "article", "book-chapter": "chapter",
            "proceedings-article": "paper-conference", "dissertation": "thesis", "book": "book",
            "monograph": "book", "edited-book": "book", "reference-book": "book", "report": "report",
            "dataset": "dataset"}.get(m.get("type", ""), "document")
    title, sub = first("title"), first("subtitle")
    if sub and sub.lower() not in title.lower():
        title += ": " + sub
    server = bare((m.get("institution") or [{}])[0].get("name")) if kind == "article" else ""
    when = m.get("published-print") or m.get("issued") or {}
    year = (when.get("date-parts") or [[None]])[0][0]
    return prune({
        "type": kind, "title": title.rstrip("."),
        "author": [prune({"family": bare(a["family"]), "given": bare(a.get("given")), "suffix": a.get("suffix", "")})
                   if a.get("family") else {"literal": bare(a.get("name"))}
                   for a in m.get("author", []) if a.get("family") or a.get("name")],
        "container-title": first("container-title") or server,
        "publisher": server or ("" if kind == "article-journal" else bare(m.get("publisher"))),
        "issued": {"date-parts": [[year]]} if year else {},
        "volume": m.get("volume", ""), "issue": m.get("issue", ""),
        "page": m.get("page") or m.get("article-number") or "", "DOI": m.get("DOI", "")})


def prune(d: dict) -> dict:
    return {k: v for k, v in d.items() if v}


def pubmed(pmids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(pmids), 100):
        body = fetch(f"{NCBI}/efetch.fcgi?db=pubmed&retmode=xml&id={','.join(pmids[i:i + 100])}")
        if body is None:
            continue
        for art in ET.fromstring(body):
            pmid = art.findtext(".//PMID")
            if art.tag != "PubmedArticle" or pmid is None:
                continue
            names = [a.findtext("LastName") or a.findtext("CollectiveName") or ""
                     for a in art.findall("./MedlineCitation/Article/AuthorList/Author")]
            year = (art.findtext(".//JournalIssue/PubDate/Year")
                    or (art.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4])
            types = [t.text or "" for t in art.findall(".//PublicationType")]
            ids = {a.get("IdType"): a.text for a in art.findall("./PubmedData/ArticleIdList/ArticleId")}
            out[pmid] = {
                "pmid": pmid, "doi": ids.get("doi"), "pmcid": ids.get("pmc"),
                "title": flat(art.find(".//ArticleTitle")), "authors": names, "year": year,
                "journal": art.findtext(".//Journal/ISOAbbreviation") or "",
                "type": ", ".join(t for t in types if "Support" not in t),
                "retracted": "Retracted Publication" in types,
                "abstract": " ".join(flat(a) for a in art.findall(".//Abstract/AbstractText")),
                "source": "PubMed", "csl": pubmed_csl(art),
                "published": next((f"PMID:{c.findtext('PMID')}" for c in art.findall(".//CommentsCorrections")
                                   if c.get("RefType") == "UpdateIn" and c.findtext("PMID")), None)}
    return out


def by_doi(doi: str) -> dict | None:
    q = urllib.parse.quote(doi, safe="/")
    body = fetch(f"https://api.crossref.org/works/{q}")
    rec = None
    if body:
        m = json.loads(body)["message"]
        issued = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
        rec = {"doi": doi, "title": clean((m.get("title") or [""])[0]),
               "authors": [a.get("family") or a.get("name") or "" for a in m.get("author", [])],
               "year": str(issued or ""), "journal": clean((m.get("container-title") or [""])[0]),
               "type": m.get("subtype") or m.get("type", ""),
               "retracted": any(u.get("type") in ("retraction", "withdrawal", "removal")
                                for u in m.get("updated-by", [])),
               "abstract": clean(m.get("abstract")), "source": "Crossref", "csl": crossref_csl(m),
               "published": next((f"DOI:{x['id']}" for x in (m.get("relation") or {}).get("is-preprint-of", [])
                                  if x.get("id-type") == "doi"), None)}
    else:
        body = fetch(f"https://api.datacite.org/dois/{q}")
        if body is None:
            return None
        a = json.loads(body)["data"]["attributes"]
        rec = {"doi": doi, "title": clean((a.get("titles") or [{}])[0].get("title")),
               "authors": [c.get("familyName") or c.get("name", "") for c in a.get("creators", [])],
               "year": str(a.get("publicationYear") or ""), "journal": str(a.get("publisher") or ""),
               "type": (a.get("types") or {}).get("resourceTypeGeneral", ""), "retracted": False,
               "abstract": clean((a.get("descriptions") or [{}])[0].get("description")),
               "source": "DataCite", "published": None}
        year = rec["year"]
        rec["csl"] = prune({
            "type": {"Dataset": "dataset", "Preprint": "article", "Text": "article", "Software": "software"}.get(
                rec["type"], "document"), "title": rec["title"], "DOI": doi, "publisher": rec["journal"],
            "container-title": rec["journal"] if rec["type"] in ("Preprint", "Text") else "",
            "author": [prune({"family": c["familyName"], "given": c.get("givenName", "")}) if c.get("familyName")
                       else {"literal": c.get("name", "")} for c in a.get("creators", [])],
            "issued": {"date-parts": [[int(year)]]} if year.isdigit() else {}})
    try:                      # PubMed often has the abstract and PMCID that Crossref lacks
        hit = epmc(f'DOI:"{doi}"', 1)
    except Unavailable:
        hit = []
    if hit and (hit[0].get("doi") or "").lower() == doi.lower():
        for k in ("pmid", "pmcid"):
            rec[k] = hit[0].get(k)
        rec["abstract"] = rec["abstract"] or hit[0]["abstract"]
        rec["retracted"] = rec["retracted"] or hit[0]["retracted"]
    return rec


def epmc(query: str, n: int, sort: str = "") -> list[dict]:
    q = urllib.parse.urlencode({"query": query, "sort": sort, "format": "json", "resultType": "core", "pageSize": n})
    body = fetch(f"{EPMC}/search?{q}")
    out = []
    for r in json.loads(body or b"{}").get("resultList", {}).get("result", []):
        types = (r.get("pubTypeList") or {}).get("pubType", [])
        journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("isoabbreviation", "")
        out.append({"pmid": r.get("pmid"), "doi": r.get("doi"), "pmcid": r.get("pmcid"),
                    "title": clean(r.get("title")), "authors": [
                        a.strip().rsplit(" ", 1)[0] for a in (r.get("authorString") or "").rstrip(".").split(",") if a.strip()],
                    "year": r.get("pubYear", ""), "journal": journal or ("preprint" if r.get("source") == "PPR" else ""),
                    "type": ", ".join(types), "cited": r.get("citedByCount"),
                    "retracted": any("retracted" in t.lower() for t in types),
                    "abstract": clean(r.get("abstractText"))})
    return out


def parse_id(s: str) -> tuple[str, str] | None:
    s = s.strip().strip("[]")
    if s.isdigit():
        s = "PMID:" + s
    elif s.startswith("10.") or "doi.org/" in s and not s.upper().startswith("DOI"):
        s = "DOI:" + s
    if m := PMID_RX.match(s):
        return "PMID", m.group(1)
    if m := DOI_RX.match(s):
        return "DOI", m.group(1).rstrip(".,")
    return None


def split_ids(inside: str) -> tuple[list[tuple[str, str]], list[str]]:
    """The identifiers in one bracket, and whatever in it is not one."""
    ids, malformed = [], []
    for item in re.split(r"\s*[;,]\s*(?=PMID|DOI)", inside.strip(), flags=re.I):
        # "PMID:1; 2" is two papers, but a DOI may itself end in ";2"
        for part in re.split(r"\s*[;,]\s*", item) if item[:4].upper() == "PMID" else [item]:
            if key := parse_id(part):
                ids.append(key)
            else:
                malformed.append(part)
    return ids, malformed


def resolve(ids: list[tuple[str, str]]) -> dict[tuple[str, str], dict | None | str]:
    """Record, None when it does not exist, or an error string when it could not be checked."""
    out: dict = {}
    pm = sorted({v for k, v in ids if k == "PMID"})
    if pm:
        try:
            found = pubmed(pm)
            out.update({("PMID", p): found.get(p) for p in pm})
        except Unavailable as e:
            out.update({("PMID", p): str(e) for p in pm})
    for d in sorted({v for k, v in ids if k == "DOI"}):
        try:
            out["DOI", d] = by_doi(d)
        except Unavailable as e:
            out["DOI", d] = str(e)
    return out


def describe(r: dict, abstract: bool = True) -> str:
    a = r["authors"]
    who = a[0] + (" et al." if len(a) > 2 else f" & {a[1]}" if len(a) == 2 else "") if a else "no authors"
    ids = " ".join(f"{k.upper()}:{r[k]}" for k in ("pmid", "doi", "pmcid") if r.get(k))
    cited = f" | cited {r['cited']}" if r.get("cited") is not None else ""
    s = (f"{'*** RETRACTED *** ' if r['retracted'] else ''}{r['title']}\n"
         f"    {who} {r['year']}, {r['journal'] or '-'} | {r['type']}{cited}\n    {ids}")
    if abstract:
        s += "\n    " + (r["abstract"] or "(no abstract on record: read the paper before relying on it)")
    return s


def cmd_search(args) -> int:
    query = args.query
    if args.cited and ":" not in query:       # full-text matches would bury the relevant papers
        query = f"TITLE_ABS:({query})"
    for r in epmc(query, args.n, "CITED desc" if args.cited else ""):
        print("-", describe(r, args.abstracts))
    return 0


def cmd_get(args) -> int:
    bad = 0
    for raw in args.ids:
        key = parse_id(raw)
        r = resolve([key])[key] if key else None
        if isinstance(r, dict):
            print("-", describe(r))
            bad |= r["retracted"]
        else:
            bad = 1
            print(f"- {raw}: " + (f"NOT CHECKED ({r})" if r else "NOT FOUND" if key else "not a PMID or DOI"))
    return int(bad)


def cmd_passages(args) -> int:
    key = parse_id(args.id)
    r = resolve([key])[key] if key else None
    if not isinstance(r, dict):
        print(f"{args.id}: " + (f"NOT CHECKED ({r})" if r else "NOT FOUND"))
        return 1
    print("-", describe(r, False))
    pmcid = r.get("pmcid")
    body = fetch(f"{EPMC}/{pmcid}/fullTextXML") if pmcid else None
    if body is None:
        print("no open-access full text; only the abstract can be checked")
        return 1
    rx = [re.compile(x, re.I) for x in args.regex]
    hits = [t for t in (flat(p) for p in ET.fromstring(body).iter("p")) if any(x.search(t) for x in rx)]
    for t in hits[:args.n]:
        print("\n  " + t)
    print(f"\n{len(hits)} matching paragraph(s)" + (f", first {args.n} shown" if len(hits) > args.n else ""))
    return 0


def cmd_check(args) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import prose_check

    kind, raw = prose_check.read_input(str(args.file))
    text = raw.replace(prose_check.HEADING, "")
    uses: list[tuple[str, list]] = []
    malformed = []
    for par in re.split(r"\n\s*\n", text):
        par = re.sub(r"\s+", " ", par)
        # keep the brackets out of the way of sentence splitting: DOIs contain dots
        found: list[str] = []
        held = BRACKET.sub(lambda m: found.append(m.group(1)) or f"\x01{len(found) - 1}\x02", par)
        for s in re.split(r"(?<=[.!?])(?:(?=\x01)|\s+)(?=[A-Z\"\u201c])|(?<=[.!?]\x02)\s+", held):
            ids = []
            for n in re.findall(r"\x01(\d+)\x02", s):
                good, bad = split_ids(found[int(n)])
                ids += good
                malformed += bad
            if ids:
                uses.append((re.sub(r"\x01(\d+)\x02", lambda m: f"[{found[int(m.group(1))]}]", s).strip(), ids))
    recs = resolve([i for _, ids in uses for i in ids])
    missing = [k for k, r in recs.items() if r is None]
    unknown = {k: r for k, r in recs.items() if isinstance(r, str)}
    retracted = [k for k, r in recs.items() if isinstance(r, dict) and r["retracted"]]
    shown = set()
    for n, (sent, ids) in enumerate(uses, 1):
        print(f"\n{n}. CLAIM  {sent}")
        for k in ids:
            r = recs[k]
            if not isinstance(r, dict):
                print(f"  {k[0]}:{k[1]}  {'NOT CHECKED' if r else 'NOT FOUND: this paper does not exist'}")
            else:
                print("  ->", describe(r, not args.brief and k not in shown))
                shown.add(k)
    fmt = lambda ks: ", ".join(f"{a}:{b}" for a, b in ks) or "none"
    print(f"\n{len(uses)} citing sentence(s), {len(recs)} paper(s)")
    print(f"not found:   {fmt(missing)}\nretracted:   {fmt(retracted)}")
    print(f"not checked: {fmt(unknown)}" + (f"  ({next(iter(unknown.values()))})" if unknown else ""))
    print(f"malformed:   {', '.join(malformed) or 'none'}\nopen [cite]: {len(OPEN.findall(text))}")
    doi_of: dict[str, list] = {}
    for k, r in recs.items():
        if isinstance(r, dict) and r.get("doi"):
            doi_of.setdefault(r["doi"].lower(), []).append(k)
    for ks in doi_of.values():
        if len(ks) > 1:
            print(f"same paper under two identifiers: {fmt(ks)}")
    return int(bool(missing or retracted or unknown or malformed))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("search")
    p.add_argument("query")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--abstracts", action="store_true")
    p.add_argument("--cited", action="store_true", help="most cited first, to find the original paper")
    p.set_defaults(fn=cmd_search)
    p = sub.add_parser("get")
    p.add_argument("ids", nargs="+")
    p.set_defaults(fn=cmd_get)
    p = sub.add_parser("passages")
    p.add_argument("id")
    p.add_argument("regex", nargs="+")
    p.add_argument("-n", type=int, default=6)
    p.set_defaults(fn=cmd_passages)
    p = sub.add_parser("check")
    p.add_argument("file", type=Path)
    p.add_argument("--brief", action="store_true", help="leave out abstracts")
    p.set_defaults(fn=cmd_check)
    args = ap.parse_args()
    try:
        sys.exit(args.fn(args))
    except Unavailable as e:
        sys.exit(f"ERROR could not reach {e}")


if __name__ == "__main__":
    main()
