#!/usr/bin/env python3
"""Phase 0 extraction for any book PDF: probe it, build source/toc.json, write per-chapter extracts.

Run with pypdf available, for example:
    uv run --no-project --with pypdf==7.3.1 python scripts/extract_pdf.py probe   source/book.pdf
    uv run --no-project --with pypdf==7.3.1 python scripts/extract_pdf.py toc     source/book.pdf
    uv run --no-project --with pypdf==7.3.1 python scripts/extract_pdf.py extract source/book.pdf

Needs poppler-utils (pdftotext, pdfinfo) for text. All output stays under source/ (gitignored).

probe    Page count, text layer, bookmarks, page labels, printed-page offset, and the front-matter lines
         that name the edition. Read it before anything else.
toc      Builds source/toc.json from the PDF's bookmarks (outline) and page labels. If the PDF has no
         bookmarks it exits 2: write source/toc.json by hand from the printed contents pages (same shape).
extract  Reads source/toc.json and writes source/extracted/<id>.md per chapter or appendix, with
         <!-- p.N --> markers (printed page numbers), headings restored, running headers removed.

Page numbers: `page` is the printed page label when it is an arabic number, else None. `pdf_page` is
1-based. A book page fetch uses `pdf_page = page + page_offset`.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

CHAPTER_RE = re.compile(r"^(?:chapter\s+)?(\d{1,2})(?:[.:]|\s)\s*(.+)$", re.I)
APPENDIX_RE = re.compile(r"^appendix\s+([A-Z])(?:[.:]|\s)\s*(.+)$", re.I)
PART_RE = re.compile(r"^part\s+([IVXLC]+|\d+)(?:[.:]|\s)\s*(.*)$", re.I)

LINE_HYPHENS = ("­", "‐")  # soft hyphen and the typesetter's hyphen: always a line-break artifact


class ExtractionError(Exception):
    """A problem with the PDF or toc.json that a person has to resolve."""


# --------------------------------------------------------------------------- poppler helpers


def _run(args: list[str]) -> str:
    try:
        return subprocess.run(args, check=True, capture_output=True, text=True).stdout
    except FileNotFoundError as exc:
        raise ExtractionError(f"{args[0]} not found: install poppler-utils") from exc
    except subprocess.CalledProcessError as exc:
        raise ExtractionError(f"{' '.join(args)} failed: {exc.stderr.strip()}") from exc


def page_text(pdf: Path, pdf_page: int, layout: bool = True) -> str:
    args = ["pdftotext", "-f", str(pdf_page), "-l", str(pdf_page)]
    if layout:
        args.append("-layout")
    return _run([*args, str(pdf), "-"])


# --------------------------------------------------------------------------- pypdf helpers


def _reader(pdf: Path):  # type: ignore[no-untyped-def]  # pypdf is an optional runtime dependency
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ExtractionError("pypdf missing: run with `uv run --no-project --with pypdf==7.3.1 python ...`") from exc
    if not pdf.exists():
        raise ExtractionError(f"missing {pdf}")
    return PdfReader(str(pdf))


def printed_pages(labels: list[str]) -> tuple[list[int | None], int | None, bool]:
    """Printed page number per PDF page, the dominant offset, and whether the offset holds everywhere."""
    printed: list[int | None] = [int(lab) if lab.isdigit() else None for lab in labels]
    offsets = Counter(i + 1 - p for i, p in enumerate(printed) if p is not None)
    if not offsets:
        return printed, None, False
    offset, _ = offsets.most_common(1)[0]
    return printed, offset, len(offsets) == 1


@dataclass
class Entry:
    depth: int
    title: str
    pdf_page: int  # 1-based
    children: list[Entry] = field(default_factory=list)


def outline(reader) -> list[Entry]:  # type: ignore[no-untyped-def]
    flat: list[tuple[int, str, int]] = []

    def walk(items: list, depth: int) -> None:  # type: ignore[type-arg]
        for it in items:
            if isinstance(it, list):
                walk(it, depth + 1)
            else:
                page = reader.get_destination_page_number(it)
                if page is not None:
                    flat.append((depth, " ".join(str(it.title).split()), page + 1))

    walk(reader.outline, 0)
    roots: list[Entry] = []
    stack: list[Entry] = []
    for depth, title, page in flat:
        e = Entry(depth, title, page)
        while stack and stack[-1].depth >= depth:
            stack.pop()
        (stack[-1].children if stack else roots).append(e)
        stack.append(e)
    return roots


# --------------------------------------------------------------------------- probe


def probe(pdf: Path) -> int:
    reader = _reader(pdf)
    n = len(reader.pages)
    meta = reader.metadata or {}
    print(f"file: {pdf}\npages: {n}\ntitle: {meta.get('/Title')}\nauthor: {meta.get('/Author')}")
    sample = [p for p in (n // 5, n // 3, n // 2, 2 * n // 3) if p >= 1]
    chars = [len(page_text(pdf, p, layout=False).strip()) for p in sample]
    print(f"text layer: chars on sample pages {sample} = {chars}")
    if max(chars, default=0) < 200:
        print("WARNING: little or no text layer; the PDF may be scanned and need OCR (a separate unit).")
    labels = list(reader.page_labels)
    _, offset, consistent = printed_pages(labels)
    print(f"page labels: first {labels[:4]} ... {labels[-2:]}")
    print(f"printed page offset: {offset} (pdf_page = page + offset){'' if consistent else '; NOT uniform, check'}")
    roots = outline(reader)
    if not roots:
        print("bookmarks: none. Build source/toc.json by hand from the printed contents pages.")
    else:
        depth = 0

        def d(e: Entry, k: int) -> None:
            nonlocal depth
            depth = max(depth, k)
            for c in e.children:
                d(c, k + 1)

        for r in roots:
            d(r, 0)
        print(f"bookmarks: {len(roots)} top-level, depth {depth + 1}")
        for r in roots:
            print(f"  p{r.pdf_page:>4}  {r.title}  ({len(r.children)} children)")
    print("\nfront matter lines mentioning edition, release, printing or copyright:")
    pat = re.compile(r"edition|release|printing|revision|copyright|©|isbn", re.I)
    for p in range(1, min(n, 14) + 1):
        for line in page_text(pdf, p, layout=False).splitlines():
            if pat.search(line) and len(line.strip()) < 140:
                print(f"  pdf p{p}: {line.strip()}")
    return 0


# --------------------------------------------------------------------------- toc


def _node(e: Entry, printed: list[int | None], base: int) -> list[dict]:
    out = []
    for c in e.children:
        out.append({"level": c.depth - base, "title": c.title, "pdf_page": c.pdf_page, "page": printed[c.pdf_page - 1]})
        out.extend(_node(c, printed, base))
    return out


def build_toc(pdf: Path, out: Path) -> int:
    reader = _reader(pdf)
    roots = outline(reader)
    if not roots:
        raise ExtractionError("no bookmarks: write source/toc.json by hand from the printed contents pages")
    printed, offset, consistent = printed_pages(list(reader.page_labels))
    parts: list[dict] = []
    chapters: list[dict] = []
    front: list[dict] = []
    back: list[dict] = []

    def add_chapter(e: Entry, part: int | None) -> bool:
        if m := APPENDIX_RE.match(e.title):
            kind, num, title = "appendix", ord(m.group(1).upper()) - 64, m.group(2)
            mid = f"ap{num:02d}"
        elif m := CHAPTER_RE.match(e.title):
            kind, num, title = "chapter", int(m.group(1)), m.group(2)
            mid = f"ch{num:02d}"
        else:
            return False
        chapters.append(
            {
                "id": mid,
                "kind": kind,
                "number": num,
                "title": title.strip(),
                "part": part,
                "pdf_page": e.pdf_page,
                "page": printed[e.pdf_page - 1],
                "toc": _node(e, printed, e.depth),
            }
        )
        return True

    for r in roots:
        if m := PART_RE.match(r.title):
            num = len(parts) + 1
            part = {"number": num, "title": (m.group(2) or r.title).strip(), "pdf_page": r.pdf_page, "chapters": []}
            parts.append(part)
            for c in r.children:
                if add_chapter(c, num):
                    part["chapters"].append(chapters[-1]["id"])
            continue
        if add_chapter(r, None):
            continue
        item = {"title": r.title, "pdf_page": r.pdf_page, "page": printed[r.pdf_page - 1]}
        (back if chapters else front).append(item)
    if not chapters:
        raise ExtractionError("no bookmark looked like a chapter; adjust CHAPTER_RE or write toc.json by hand")

    # End pages: a chapter runs until the next chapter, part opener or back-matter item starts.
    starts = sorted({c["pdf_page"] for c in chapters} | {p["pdf_page"] for p in parts} | {b["pdf_page"] for b in back})
    last = len(reader.pages)
    for ch in chapters:
        nxt = next((s for s in starts if s > ch["pdf_page"]), last + 1)
        ch["end_pdf_page"] = nxt - 1
        ch["end_page"] = printed[nxt - 2]
        toc = ch["toc"]
        for i, e in enumerate(toc):
            following = next((f["pdf_page"] for f in toc[i + 1 :] if f["level"] <= e["level"]), None)
            e["end_pdf_page"] = max(e["pdf_page"], following) if following else ch["end_pdf_page"]
            e["end_page"] = printed[e["end_pdf_page"] - 1]
    doc = {
        "source": str(pdf),
        "title": (reader.metadata or {}).get("/Title"),
        "edition": None,
        "page_offset": offset,
        "page_offset_uniform": consistent,
        "pdf_pages": last,
        "notes": [
            "Fill `edition` from the copyright page (see `probe`).",
            "level 1 = top heading inside a chapter; deeper levels count up.",
        ],
        "front_matter": front,
        "parts": parts,
        "chapters": chapters,
        "back_matter": back,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for ch in chapters:
        n1 = sum(e["level"] == 1 for e in ch["toc"])
        print(f"{ch['id']} p{ch['page']}-{ch['end_page']}  {ch['title'][:55]:55} {n1} top headings")
    print(f"wrote {out}  (offset {offset}{'' if consistent else ', not uniform'})")
    return 0


# --------------------------------------------------------------------------- extract


def _norm(line: str) -> str:
    return re.sub(r"\d+|[ivxlc]+$", "#", line.strip().lower())


def running_lines(pages: list[list[str]]) -> set[str]:
    """First and last lines that recur (digits ignored) on a quarter of the pages: running heads and footers."""
    edges = Counter()
    for lines in pages:
        body = [ln for ln in lines if ln.strip()]
        for ln in body[:2] + body[-2:]:
            edges[_norm(ln)] += 1
    return {k for k, v in edges.items() if len(pages) >= 4 and v >= max(3, len(pages) // 4)}


def clean(lines: list[str], running: set[str]) -> str:
    lines = [ln.rstrip() for ln in lines]
    body = [ln for ln in lines if ln.strip()]
    edge = set(body[:2] + body[-2:])
    lines = [ln for ln in lines if not (ln in edge and (_norm(ln) in running or re.fullmatch(r"\s*[\divxlc]+\s*", ln)))]
    indents = [len(ln) - len(ln.lstrip()) for ln in lines if ln.strip()]
    margin = min(indents) if indents else 0
    lines = [ln[margin:] for ln in lines]
    for i in range(len(lines) - 1):
        if lines[i].endswith(LINE_HYPHENS):
            head, _, rest = lines[i + 1].lstrip().partition(" ")
            lines[i], lines[i + 1] = lines[i][:-1] + head, rest
    out: list[str] = []
    for ln in lines:
        if ln.strip() or (out and out[-1].strip()):
            out.append(ln)
    return "\n".join(out).strip("\n")


def extract(pdf: Path, toc_path: Path, out_dir: Path) -> int:
    if not toc_path.exists():
        raise ExtractionError(f"missing {toc_path}: run `toc` first, or write it by hand")
    toc = json.loads(toc_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)

    def render(title: str, first: int, last: int, headings: dict[str, int]) -> str:
        raw = [page_text(pdf, p).replace("\f", "").splitlines() for p in range(first, last + 1)]
        running = running_lines(raw)
        printed_first = first - (toc["page_offset"] or 0)
        out = [f"# {title}", "", f"<!-- pdf pages {first}-{last}; printed = pdf - {toc['page_offset']} -->", ""]
        for i, lines in enumerate(raw):
            pdf_p = first + i
            num = printed_first + i
            marker = f"<!-- p.{num} -->" if num >= 1 and toc["page_offset"] is not None else f"<!-- pdf.{pdf_p} -->"
            text = clean(lines, running)
            if re.search(r"^\s*\[1\]\s", text, re.M) and "<!-- references -->" not in out:
                out += ["<!-- references -->"]
            text = re.sub(r"^.+$", lambda m: _heading(m.group(0), headings), text, flags=re.M)
            out += [marker, text, ""]
        return "\n".join(out)

    for ch in toc["chapters"]:
        headings = {" ".join(e["title"].lower().split()): e["level"] for e in ch["toc"]}
        label = "Appendix" if ch["kind"] == "appendix" else "Chapter"
        num = chr(64 + ch["number"]) if ch["kind"] == "appendix" else ch["number"]
        text = render(f"{label} {num}: {ch['title']}", ch["pdf_page"], ch["end_pdf_page"], headings)
        (out_dir / f"{ch['id']}.md").write_text(text, encoding="utf-8")
        print(f"wrote {out_dir / (ch['id'] + '.md')}")
    for item in toc.get("back_matter", []):
        if item["title"].lower().startswith("glossary"):
            nxt = [b["pdf_page"] for b in toc["back_matter"] if b["pdf_page"] > item["pdf_page"]]
            end = min(nxt) - 1 if nxt else toc["pdf_pages"]
            (out_dir / "glossary.md").write_text(
                render("Glossary (book back matter)", item["pdf_page"], end, {}), encoding="utf-8"
            )
            print(f"wrote {out_dir / 'glossary.md'} (for checking term coverage only)")
    return 0


def _heading(line: str, headings: dict[str, int]) -> str:
    level = headings.get(" ".join(line.lower().split()))
    return f"\n{'#' * (level + 1)} {line.strip()}\n" if level else line


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["probe", "toc", "extract"])
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--toc", type=Path, default=Path("source/toc.json"))
    ap.add_argument("--out", type=Path, default=Path("source/extracted"))
    args = ap.parse_args()
    try:
        if args.command == "probe":
            return probe(args.pdf)
        if args.command == "toc":
            return build_toc(args.pdf, args.toc)
        return extract(args.pdf, args.toc, args.out)
    except ExtractionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
