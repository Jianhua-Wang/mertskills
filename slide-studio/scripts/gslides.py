# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0", "pyyaml>=6", "pillow>=10", "lxml>=5", "pymupdf>=1.24"]
# ///
"""Move local files into Google Slides. Edits to a live deck go through the
Google Slides connector; this script only does what the connector cannot.

Usage:
    uv run scripts/gslides.py create deck.yaml [--title T]   # first build only
    uv run scripts/gslides.py images new1.png [new2.png ...] # upload for an in-place swap
    uv run scripts/gslides.py render ID --out DIR            # PDF, slide PNGs, contact sheet
    uv run scripts/gslides.py cleanup ID                     # trash an `images` carrier

`create` builds the .pptx in a temporary folder, converts it to Google Slides
and records the deck in gslides.json next to deck.yaml. It refuses to run when
gslides.json exists, because a change belongs in the deck that is already there.

`images` puts the files into a private temporary deck, one per slide, so the
connector can read a short-lived image URL for each. Nothing is made public.

Sign in once: gcloud auth login --enable-gdrive-access
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

API = "https://www.googleapis.com"
SLIDES_MIME = "application/vnd.google-apps.presentation"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
GOOGLE_CJK_FONT = "Noto Sans SC"
CARRIER = {"slideStudio": "carrier"}
LOGIN = "gcloud auth login --enable-gdrive-access"


def token() -> str:
    try:
        r = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("ERROR gcloud is not installed")
    if r.returncode:
        sys.exit(f"ERROR not signed in to Google. Run: {LOGIN}")
    return r.stdout.strip()


def call(method: str, url: str, body: bytes | None = None, ctype: str | None = None) -> bytes:
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {token()}")
    if ctype:
        req.add_header("Content-Type", ctype)
    # gcloud's Drive quota is shared by all its users, so a rate limit is common and brief.
    for wait in (10, 20, 40, 60, 0):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            code, detail = e.code, e.read().decode("utf-8", "replace")
        limited = code == 429 or (code == 403 and "ratelimitexceeded" in detail.lower())
        if not (limited and wait):
            break
        print(f"Google Drive is rate limiting; retrying in {wait} s", file=sys.stderr)
        time.sleep(wait)
    if "insufficient" in detail.lower() and "scope" in detail.lower():
        sys.exit(f"ERROR the gcloud login has no Drive access. Run: {LOGIN}")
    sys.exit(f"ERROR Google Drive returned {code}: {detail[:800]}")


def upload(pptx: Path, title: str, props: dict[str, str] | None = None) -> dict:
    meta = {"name": title, "mimeType": SLIDES_MIME}
    if props:
        meta["appProperties"] = props
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
            f"--{b}\r\nContent-Type: {PPTX_MIME}\r\n\r\n").encode() + pptx.read_bytes() \
        + f"\r\n--{b}--\r\n".encode()
    return json.loads(call("POST", f"{API}/upload/drive/v3/files?uploadType=multipart"
                                   "&fields=id,name,webViewLink", body,
                           f"multipart/related; boundary={b}"))


def set_cjk_font(pptx: Path) -> None:
    """Give Chinese text a font Google has. DengXian is missing there, and the
    fallback mixes two fonts, which leaves uneven glyphs and gaps."""
    import copy
    import re

    from build_deck import CJK_RE
    from pptx import Presentation
    from pptx.oxml.ns import qn
    from pptx.text.text import _Run

    pieces = re.compile(f"(?:{CJK_RE.pattern})+|(?:(?!{CJK_RE.pattern}).)+", re.S)
    prs = Presentation(str(pptx))
    for slide in prs.slides:
        for r in list(slide._element.iter(qn("a:r"))):
            text = r.find(qn("a:t")).text or ""
            if not CJK_RE.search(text):
                continue
            for chunk in pieces.findall(text):
                new = copy.deepcopy(r)
                new.find(qn("a:t")).text = chunk
                r.addprevious(new)
                if CJK_RE.search(chunk):
                    _Run(new, None).font.name = GOOGLE_CJK_FONT
                    latin = new.find(qn("a:rPr")).find(qn("a:latin"))
                    ea = copy.deepcopy(latin)
                    ea.tag = qn("a:ea")
                    latin.addnext(ea)
            r.getparent().remove(r)
    prs.save(str(pptx))


def cmd_create(args) -> None:
    import yaml

    import build_deck

    record = args.spec.resolve().parent / "gslides.json"
    if record.exists():
        old = json.loads(record.read_text(encoding="utf-8"))
        sys.exit(f"ERROR this talk already has a Google Slides deck: {old['url']}\n"
                 "Edit that deck in place (references/google-slides.md).")
    with tempfile.TemporaryDirectory() as tmp:
        pptx = Path(tmp) / "deck.pptx"
        try:
            report = build_deck.build(args.spec, pptx, build_deck.DEFAULT_TEMPLATE)
        except build_deck.SpecError as e:
            sys.exit(f"ERROR {e}")
        for issue in report.issues:
            print(issue)
        if report.errors:
            sys.exit("not uploaded: fix the errors first")
        set_cjk_font(pptx)
        meta = (yaml.safe_load(args.spec.read_text(encoding="utf-8")).get("meta") or {})
        f = upload(pptx, args.title or meta.get("title") or args.spec.resolve().parent.name)
    record.write_text(json.dumps({"id": f["id"], "url": f["webViewLink"], "title": f["name"]},
                                 ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"id:  {f['id']}\nurl: {f['webViewLink']}\nrecorded in {record}")


def make_carrier(images: list[Path], out: Path) -> None:
    from PIL import Image
    from pptx import Presentation

    prs = Presentation()
    for p in images:
        with Image.open(p) as im:
            w, h = im.size
        s = min(prs.slide_width / w, prs.slide_height / h)
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.shapes.add_picture(str(p), 0, 0, int(w * s), int(h * s))
    prs.save(str(out))


def cmd_images(args) -> None:
    missing = [str(p) for p in args.images if not p.is_file()]
    if missing:
        sys.exit("ERROR no such file: " + ", ".join(missing))
    with tempfile.TemporaryDirectory() as tmp:
        pptx = Path(tmp) / "images.pptx"
        make_carrier(args.images, pptx)
        f = upload(pptx, "slide-studio temporary images", CARRIER)
    print(f"carrier id: {f['id']}")
    for i, p in enumerate(args.images, 1):
        print(f"slide {i}: {p}")


def cmd_render(args) -> None:
    import render_deck

    args.out.mkdir(parents=True, exist_ok=True)
    pdf = args.out / "deck.pdf"
    mime = urllib.parse.quote("application/pdf", safe="")
    pdf.write_bytes(call("GET", f"{API}/drive/v3/files/{args.id}/export?mimeType={mime}"))
    pngs = render_deck.rasterize(pdf, args.out, 110)
    print(f"rendered {len(pngs)} slides\ncontact: {render_deck.contact_sheet(pngs, args.out)}")


def cmd_cleanup(args) -> None:
    url = f"{API}/drive/v3/files/{args.id}"
    f = json.loads(call("GET", f"{url}?fields=name,appProperties"))
    if (f.get("appProperties") or {}).get("slideStudio") != "carrier":
        sys.exit(f"ERROR {f.get('name')!r} is not a temporary image deck; left alone")
    call("PATCH", url, b'{"trashed": true}', "application/json")
    print("moved the temporary image deck to the trash")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("create")
    p.add_argument("spec", type=Path)
    p.add_argument("--title")
    p.set_defaults(fn=cmd_create)
    p = sub.add_parser("images")
    p.add_argument("images", nargs="+", type=Path)
    p.set_defaults(fn=cmd_images)
    p = sub.add_parser("render")
    p.add_argument("id")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(fn=cmd_render)
    p = sub.add_parser("cleanup")
    p.add_argument("id")
    p.set_defaults(fn=cmd_cleanup)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
