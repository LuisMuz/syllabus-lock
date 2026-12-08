#!/usr/bin/env python3
"""Update docs/build/build-state.json without hand-editing JSON.

  scripts/ledger.py init --title "<App Name>" --pdf source/book.pdf   # create the ledger (P0, P1, A, X units)
  scripts/ledger.py add-units source/units.json                       # insert planned content units before X1
  scripts/ledger.py book edition "<edition>"                          # set a book field (edition, chapters, ...)
  scripts/ledger.py phase 1                                           # set current_phase
  scripts/ledger.py start P1.1                                        # in_progress, started=today
  scripts/ledger.py step P1.1 models done                             # mark a sub-step
  scripts/ledger.py note P1.1 "Models done. Next: alembic."           # resume_note
  scripts/ledger.py finish P1.1 "pytest: 12 passed; validate clean"   # done, completed, verified
  scripts/ledger.py status P1.1 blocked                               # pending|in_progress|done|blocked|needs_review
  scripts/ledger.py show [P1.1]

Every write recomputes totals and next_unit: the in_progress unit, else the first pending unit whose
dependencies are all done.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

LEDGER = Path("docs/build/build-state.json")
STATUSES = {"pending", "in_progress", "done", "blocked", "needs_review"}

# Units every course has, in build order. Content units (phase 2) are inserted before X1 by add-units.
BASE_UNITS: list[tuple[str, int, str, list[str], list[str]]] = [
    ("P0.1", 0, "Scaffold repo, CLAUDE.md, ledger", [], ["scaffold", "claude-md", "ledger"]),
    (
        "P0.2",
        0,
        "Probe and extract the PDF, plan chapter->module map (user approval), stubs",
        ["P0.1"],
        ["probe-edition", "toc", "extracts", "plan", "user-approval", "stubs", "units"],
    ),
    (
        "P1.1",
        1,
        "Backend core: models, migrations, content schemas, validator, sync CLI, typed errors",
        ["P0.2"],
        ["project-setup", "models", "migrations", "schemas", "validator", "sync-cli", "errors", "tests"],
    ),
    (
        "P1.2",
        1,
        "Backend API: Phase 1 endpoints, FTS5 search, export/import, OpenAPI types",
        ["P1.1"],
        ["routers", "search", "export-import", "openapi-types", "tests"],
    ),
    (
        "P1.3",
        1,
        "Frontend: design brief, shell, course map, reader, glossary, search, quiz, notes, dashboard",
        ["P1.2"],
        [
            "design-brief",
            "tokens",
            "shell-routing",
            "attribution-footer",
            "course-map",
            "reader",
            "glossary",
            "search",
            "quiz-player",
            "notes",
            "dashboard",
            "tests",
            "visual-review",
        ],
    ),
    (
        "P1.4",
        1,
        "Vertical slice: first chapter to the full definition of done",
        ["P1.3"],
        ["sections", "terms", "quiz", "flashcards", "exercises", "resources", "validate", "self-review", "smoke-path"],
    ),
    (
        "A",
        1,
        "Checkpoint A: architecture doc, legal files, tag, user review",
        ["P1.4"],
        ["architecture-doc", "disclaimer-license", "state-files", "git-tag", "user-review"],
    ),
    (
        "X1",
        3,
        "Consolidate glossary: dedupe, aliases, cross-chapter related links",
        [],
        ["dedupe", "aliases", "related-links", "validate"],
    ),
    (
        "X2",
        3,
        "Spaced repetition (SM-2) and the mastery model",
        ["X1"],
        ["srs-backend", "mastery-backend", "review-ui", "weak-areas-ui", "tests"],
    ),
    ("X3", 3, "Concept map", ["X2"], ["graph-api", "concept-map-ui", "tests"]),
    ("X4", 3, "Mixed practice, final exam, interview drill", ["X3"], ["practice-api", "practice-ui", "tests"]),
    (
        "X5",
        3,
        "Polish: night theme, responsive, accessibility audit, README",
        ["X4"],
        ["night-theme", "responsive", "accessibility", "readme"],
    ),
    (
        "X6",
        3,
        "Final audit: links, quiz balance, wording overlap, validator, clean clone",
        ["X5"],
        ["links", "quiz-balance", "wording-overlap", "validator", "clean-clone", "audit-report"],
    ),
]


def new_unit(uid: str, phase: int, title: str, deps: list[str], steps: list[str]) -> dict:
    return {
        "id": uid,
        "phase": phase,
        "title": title,
        "status": "pending",
        "depends_on": deps,
        "sub_steps": [{"name": s, "status": "pending"} for s in steps],
        "resume_note": "",
        "started": None,
        "completed": None,
        "verified": None,
    }


def load() -> dict:
    if not LEDGER.exists():
        sys.exit(f"missing {LEDGER}: run `ledger.py init` from the repo root")
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def save(state: dict) -> None:
    done = {u["id"] for u in state["units"] if u["status"] == "done"}
    state["totals"] = {"units": len(state["units"]), "done": len(done)}
    nxt = next((u["id"] for u in state["units"] if u["status"] == "in_progress"), None)
    if nxt is None:
        nxt = next(
            (
                u["id"]
                for u in state["units"]
                if u["status"] == "pending" and all(d in done for d in u.get("depends_on", []))
            ),
            None,
        )
    state["next_unit"] = nxt
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def unit(state: dict, uid: str) -> dict:
    for u in state["units"]:
        if u["id"] == uid:
            return u
    sys.exit(f"unknown unit {uid}")


def init(args: list[str]) -> None:
    if LEDGER.exists():
        sys.exit(f"{LEDGER} already exists")
    opts = dict(zip(args[::2], args[1::2], strict=False))
    if "--title" not in opts or "--pdf" not in opts:
        sys.exit('usage: ledger.py init --title "<App Name>" --pdf source/<book>.pdf')
    units = [new_unit(*u) for u in BASE_UNITS]
    unit({"units": units}, "X1")["depends_on"] = ["A"]
    state = {
        "schema_version": 1,
        "app": opts["--title"],
        "book": {"pdf": opts["--pdf"], "edition": None, "chapters": None},
        "current_phase": 0,
        "checkpoints": {
            "A": {"status": "pending", "date": None, "git_tag": "v0.1-architecture", "depends_on": ["P1.4"]}
        },
        "units": units,
    }
    save(state)
    print(f"created {LEDGER} with {len(units)} units")


def add_units(state: dict, path: str) -> None:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    existing = {u["id"] for u in state["units"]}
    clash = [u["id"] for u in plan["units"] if u["id"] in existing]
    if clash:
        sys.exit(f"units already in the ledger: {clash}")
    at = next(i for i, u in enumerate(state["units"]) if u["id"] == "X1")
    state["units"][at:at] = plan["units"]
    state["checkpoints"].update(plan.get("checkpoints", {}))
    last = plan["units"][-1]["id"] if plan["units"] else "A"
    unit(state, "X1")["depends_on"] = [last]
    print(f"added {len(plan['units'])} units; X1 now depends on {last}")


def main(argv: list[str]) -> None:
    if not argv:
        sys.exit(__doc__)
    cmd, rest = argv[0], argv[1:]
    if cmd == "init":
        init(rest)
        return
    state = load()
    today = dt.date.today().isoformat()
    if cmd == "add-units":
        add_units(state, rest[0])
    elif cmd == "book":
        key, value = rest
        state["book"][key] = int(value) if value.isdigit() else value
    elif cmd == "phase":
        state["current_phase"] = int(rest[0])
    elif cmd == "show" and not rest:
        print(json.dumps({k: state.get(k) for k in ("current_phase", "next_unit", "totals")}, indent=2))
        return
    else:
        u = unit(state, rest[0])
        if cmd == "start":
            others = [x["id"] for x in state["units"] if x["status"] == "in_progress" and x["id"] != u["id"]]
            if others:
                sys.exit(f"already in_progress: {others}")
            u["status"], u["started"] = "in_progress", u["started"] or today
        elif cmd == "step":
            name, status = rest[1:3]
            if status not in STATUSES:
                sys.exit(f"unknown status {status}")
            step = next((s for s in u["sub_steps"] if s["name"] == name), None)
            if step is None:
                sys.exit(f"{u['id']} has no sub-step {name}")
            step["status"] = status
        elif cmd == "note":
            u["resume_note"] = rest[1]
        elif cmd == "status":
            if rest[1] not in STATUSES:
                sys.exit(f"unknown status {rest[1]}")
            u["status"] = rest[1]
        elif cmd == "finish":
            u["status"], u["completed"], u["verified"] = "done", today, rest[1]
            for s in u["sub_steps"]:
                s["status"] = "done"
            if u["id"] in state.get("checkpoints", {}):
                state["checkpoints"][u["id"]].update({"status": "done", "date": today})
        elif cmd == "show":
            print(json.dumps(u, indent=2, ensure_ascii=False))
            return
        else:
            sys.exit(f"unknown command {cmd}")
    save(state)
    print(f"ok | next_unit={state['next_unit']} | {state['totals']['done']}/{state['totals']['units']} done")


if __name__ == "__main__":
    main(sys.argv[1:])
