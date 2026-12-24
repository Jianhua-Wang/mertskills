# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.2", "lxml>=5"]
# ///
"""Write manuscripts as Word files and revise them with tracked changes.

Usage:
    uv run docx_tool.py show FILE                       numbered paragraphs and comments
    uv run docx_tool.py find FILE REGEX [REGEX ...]     every mention, notes and headers too
    uv run docx_tool.py new OUT.docx --from blocks.json
    uv run docx_tool.py edit FILE --edits edits.json -o OUT.docx [--author Jianhua] [--force]

Text uses inline markup: *italic*, **bold**, ^{superscript}, _{subscript}. Put a
backslash before a literal * or \\. `show` prints the same markup, with pending
insertions included and pending deletions left out.

A paragraph can carry outline IDs ({R2.1}, printed by `show`), kept as hidden Word
bookmarks: add "claims": ["R2.1"] to a block or an edit. It replaces the IDs of
that paragraph, [] clears them, and it is not a tracked change.

blocks.json   [{"title": "..."}, {"h1": "..."}, {"h2": "..."}, {"p": "..."},
               {"table": [["Header", "..."], ["cell", "..."]]}]

edits.json    paragraph numbers always refer to FILE as `show` prints it:
    {"p": 12, "old": "exact words", "new": "replacement"}   part of a paragraph
    {"p": 12, "text": "whole new paragraph"}                word-level diff
    {"p": 12, "delete": true}
    {"after": 12, "text": "...", "style": "Heading 2"}      without style: body text
    {"p": 12, "comment": "note to the author"}              may go with any "p" edit

Citation fields (EndNote, Zotero), equations, images, footnote marks and links
appear as [[1: text]]. Keep the marker [[1]] or [[1: text]] in "new" or "text"
and the object stays untouched. Leaving one out is an error unless the edit says
"drop": [1], which deletes it as a tracked change.
"""

from __future__ import annotations

import argparse
import base64
import copy
import datetime as dt
import difflib
import html
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
INVISIBLE = {"bookmarkStart", "bookmarkEnd", "commentRangeStart", "commentRangeEnd", "del", "moveFrom",
             "proofErr", "permStart", "permEnd", "moveFromRangeStart", "moveFromRangeEnd",
             "moveToRangeStart", "moveToRangeEnd"}
MARKER = re.compile(r"\[\[(\d+)(?::[^\]]*(?:\](?!\])[^\]]*)*)?\]\]")


def local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


class EditError(Exception):
    pass


# ==========================================================================
# Reading a paragraph into units
# ==========================================================================

@dataclass
class Unit:
    """One character, or one object that must survive an edit whole."""
    text: str = ""
    rpr: object = None            # w:rPr of the source run
    ins: object = None            # the pending w:ins this unit sits in
    els: list = field(default_factory=list)    # source elements of an object
    kind: str = "char"            # char | object | hidden
    num: int = 0


def flag(rpr, name: str) -> bool:
    el = rpr.find(qn(f"w:{name}")) if rpr is not None else None
    return el is not None and el.get(qn("w:val")) not in ("0", "false", "none")


def fmt(rpr) -> tuple:
    va = rpr.find(qn("w:vertAlign")) if rpr is not None else None
    v = va.get(qn("w:val")) if va is not None else None
    return flag(rpr, "b"), flag(rpr, "i"), v if v in ("superscript", "subscript") else None


def visible_text(el) -> str:
    out = []
    for n in el.iter():
        if local(n) == "t" and not any(local(a) in ("del", "moveFrom") for a in n.iterancestors()):
            out.append(n.text or "")
    return "".join(out)


def object_label(els) -> str:
    text = "".join(visible_text(e) for e in els).strip()
    names = {local(n) for e in els for n in e.iter()}
    if text:
        return text
    for tag, label in (("drawing", "image"), ("pict", "image"), ("object", "object"),
                       ("footnoteReference", "footnote"), ("endnoteReference", "endnote"),
                       ("commentReference", "comment")):
        if tag in names:
            return label
    return "field" if "fldChar" in names else "object"


def cited_items(els) -> list[tuple[dict, object]]:
    """({pmid, doi, name}, raw item) for each paper in an EndNote or Zotero citation field.
    The raw item is Zotero's citationItem or EndNote's <Cite> element as text."""
    code = "".join(n.text or "" for e in els for n in e.iter(qn("w:instrText")))
    bare = lambda doi: re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", str(doi or "").strip(), flags=re.I)
    out = []
    if "ZOTERO_ITEM" in code:
        try:
            data, _ = json.JSONDecoder().raw_decode(code[code.index("{"):])
        except ValueError:
            return []
        for i in data.get("citationItems", []):
            d = i.get("itemData", {})
            out.append(({"pmid": str(d.get("PMID") or ""), "doi": bare(d.get("DOI")),
                         "name": str(d.get("title") or i.get("id"))}, i))
    elif "EN.CITE" in code:
        data = b"".join(base64.b64decode(n.text or "") for e in els for n in e.iter(qn("w:fldData")))
        xml = code + data.decode("utf-8", "ignore")                    # long citations are kept in fldData
        for c in dict.fromkeys(re.findall(r"<Cite(?: [^>]*)?>.*?</Cite>", xml, re.S)):
            get = lambda tag: html.unescape((re.findall(rf"<{tag}>(.*?)</{tag}>", c, re.S) or [""])[0]).strip()
            pmid = get("accession-num")
            out.append(({"pmid": pmid if pmid.isdigit() else "", "doi": bare(get("electronic-resource-num")),
                         "name": f"{get('Author')} {get('Year')} #{get('RecNum')}"}, c))
    return out


def cited(els) -> list[str]:
    """Papers in a citation field, whatever number it shows at the moment."""
    return list(dict.fromkeys(f"PMID:{i['pmid']}" if i["pmid"] else f"DOI:{i['doi']}" if i["doi"] else i["name"]
                              for i, _ in cited_items(els)))


def read_units(p) -> list[Unit]:
    units: list[Unit] = []
    fld: list | None = None        # elements of the field being collected
    depth = 0
    fld_ins = None

    def add_run(r, ins, container) -> None:
        nonlocal fld, depth, fld_ins
        marks = [c.get(qn("w:fldCharType")) for c in r.iter(qn("w:fldChar"))]
        if depth or marks:
            if fld is None:
                fld, fld_ins = [], ins
            if not fld or fld[-1] is not container:
                fld.append(container)
            depth += marks.count("begin") - marks.count("end")
            if depth <= 0:
                units.append(Unit(kind="object", els=fld, ins=fld_ins))
                fld, depth = None, 0
            return
        rpr = r.find(qn("w:rPr"))
        for c in r:
            tag = local(c)
            if tag in ("rPr", "lastRenderedPageBreak"):
                continue
            if tag == "t":
                units.extend(Unit(ch, rpr, ins) for ch in (c.text or ""))
            elif tag == "tab":
                units.append(Unit("\t", rpr, ins))
            elif tag == "noBreakHyphen":
                units.append(Unit("\u2011", rpr, ins))
            elif tag == "br" and c.get(qn("w:type")) in (None, "textWrapping"):
                units.append(Unit("\n", rpr, ins))
            else:
                solo = OxmlElement("w:r")
                if rpr is not None:
                    solo.append(copy.deepcopy(rpr))
                solo.append(copy.deepcopy(c))
                hidden = tag in ("commentReference", "annotationRef", "softHyphen")
                units.append(Unit(kind="hidden" if hidden else "object", els=[solo], ins=ins))

    for el in p:
        tag = local(el)
        if tag in ("pPr", "proofErr", ""):
            continue
        if tag == "r":
            add_run(el, None, el)
        elif tag == "ins":
            if depth:
                fld.append(el)
                for r in el.iter(qn("w:r")):
                    m = [c.get(qn("w:fldCharType")) for c in r.iter(qn("w:fldChar"))]
                    depth += m.count("begin") - m.count("end")
                if depth <= 0:
                    units.append(Unit(kind="object", els=fld))
                    fld, depth = None, 0
                continue
            for sub in el:
                if local(sub) == "r":
                    add_run(sub, el, sub)
                else:
                    units.append(Unit(kind="hidden" if local(sub) in INVISIBLE else "object",
                                      els=[sub], ins=el))
        elif depth:
            fld.append(el)
        else:
            units.append(Unit(kind="hidden" if tag in INVISIBLE else "object", els=[el]))
    if fld:
        units.append(Unit(kind="object", els=fld, ins=fld_ins))
    n = 0
    for u in units:
        if u.kind == "object":
            n += 1
            u.num = n
    return units


def escape(s: str) -> str:
    s = s.replace("\\", "\\\\").replace("*", "\\*")
    return re.sub(r"([\^_])\{", r"\\\1{", s)


def to_markup(units: list[Unit]) -> str:
    out, i = [], 0
    units = [u for u in units if u.kind != "hidden"]
    while i < len(units):
        u = units[i]
        if u.kind == "object":
            out.append(f"[[{u.num}: {object_label(u.els)}]]")
            i += 1
            continue
        f, j = fmt(u.rpr), i
        while j < len(units) and units[j].kind == "char" and fmt(units[j].rpr) == f:
            j += 1
        raw = "".join(x.text for x in units[i:j])
        lead, trail = raw[:len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
        core = escape(raw.strip())
        if core:
            if f[2]:
                core = f"{'^' if f[2] == 'superscript' else '_'}{{{core}}}"
            if f[1]:
                core = f"*{core}*"
            if f[0]:
                core = f"**{core}**"
            out.append(lead + core + trail)
        else:
            out.append(raw)
        i = j
    return "".join(out)


# ==========================================================================
# Outline IDs, stored as hidden bookmarks (_ol_R2_1__7 is R2.1)
# ==========================================================================

ID_RX = re.compile(r"[A-Z]+\d*(?:\.\d+)*$")


def claims_of(p) -> list[str]:
    out = []
    for b in p.iter(qn("w:bookmarkStart")):
        m = re.match(r"_ol_(.+)__\d+$", b.get(qn("w:name")) or "")
        if m and m.group(1).replace("_", ".") not in out:
            out.append(m.group(1).replace("_", "."))
    return out


def set_claims(root, p, ids: list[str]) -> None:
    if bad := [i for i in ids if not ID_RX.match(i)]:
        raise EditError(f"bad outline ID {bad[0]!r}; use a form like R2.1")
    old = {b.get(qn("w:id")) for b in p.iter(qn("w:bookmarkStart"))
           if (b.get(qn("w:name")) or "").startswith("_ol_")}
    for tag in ("bookmarkStart", "bookmarkEnd"):
        for b in list(p.iter(qn(f"w:{tag}"))):
            if b.get(qn("w:id")) in old:
                b.getparent().remove(b)
    n = max((int(b.get(qn("w:id"))) for b in root.iter(qn("w:bookmarkStart"))
             if (b.get(qn("w:id")) or "").isdigit()), default=0)
    ppr = p.find(qn("w:pPr"))
    for i in reversed(ids):
        n += 1
        start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
        start.set(qn("w:id"), str(n))
        start.set(qn("w:name"), f"_ol_{i.replace('.', '_')}__{n}")
        end.set(qn("w:id"), str(n))
        ppr.addnext(start) if ppr is not None else p.insert(0, start)
        p.append(end)


# ==========================================================================
# Markup -> units
# ==========================================================================

@dataclass
class New:
    text: str
    f: tuple = (False, False, None)
    num: int = 0          # > 0: keep object num


def parse(text: str) -> list[New]:
    out: list[New] = []
    bold = italic = False
    va = None
    i = 0
    while i < len(text):
        m = MARKER.match(text, i)
        if m:
            out.append(New("", num=int(m.group(1))))
            i = m.end()
            continue
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] in "\\*^_":
            out.append(New(text[i + 1], (bold, italic, va)))
            i += 2
        elif text.startswith("**", i):
            bold, i = not bold, i + 2
        elif ch == "*":
            italic, i = not italic, i + 1
        elif va is None and text[i:i + 2] in ("^{", "_{"):
            va, i = ("superscript" if ch == "^" else "subscript"), i + 2
        elif va and ch == "}":
            va, i = None, i + 1
        else:
            out.append(New(ch, (bold, italic, va)))
            i += 1
    if bold or italic or va:
        raise EditError(f"unclosed markup in: {text[:70]!r} (write a literal * as \\*)")
    return out


def tokens(items, key):
    """Group characters into words; objects and punctuation stand alone. -> [(key, [items])]"""
    out, word = [], []

    def flush():
        if word:
            out.append((tuple(key(x) for x in word), list(word)))
            word.clear()
    for it in items:
        if it.num or not it.text or not (it.text.isalnum() or it.text in "-'\u2019\u2011"):
            flush()
            out.append(((key(it),), [it]))
        else:
            word.append(it)
    flush()
    return out


# ==========================================================================
# Writing
# ==========================================================================

class Writer:
    def __init__(self, doc, author: str):
        self.doc, self.author = doc, author
        self.date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ids = [int(e.get(qn("w:id"))) for e in doc.element.iter()
               if isinstance(e.tag, str) and (e.get(qn("w:id")) or "").isdigit()]
        self.next_id = max(ids, default=0) + 1000

    def change(self, tag: str):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:id"), str(self.next_id))
        el.set(qn("w:author"), self.author)
        el.set(qn("w:date"), self.date)
        self.next_id += 1
        return el

    @staticmethod
    def run(text: str, rpr, deleted: bool = False):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        for part in re.split(r"([\t\n\u2011])", text):
            if not part:
                continue
            if part in "\t\n\u2011":
                r.append(OxmlElement({"\t": "w:tab", "\n": "w:br", "\u2011": "w:noBreakHyphen"}[part]))
                continue
            t = OxmlElement("w:delText" if deleted else "w:t")
            t.text = part
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            r.append(t)
        return r

    @staticmethod
    def new_rpr(base, f: tuple):
        rpr = copy.deepcopy(base) if base is not None else OxmlElement("w:rPr")
        have = fmt(rpr)
        order = ["rStyle", "rFonts", "b", "bCs", "i", "iCs"]
        for name, want, now in (("b", f[0], have[0]), ("i", f[1], have[1])):
            if want == now:
                continue
            for el in rpr.findall(qn(f"w:{name}")):
                rpr.remove(el)
            if want:
                before = order[:order.index(name)]
                at = sum(1 for c in rpr if local(c) in before)
                rpr.insert(at, OxmlElement(f"w:{name}"))
        if f[2] != have[2]:
            for el in rpr.findall(qn("w:vertAlign")):
                rpr.remove(el)
            if f[2]:
                va = OxmlElement("w:vertAlign")
                va.set(qn("w:val"), f[2])
                late = {"rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath"}
                at = next((i for i, c in enumerate(rpr) if local(c) in late), len(rpr))
                rpr.insert(at, va)
        return rpr if len(rpr) else None

    def delete_object(self, el):
        """Wrap every run of an object in w:del."""
        el = copy.deepcopy(el)
        if local(el) in ("oMath", "oMathPara"):
            d = self.change("del")
            d.append(el)
            return d
        holder = OxmlElement("w:p")
        holder.append(el)
        for r in list(holder.iter(qn("w:r"))):
            if any(local(a) == "del" for a in r.iterancestors()):
                continue
            for t in r.iter(qn("w:t")):
                t.tag = qn("w:delText")
            for t in r.iter(qn("w:instrText")):
                t.tag = qn("w:delInstrText")
            d = self.change("del")
            r.addprevious(d)
            d.append(r)
        return holder[0]

    def emit(self, p, ops: list[tuple[str, object, object]]) -> None:
        """ops: ("keep"|"del", Unit, None) or ("ins", char, rPr). Rebuild p from them."""
        for el in list(p):
            if local(el) != "pPr":
                p.remove(el)
        i = 0
        while i < len(ops):
            op, u, rpr = ops[i]
            if op == "ins":
                j = i
                w = self.change("ins")
                while j < len(ops) and ops[j][0] == "ins":
                    k = j
                    while k < len(ops) and ops[k][0] == "ins" and ops[k][2] is ops[j][2]:
                        k += 1
                    w.append(self.run("".join(o[1] for o in ops[j:k]), ops[j][2]))
                    j = k
                p.append(w)
                i = j
                continue
            j = i + 1
            if u.kind == "char":
                while (j < len(ops) and ops[j][0] == op and ops[j][1].kind == "char"
                       and ops[j][1].rpr is u.rpr and ops[j][1].ins is u.ins):
                    j += 1
                els = [self.run("".join(o[1].text for o in ops[i:j]), u.rpr, op == "del")]
                if op == "del":
                    d = self.change("del")
                    d.extend(els)
                    els = [d]
            elif op == "del" and u.kind == "object":
                els = [self.delete_object(e) for e in u.els]
            else:
                els = u.els
            i = j
            if u.ins is not None:
                # Deleting inside a pending insertion stays tracked even for the same author:
                # it may be text the author typed in Word.
                w = OxmlElement("w:ins")
                for k, v in u.ins.attrib.items():
                    w.set(k, v)
                w.extend(els)
                els = [w]
            p.extend(els)

    def rewrite(self, p, new: list[New], drop: set[int]) -> None:
        units = read_units(p)
        objs = {u.num: u for u in units if u.num}
        kept = [n.num for n in new if n.num]
        if bad := [n for n in kept if n not in objs]:
            raise EditError(f"no object [[{bad[0]}]] in this paragraph")
        if kept != sorted(set(kept)):
            raise EditError("objects [[n]] must each appear once and in their original order")
        if lost := [n for n in objs if n not in kept and n not in drop]:
            raise EditError("the new text leaves out " + ", ".join(
                f"[[{n}: {object_label(objs[n].els)[:40]}]]" for n in lost)
                + '; keep the marker, or list it in "drop"')
        vis = [u for u in units if u.kind != "hidden"]
        # a space's formatting is invisible, so it never counts as a change
        def key_old(u): return ("obj", u.num) if u.num else (u.text, None if u.text.isspace() else fmt(u.rpr))
        def key_new(n): return ("obj", n.num) if n.num else (n.text, None if n.text.isspace() else n.f)
        a, b = tokens(vis, key_old), tokens(new, key_new)
        sm = difflib.SequenceMatcher(None, [t[0] for t in a], [t[0] for t in b], autojunk=False)
        state: dict[int, str] = {}
        inserts: dict[int, list] = {}      # position in vis -> new chars placed there
        starts = [0]
        for _, its in a:
            starts.append(starts[-1] + len(its))
        # changes separated only by a space read better as one phrase
        codes: list[list] = []
        for op in map(list, sm.get_opcodes()):
            if (len(codes) > 1 and op[0] != "equal" and codes[-1][0] == "equal"
                    and all(x.kind == "char" and x.text.isspace()
                            for _, its in a[codes[-1][1]:codes[-1][2]] for x in its)):
                codes.pop()
                codes[-1] = ["replace", codes[-1][1], op[2], codes[-1][3], op[4]]
            else:
                codes.append(op)
        for tag, i1, i2, j1, j2 in codes:
            for k in range(starts[i1], starts[i2]):
                state[id(vis[k])] = "keep" if tag == "equal" else "del"
            if tag in ("insert", "replace"):
                chars = [n for _, its in b[j1:j2] for n in its]
                if any(n.num for n in chars):
                    raise EditError("could not line up the [[n]] objects; make the edit smaller")
                at = starts[i2] if tag == "replace" else starts[i1]
                near = vis[starts[i1]:starts[i2]] or vis[max(at - 1, 0):at] or vis[at:at + 1]
                base = next((u.rpr for u in near if u.kind == "char"), None)
                if base is None:
                    base = next((u.rpr for u in vis if u.kind == "char"), None)
                cache: dict[tuple, object] = {}
                for n in chars:
                    if n.f not in cache:
                        cache[n.f] = self.new_rpr(base, n.f)
                inserts[at] = [("ins", n.text, cache[n.f]) for n in chars]
        ops, k = [], 0
        for u in units:
            if u.kind == "hidden":
                ops.append(("keep", u, None))
                continue
            ops.extend(inserts.pop(k, []))
            ops.append((state[id(u)], u, None))
            k += 1
        ops.extend(inserts.pop(k, []))
        self.emit(p, ops)

    def mark(self, p, tag: str) -> None:
        """Track the paragraph mark itself as inserted or deleted."""
        ppr = p.get_or_add_pPr()
        rpr = ppr.find(qn("w:rPr"))
        if rpr is None:
            rpr = OxmlElement("w:rPr")
            late = [c for c in ppr if local(c) in ("sectPr", "pPrChange")]
            late[0].addprevious(rpr) if late else ppr.append(rpr)
        rpr.insert(0, self.change(tag))

    def delete(self, p) -> None:
        units = read_units(p)
        self.emit(p, [("keep" if u.kind == "hidden" else "del", u, None) for u in units])
        if local(p.getparent()) != "tc":
            self.mark(p, "del")

    def insert_after(self, ref, text: str, style: str | None):
        p = OxmlElement("w:p")
        heading = re.compile(r"heading|title", re.I)
        if not style and heading.match(style_name(self.doc, ref)):
            # body text under a heading looks like the next body paragraph, not the heading
            ref_like = next((q for q in ref.itersiblings(qn("w:p"))
                             if visible_text(q).strip() and not heading.match(style_name(self.doc, q))), None)
        else:
            ref_like = ref
        old = ref_like.find(qn("w:pPr")) if ref_like is not None else None
        if style:
            try:
                sid = self.doc.styles[style].style_id
            except KeyError:
                raise EditError(f"the document has no style {style!r}") from None
            p.get_or_add_pPr().style = sid
        elif old is not None:
            ppr = copy.deepcopy(old)
            for c in list(ppr):
                if local(c) in ("sectPr", "rPr", "pPrChange"):
                    ppr.remove(c)
            p.append(ppr)
        base = None if style or ref_like is None else next(
            (u.rpr for u in read_units(ref_like) if u.kind == "char"), None)
        if base is not None:
            base = self.new_rpr(base, (False, False, None))
        cache: dict[tuple, object] = {}
        ops = []
        for n in parse(text):
            if n.num:
                raise EditError("a new paragraph cannot hold [[n]] objects")
            if n.f not in cache:
                cache[n.f] = self.new_rpr(base, n.f)
            ops.append(("ins", n.text, cache[n.f]))
        self.emit(p, ops)
        self.mark(p, "ins")
        ref.addnext(p)
        return p

    def comment(self, p, text: str) -> None:
        c = self.doc.part._comments_part.comments.add_comment(
            text=text, author=self.author, initials=self.author[:2].upper())
        cid = str(c.comment_id)
        start, end = OxmlElement("w:commentRangeStart"), OxmlElement("w:commentRangeEnd")
        start.set(qn("w:id"), cid)
        end.set(qn("w:id"), cid)
        ppr = p.find(qn("w:pPr"))
        ppr.addnext(start) if ppr is not None else p.insert(0, start)
        r, ref = OxmlElement("w:r"), OxmlElement("w:commentReference")
        ref.set(qn("w:id"), cid)
        r.append(ref)
        p.extend([end, r])


# ==========================================================================
# Whole document
# ==========================================================================

def paragraphs(root) -> list:
    """Paragraphs in order, tables and text boxes included; no fallback duplicates."""
    return [p for p in root.iter(qn("w:p"))
            if not any(local(a) == "Fallback" for a in p.iterancestors())]


def locked(paras) -> set[int]:
    """Paragraphs that a multi-paragraph field runs through, e.g. an EndNote bibliography."""
    out, depth = set(), 0
    for i, p in enumerate(paras, 1):
        inside = depth > 0
        for c in p.iter(qn("w:fldChar")):
            t = c.get(qn("w:fldCharType"))
            depth += {"begin": 1, "end": -1}.get(t, 0)
        if inside or depth > 0:
            out.add(i)
    return out


def style_name(doc, p) -> str:
    ppr = p.find(qn("w:pPr"))
    s = ppr.find(qn("w:pStyle")) if ppr is not None else None
    if s is None:
        return ""
    sid = s.get(qn("w:val"))
    return next((st.name for st in doc.styles if st.style_id == sid), sid)


def cmd_show(args) -> None:
    doc = Document(str(args.file))
    paras = paragraphs(doc.element.body)
    lock = locked(paras)
    for i, p in enumerate(paras, 1):
        text = to_markup(read_units(p))
        if not text.strip():
            continue
        tags = [t for t in (style_name(doc, p),
                            "table" if any(local(a) == "tc" for a in p.iterancestors()) else "",
                            "locked field" if i in lock else "") if t and t != "Normal"]
        ids = claims_of(p)
        print(f"[{i}]{' {' + ', '.join(ids) + '}' if ids else ''}"
              f"{' (' + ', '.join(tags) + ')' if tags else ''} {text}")
    where = {}
    for i, p in enumerate(paras, 1):
        for c in p.iter(qn("w:commentReference")):
            where[int(c.get(qn("w:id")))] = i
    for c in doc.comments:
        print(f"comment {c.comment_id} on [{where.get(c.comment_id, '?')}] by {c.author}: {c.text}")


def cmd_find(args) -> None:
    doc = Document(str(args.file))
    rx = [re.compile(r, re.I) for r in args.regex]
    parts = [("", doc.element.body)]
    for rel in doc.part.rels.values():
        kind = rel.reltype.rsplit("/", 1)[-1]
        if kind in ("footnotes", "endnotes", "header", "footer", "comments") and not rel.is_external:
            parts.append((kind, etree.fromstring(rel.target_part.blob)))
    total = 0
    for name, root in parts:
        for i, p in enumerate(paragraphs(root), 1):
            text = visible_text(p)
            hits = sorted({m.group(0) for r in rx for m in r.finditer(text) if m.group(0)})
            if hits:
                total += 1
                print(f"[{name + ' ' if name else ''}{i}] {', '.join(hits)} | {text}")
    print(f"{total} paragraph(s) match")


def plain(ns: list[New]) -> str:
    return "".join(f"[[{n.num}]]" if n.num else n.text for n in ns)


def cmd_edit(args) -> None:
    if args.out.exists() and not args.force:
        sys.exit(f"ERROR {args.out} exists; pick another name, or pass --force to update it")
    doc = Document(str(args.file))
    edits = json.loads(args.edits.read_text(encoding="utf-8"))
    paras = paragraphs(doc.element.body)
    lock = locked(paras)
    w = Writer(doc, args.author)
    changed: dict[int, list[dict]] = {}
    tails: dict[int, object] = {}
    try:
        for n, e in enumerate(edits, 1):
            unknown = set(e) - {"p", "after", "old", "new", "text", "delete", "comment", "style", "drop", "claims"}
            i = e.get("p", e.get("after"))
            where = f"edit {n} (paragraph {i})"
            if unknown or not isinstance(i, int) or not 1 <= i <= len(paras):
                raise EditError(f"{where}: bad keys {sorted(unknown)} or paragraph number")
            changed.setdefault(i, []).append(e)
            p = paras[i - 1]
            try:
                if "after" in e:
                    tails[i] = w.insert_after(tails.get(i, p), e["text"], e.get("style"))
                    if e.get("comment"):
                        w.comment(tails[i], e["comment"])
                    if "claims" in e:
                        set_claims(doc.element.body, tails[i], e["claims"])
                    continue
                writes = "old" in e or "text" in e or e.get("delete")
                if writes and i in lock:
                    raise EditError("this paragraph belongs to a generated field (bibliography, "
                                    "table of contents); change it in Word")
                if not writes and not e.get("comment") and "claims" not in e:
                    raise EditError("nothing to do")
                if e.get("delete"):
                    objs = {u.num: u for u in read_units(p) if u.num}
                    if lost := set(objs) - set(e.get("drop", [])):
                        raise EditError("deleting it also deletes " + ", ".join(
                            f"[[{k}: {object_label(objs[k].els)[:40]}]]" for k in sorted(lost))
                            + '; list them in "drop" if that is intended')
                    w.delete(p)
                elif writes:
                    if "old" in e:
                        cur = to_markup(read_units(p))
                        if (c := cur.count(e["old"])) != 1:
                            raise EditError(f'"old" occurs {c} times, need exactly 1: {e["old"][:60]!r}')
                        target = parse(cur.replace(e["old"], e["new"]))
                    else:
                        target = parse(e["text"])
                    w.rewrite(p, target, set(e.get("drop", [])))
                    got = plain(parse(to_markup(read_units(p))))
                    norm = lambda s: re.sub(r"\[\[\d+\]\]", "[[]]", s)
                    if norm(got) != norm(plain(target)):
                        raise EditError("internal check failed: the result differs from the request")
                if e.get("comment"):
                    w.comment(p, e["comment"])
                if "claims" in e:
                    set_claims(doc.element.body, p, e["claims"])
            except EditError as err:
                raise EditError(f"{where}: {err}") from None
            except KeyError as err:
                raise EditError(f"{where}: missing key {err}") from None
    except EditError as err:
        sys.exit(f"ERROR {err}\nnothing was written")
    doc.save(str(args.out))
    print(f"wrote {args.out}: {len(edits)} edit(s) in {len(changed)} place(s), author {args.author}")


def cmd_new(args) -> None:
    from docx.enum.text import WD_LINE_SPACING
    from docx.shared import Pt, RGBColor

    if args.out.exists():
        sys.exit(f"ERROR {args.out} exists; revise it with `edit`")
    doc = Document()
    for name, size in (("Normal", 12), ("Title", 16), ("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 12)):
        st = doc.styles[name]
        rpr = st.element.get_or_add_rPr()
        for old in rpr.findall(qn("w:rFonts")):
            rpr.remove(old)
        st.font.name = "Times New Roman"
        rpr.find(qn("w:rFonts")).set(qn("w:eastAsia"), "SimSun")
        st.font.size = Pt(size)
        if name != "Normal":
            st.font.color.rgb = RGBColor(0, 0, 0)
            st.font.bold = True
    body = doc.styles["Normal"].paragraph_format
    body.line_spacing_rule, body.space_after = WD_LINE_SPACING.ONE_POINT_FIVE, Pt(8)

    def fill(par, text: str) -> None:
        for n in parse(text):
            if n.num:
                raise EditError("a new document cannot hold [[n]] objects")
            r = par.runs[-1] if par.runs else None
            if r is None or (bool(r.bold), bool(r.italic), "superscript" if r.font.superscript else
                             "subscript" if r.font.subscript else None) != n.f:
                r = par.add_run()
                r.bold, r.italic = n.f[0] or None, n.f[1] or None
                if n.f[2]:
                    setattr(r.font, n.f[2], True)
            r.text += n.text

    styles = {"title": "Title", "h1": "Heading 1", "h2": "Heading 2", "h3": "Heading 3", "p": "Normal"}
    try:
        for b in json.loads(args.source.read_text(encoding="utf-8")):
            ids = b.pop("claims", [])
            (kind, val), = b.items()
            if kind == "table":
                t = doc.add_table(rows=len(val), cols=max(map(len, val)), style="Table Grid")
                for i, row in enumerate(val):
                    for j, cell in enumerate(row):
                        fill(t.cell(i, j).paragraphs[0], f"**{cell}**" if i == 0 else str(cell))
                doc.add_paragraph()
            elif kind in styles:
                par = doc.add_paragraph(style=styles[kind])
                fill(par, val)
                set_claims(doc.element.body, par._p, ids)
            else:
                raise EditError(f"unknown block {kind!r}; use {', '.join([*styles, 'table'])}")
    except (EditError, ValueError) as err:
        sys.exit(f"ERROR {err}\nnothing was written")
    doc.save(str(args.out))
    print(f"wrote {args.out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("show")
    p.add_argument("file", type=Path)
    p.set_defaults(fn=cmd_show)
    p = sub.add_parser("find")
    p.add_argument("file", type=Path)
    p.add_argument("regex", nargs="+")
    p.set_defaults(fn=cmd_find)
    p = sub.add_parser("new")
    p.add_argument("out", type=Path)
    p.add_argument("--from", dest="source", type=Path, required=True)
    p.set_defaults(fn=cmd_new)
    p = sub.add_parser("edit")
    p.add_argument("file", type=Path)
    p.add_argument("--edits", type=Path, required=True)
    p.add_argument("-o", "--out", type=Path, required=True)
    p.add_argument("--author", default="Jianhua")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_edit)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
