---
name: book-to-course
description: Turns a technical book PDF into a stateful learning web app (modules per chapter, original explanations, glossary, full-text search, quizzes, spaced-repetition flashcards, exercises, verified resources, progress and mastery tracking), built in reviewed stages across many sessions with a build ledger. Use when the user wants to make a course, study app or learning companion from a book they own, or to resume such a build (a docs/build/build-state.json ledger exists).
argument-hint: "[path-to-book.pdf]"
---

# Book to course

Build a local, single-user study app for one book, the same way every time: extract the PDF, agree the
chapter → module map with the user, build and freeze the architecture against the first chapter, then add the
remaining chapters as content only, then the cross-cutting learning features.

The app is a **companion to the book**, not a replacement: the learner reads their own copy, and the app adds
structure, retrieval practice, spaced repetition and progress.

**Input:** `$ARGUMENTS` is the path to the book PDF. If it is empty and the working directory has
`docs/build/build-state.json`, resume that build. If it is empty and there is no ledger, ask for the PDF's path.

## Supporting files (read the one the current stage needs, not all of them)

All of them are in `${CLAUDE_SKILL_DIR}`.


| File | Read it for |
| --- | --- |
| [stages.md](stages.md) | The build order, each unit's "done when" checklist, the session protocol, the CLAUDE.md template, commit rules |
| [architecture.md](architecture.md) | Stack, folder layout, backend and frontend components, API surface, learning model, design and licensing rules |
| [schema.md](schema.md) | Every content file, the ID contract, `toc.json`, the validator, database tables, the export file, the ledger |
| [scripts/](scripts/) | Reusable tools, copied into the project's `scripts/` in P0.1 (table below) |

| Script | What it does |
| --- | --- |
| `extract_pdf.py probe\|toc\|extract <pdf>` | Edition and text-layer check; `source/toc.json` from bookmarks and page labels; per-chapter extracts with `<!-- p.N -->` markers. Needs pypdf (`uv run --no-project --with pypdf==7.3.1 python …`) and poppler |
| `build_stubs.py plan\|write` | Prints the chapter → module → section map and build units for approval (writes `source/units.json`); after approval writes `content/course.json` and stub modules |
| `ledger.py` | `init`, `add-units`, `book`, `phase`, `start`, `step`, `note`, `status`, `finish`, `show` on the build ledger |
| `render_state.py` | Regenerates `docs/build/STATE.md` from the ledger and checks it (`make state`) |
| `check_overlap.py` | Finds prose in `content/` that repeats 12+ words of the book |
| `audit_quiz.py` | Coverage per section, scenario share, difficulties, and answer patterns (true/false split, answer position, longest-option tell, all-correct select-all) |
| `check_links.py` | Re-checks every resource URL with an honest user agent; flags sites that block bots for manual checking |

## Process

### 0. Orient
1. If a ledger exists, this is a resume: follow the session protocol in [stages.md](stages.md) and skip to step 4.
2. Otherwise check the inputs: the PDF exists and is readable; `uv`, `bun`, `git` and `pdftotext` are installed
   (say what is missing and how to install it; do not install system packages yourself). Ask where the project
   should live if the current directory is not an empty or new project folder.
3. Agree the project name (`<App Name>`, for example "<Short Title> Study") and slug with the user, or propose them.

### 1. Foundation (P0.1)
Scaffold the repo as in [stages.md](stages.md) P0.1. The PDF goes to `source/` (copy or symlink), which is
gitignored before the first commit. Copy `${CLAUDE_SKILL_DIR}/scripts/` to `scripts/`. Create the
ledger with `scripts/ledger.py init`, write `CLAUDE.md` from the template, commit.

### 2. Extract and plan (P0.2), then STOP for approval
Run `probe`, then `toc` and `extract` (stages.md P0.2). Check the edition on the copyright page: if it is an early
release or not the edition the user reads, stop and tell them, since every page reference depends on it.
Write `source/course-plan.json`, run `build_stubs.py plan`, and present to the user:

- the edition, page offset, and any chapters or appendices left out;
- the chapter → module → section map with printed page ranges, and the long headings you propose to split;
- the build units (about 30 pages each) and the part checkpoints;
- the stack (architecture.md), and anything the book needs beyond it (math, a different code language);
- whether to stop at Checkpoint A for review or continue and apply feedback later;
- the license for the code and the study material;
- for books that are not about engineering, what the "Interview angle" heading becomes.

**Do not write stubs, code or content until the user approves the map.** Section IDs freeze when stubs are written.
After approval: `build_stubs.py write`, `ledger.py add-units source/units.json`, record the plan in
`docs/build/DECISIONS.md`, commit.

### 3. Architecture against the first chapter (P1.1 → P1.4, Checkpoint A)
Build the backend core, the API, then the frontend (design brief first), then the first chapter to the full
definition of done as a vertical slice. Each unit's "done when" list is in [stages.md](stages.md); components and
standards are in [architecture.md](architecture.md); file shapes are in [schema.md](schema.md). At Checkpoint A,
write the architecture doc, README with disclaimer and license, tag `v0.1-architecture`, and ask the user to review
the first chapter and the app. Their feedback on tone, depth and difficulty becomes the style guide.

### 4. Content, one unit at a time (C-units, part checkpoints)
Each unit reads only its page range of one extract plus the first module as a style reference, writes sections,
terms, quiz, flashcards, exercises and resources, then passes the content checklist in [stages.md](stages.md).
Content units never change app code; a missing capability becomes a pending `F-<name>` unit.

### 5. Learning features and audit (X1 → X6)
Glossary consolidation, spaced repetition and mastery, concept map, practice and final exam, polish, final audit.
Each is a unit with its own checklist in [stages.md](stages.md).

### 6. Hand over
When the ledger is all done: summarise what was built and verified, point to `docs/build/AUDIT.md`, and remind the
user of the open items (unverified resources, review feedback). Pushing to a remote or publishing is the user's call;
ask before doing either.

## Rules that apply in every stage

**Source and content**
- Never load the whole PDF; read one extract range at a time. Never commit anything under `source/`.
- The PDF's own table of contents (bookmarks or printed contents) is the only source of structure. Never rely on
  memory of the book's layout or edition.
- Write original explanations. Quotes are rare (one or two sentences, credited with the page). Short code examples
  may follow the book's running examples; prose may not. Run `check_overlap.py` on every module.
- Every claim traces to the extract or to a source you checked. Mark changes in practice since publication with a
  **Since publication** note and its source.
- Never invent a link. A URL is added only after you opened it this session, with `verified_on`; otherwise the
  candidate goes to `resources_todo`. For sites that block automated clients, use a web-fetch tool or ask the user;
  never spoof a browser user agent. A link the user gives you counts as verified by them.
- Page references use the printed page numbers of the learner's copy.

**Code standards** (details in architecture.md)
- Content, app code and learner state stay separate; sync never touches learner tables; IDs never change.
- Typed domain exceptions mapped to HTTP in one handler; no bare `except`; nothing swallowed silently.
- Routers → services → repositories; API client → hooks → components; no `fetch` in components.
- Types everywhere: mypy and TypeScript strict, Pydantic at every boundary, generated API types.
- Every threshold in `config.py`. Every schema change through an Alembic migration.
- Tests for every router, the validator, migrations, and "re-sync keeps learner progress".

**Process**
- One unit at a time; save after every sub-step (files → ledger → commit); finish every unit with validate and
  tests, ledger, `make state`, a session-log entry, a commit and a short report.
- Do not start a unit until the previous one passes its checklist. Record decisions in `DECISIONS.md`.
- Commits: `<type>(<unit>): <imperative summary>` (types in stages.md).
- Frontend uses bun, never npm. Python uses uv.
- Verify UI in a real browser (a browser automation tool if available, otherwise ask the user) and keep to the design rules in architecture.md.
- Stop and ask only at the plan gate, at Checkpoint A if the user chose it, and when blocked on something only the
  user can decide. Otherwise continue unit after unit until the ledger is done.

## Placeholders

`<Book Title>`, `<Author>`, `<Publisher>`, `<edition>`, `<App Name>`, `<app-slug>`, `<course-id>`, `<book>.pdf`,
`<offset>`: fill them from the PDF and the user's answers in P0. Nothing in this skill assumes a particular book.
