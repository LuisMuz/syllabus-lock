#!/usr/bin/env python3
"""Phase 0: source/toc.json -> the chapter->module plan, ledger units, and content stubs.

    python scripts/build_stubs.py plan    # print the map for the user's approval; write source/units.json
  "course": {"id": "<course-slug>", "title": "<Book Title>", "author": "<Author>",
             "edition": "<edition>"},

Both read source/course-plan.json (optional; every key has a default):
{
  "course": {"id": "<course-slug>", "title": "<Book Title>", "author": "<Author>", "edition": "<edition>"},
  "include": ["ch01", "ch02", "ap01"],          # default: every chapter, no appendices
  "fold_into_summary": ["Summary", "Conclusion"],  # headings that feed the module summary, not a section
  "split_threshold_pages": 14,                   # a top heading longer than this is flagged for splitting
  "unit_pages": 30,                              # target book pages per build unit
  "minutes_per_page": 3,
  "slugs": {"ch01": "<short-slug>"},
  "splits": {"ch02": {"<Top heading>": [{"title": "<Section title>", "covers": ["<sub-heading>", "..."]}]}}
}

Section rule: one section per level-1 heading inside a chapter, except folded headings. A heading listed in
`splits` becomes several sections, which together must cover its level-2 headings exactly. Section IDs
(<module>.sNN) are permanent once `write` has run: settle splits during `plan`, before content exists.
`write` refuses to overwrite a module.json whose content_status is not "stub".
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_FOLD = [
    "summary",
    "conclusion",
    "conclusions",
    "chapter summary",
    "wrapping up",
    "further reading",
    "references",
    "exercises",
    "notes",
]
STOP = {"the", "a", "an", "and", "of", "vs", "to", "it", "with", "your", "for", "in", "on"}


class PlanError(Exception):
    """The plan or toc.json is inconsistent; fix the input and re-run."""


def slugify(text: str, max_words: int = 6) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", text.lower().replace("’", "").replace("'", "")).split()
    kept = [w for w in words if w not in STOP] or words
    return "-".join(kept[:max_words]) or "section"


def load(root: Path) -> tuple[dict, dict]:
    toc_path = root / "source" / "toc.json"
    if not toc_path.exists():
        raise PlanError(f"missing {toc_path}: run extract_pdf.py toc first")
    toc = json.loads(toc_path.read_text(encoding="utf-8"))
    plan_path = root / "source" / "course-plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    return toc, plan


def included(toc: dict, plan: dict) -> list[dict]:
    wanted = plan.get("include")
    chapters = [c for c in toc["chapters"] if (c["id"] in wanted if wanted else c["kind"] == "chapter")]
    if not chapters:
        raise PlanError("no chapters selected: check `include` in course-plan.json")
    for c in chapters:
        if c.get("page") is None or c.get("end_page") is None:
            raise PlanError(f"{c['id']}: no printed page numbers; set page/end_page in toc.json by hand")
    return chapters


def sections(ch: dict, plan: dict) -> list[dict]:
    fold = {f.lower() for f in plan.get("fold_into_summary", DEFAULT_FOLD)}
    toc = ch["toc"]
    splits = plan.get("splits", {}).get(ch["id"], {})
    by_title = {e["title"]: e for e in toc}
    out: list[dict] = []
    top = [e for e in toc if e["level"] == 1 and e["title"].lower() not in fold]
    if not top:
        return [{"title": ch["title"], "pages": [ch["page"], ch["end_page"]], "covers": [ch["title"]], "subs": []}]
    for e in top:
        i = toc.index(e)
        subs = []
        for f in toc[i + 1 :]:
            if f["level"] == 1:
                break
            if f["level"] == 2:
                subs.append(f["title"])
        groups = splits.get(e["title"])
        if not groups:
            out.append(
                {"title": e["title"], "pages": [e["page"], e["end_page"]], "covers": [e["title"], *subs], "subs": subs}
            )
            continue
        covered = [t for g in groups for t in g["covers"]]
        if sorted(covered) != sorted(subs):
            raise PlanError(f"{ch['id']} {e['title']!r}: split covers {covered}, but the TOC has {subs}")
        for gi, g in enumerate(groups):
            start = e["page"] if gi == 0 else by_title[g["covers"][0]]["page"]
            end = by_title[g["covers"][-1]]["end_page"]
            out.append(
                {
                    "title": g["title"],
                    "pages": [start, end],
                    "covers": ([e["title"]] if gi == 0 else []) + g["covers"],
                    "subs": [],
                }
            )
    return out


def unit_groups(secs: list[dict], target: int) -> list[list[int]]:
    """Greedy split of a chapter's sections into units of about `target` pages, at section boundaries."""
    groups: list[list[int]] = [[]]
    pages = 0
    for i, s in enumerate(secs):
        n = s["pages"][1] - s["pages"][0] + 1
        if groups[-1] and pages + n > target:
            groups.append([])
            pages = 0
        groups[-1].append(i)
        pages += n
    return groups


def unit_id(module_id: str) -> str:
    return ("C" if module_id.startswith("ch") else "AX") + module_id[2:]


def plan_cmd(root: Path) -> int:
    toc, plan = load(root)
    chapters = included(toc, plan)
    threshold = plan.get("split_threshold_pages", 14)
    target = plan.get("unit_pages", 30)
    course = plan.get("course", {})
    print(f"# Plan: {course.get('title') or toc.get('title')}  ({toc.get('edition') or 'edition: fill in'})\n")
    print(f"Printed page = PDF page - {toc['page_offset']}. Modules: {len(chapters)}.\n")
    units: list[dict] = []
    checkpoints: dict[str, dict] = {}
    part_units: dict[object, list[str]] = {}
    total_secs = 0
    for idx, ch in enumerate(chapters):
        secs = sections(ch, plan)
        total_secs += len(secs)
        print(f"## {ch['id']} {ch['title']}  (pp. {ch['page']}–{ch['end_page']}, part {ch.get('part') or '-'})")
        for i, s in enumerate(secs, start=1):
            n = s["pages"][1] - s["pages"][0] + 1
            flag = ""
            if n > threshold and s["subs"]:
                flag = f"  << {n} pages: consider splitting at: {', '.join(s['subs'])}"
            print(f"  s{i:02d} pp. {s['pages'][0]}–{s['pages'][1]}  {s['title']}{flag}")
        if idx == 0:
            print("  unit: P1.4 (vertical slice, built before the other chapters)\n")
            continue
        groups = unit_groups(secs, target)
        base = unit_id(ch["id"])
        for gi, g in enumerate(groups):
            uid = base + ("abcdefgh"[gi] if len(groups) > 1 else "")
            first, last = secs[g[0]], secs[g[-1]]
            span = f"s{g[0] + 1:02d}" + (f"–s{g[-1] + 1:02d}" if len(g) > 1 else "")
            prev = units[-1]["id"] if units else "A"
            units.append(
                {
                    "id": uid,
                    "phase": 2,
                    "module": ch["id"],
                    "title": f"{ch['title']}: {span}" if len(groups) > 1 else ch["title"],
                    "status": "pending",
                    "depends_on": [prev],
                    "book_pages": [first["pages"][0], last["pages"][1]],
                    "finalizes_module": gi == len(groups) - 1,
                    "sub_steps": [
                        {"name": n, "status": "pending"}
                        for n in (
                            "sections",
                            "terms",
                            "quiz",
                            "flashcards",
                            "exercises",
                            "resources",
                            "validate",
                            "self-review",
                        )
                    ],
                    "resume_note": "",
                    "started": None,
                    "completed": None,
                    "verified": None,
                }
            )
            part_units.setdefault(ch.get("part") or 1, []).append(uid)
            print(f"  unit {uid}: {span}, pp. {first['pages'][0]}–{last['pages'][1]}")
        print()
    # One checkpoint per part, inserted after the part's last unit: cross-link terms, validate, tag.
    letters = iter("BCDEFGHIJKLMNOPQRSTUVWXYZ")
    ordered: list[dict] = []
    for u in units:
        ordered.append(u)
        for part, ids in part_units.items():
            if u["id"] == ids[-1]:
                cid = next(letters)
                tag = f"v0.{len(checkpoints) + 2}-part{part}"
                checkpoints[cid] = {"status": "pending", "date": None, "git_tag": tag, "depends_on": ids}
                ordered.append(
                    {
                        "id": cid,
                        "phase": 2,
                        "title": f"Checkpoint {cid}: cross-link part {part}, tag {tag}",
                        "status": "pending",
                        "depends_on": [u["id"]],
                        "sub_steps": [
                            {"name": n, "status": "pending"} for n in ("cross-link", "validate", "state", "git-tag")
                        ],
                        "resume_note": "",
                        "started": None,
                        "completed": None,
                        "verified": None,
                    }
                )
    # Chain each unit after the previous entry (unit or checkpoint), so the build order is the list order.
    for prev, cur in zip(ordered, ordered[1:], strict=False):
        cur["depends_on"] = [prev["id"]]
    out = root / "source" / "units.json"
    out.write_text(json.dumps({"units": ordered, "checkpoints": checkpoints}, indent=2) + "\n", encoding="utf-8")
    print(
        f"Totals: {len(chapters)} modules, {total_secs} sections, {len(units)} content units, "
        f"{len(checkpoints)} part checkpoints. Wrote {out.relative_to(root)} (for ledger.py add-units)."
    )
    return 0


def write_cmd(root: Path) -> int:
    toc, plan = load(root)
    chapters = included(toc, plan)
    course_meta = plan.get("course", {})
    for key in ("id", "title", "author", "edition"):
        if not course_meta.get(key):
            raise PlanError(f"course-plan.json: course.{key} is required before `write`")
    content = root / "content"
    per_page = plan.get("minutes_per_page", 3)
    parts: dict[int, dict] = {}
    for ch in chapters:
        mid = ch["id"]
        slug = plan.get("slugs", {}).get(mid) or slugify(ch["title"])
        mdir = content / "modules" / f"{mid}-{slug}"
        mfile = mdir / "module.json"
        part_no = ch.get("part") or 1
        part_title = next((p["title"] for p in toc.get("parts", []) if p["number"] == part_no), course_meta["title"])
        parts.setdefault(part_no, {"number": part_no, "title": part_title, "modules": []})["modules"].append(mid)
        if mfile.exists() and json.loads(mfile.read_text(encoding="utf-8")).get("content_status") != "stub":
            print(f"skip {mfile.relative_to(root)} (already has content)")
            continue
        secs = []
        for i, s in enumerate(sections(ch, plan), start=1):
            p = s["pages"]
            secs.append(
                {
                    "id": f"{mid}.s{i:02d}",
                    "title": s["title"],
                    "book_pages": p,
                    "file": f"sections/{i:02d}-{slugify(s['title'])}.md",
                    "estimated_minutes": max(10, (p[1] - p[0] + 1) * per_page),
                    "covers": s["covers"],
                    "terms": [],
                    "key_takeaways": [],
                }
            )
        module = {
            "id": mid,
            "part": part_no,
            "order": chapters.index(ch) + 1,
            "title": ch["title"],
            "slug": slug,
            "book_pages": [ch["page"], ch["end_page"]],
            "content_status": "stub",
            "summary": "",
            "learning_objectives": [],
            "prerequisites": [],
            "sections": secs,
        }
        mdir.mkdir(parents=True, exist_ok=True)
        mfile.write_text(json.dumps(module, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{mid} {slug}: {len(secs)} sections")
    course = {
        **{k: course_meta[k] for k in ("id", "title", "author", "edition")},
        "page_numbers": f"Printed page numbers of the {course_meta['edition']}.",
        "parts": [parts[k] for k in sorted(parts)],
    }
    (content / "course.json").write_text(json.dumps(course, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote content/course.json")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "write"])
    ap.add_argument("--root", type=Path, default=Path("."))
    args = ap.parse_args()
    try:
        return plan_cmd(args.root) if args.command == "plan" else write_cmd(args.root)
    except PlanError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
