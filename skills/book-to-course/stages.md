# Stages

The build is a list of units in `docs/build/build-state.json`, each small enough for one session, each with
sub-steps so an interrupted session resumes exactly. Finish and verify each unit before starting the next. There are
two gates where you stop for the user: **the plan (P0.2)** and **Checkpoint A**.

Commands below use the project's copies of the skill's scripts, in `scripts/` (copied in P0.1).

## Session protocol (every session)

**Start**
1. Read `CLAUDE.md`, `docs/build/build-state.json`, and the newest two entries of `docs/build/SESSION_LOG.md`.
2. Resume the `in_progress` unit at its first sub-step that is not `done`; otherwise take `next_unit`.
3. `python3 scripts/ledger.py start <unit>` and commit, before any other work.
4. Read only what the unit needs: the relevant skill file, the schemas, the unit's page range of one extract, and
   one finished module as the style reference (the first chapter, after P1.4).

**During**
- After every sub-step: write files → `ledger.py step <unit> <sub-step> done` + `ledger.py note <unit> "..."` →
  commit. Write content straight to files; do not echo it into chat; run the validator instead of re-reading.
- A problem outside the unit becomes a new pending unit or a ledger note. Fix it now only if it blocks the unit.
- Blocked (unreadable pages, missing tool, a question only the user can answer): `ledger.py status <unit> blocked`,
  record why, move to the next eligible unit.
- Budget: about 30 book pages of extract per content unit. If the session is getting long, finish the current
  sub-step, run the end steps and stop.

**End (always, even when stopping early)**
1. `make validate` and the tests for what you touched.
2. `ledger.py finish <unit> "<what you ran and the result>"`, or update sub-steps and an exact `resume_note`.
3. `make state`.
4. New entry at the top of `SESSION_LOG.md`: date, unit, done, verified, next, open questions.
5. Commit.
6. Report in at most five lines: what was done, progress ("9 / 38 units"), what comes next, any question.

Unless the user said otherwise at the plan gate, continue to the next unit at once; do not wait for "continue".

**Commits:** `<type>(<unit>): <imperative summary>`, lower case, no trailing period, at most 72 characters, a body
for the why. Types: feat, fix, refactor, perf, test, docs, style, infra (tooling, deps, Makefile), db (schema,
migrations), content (`content/`), chore (ledger and state). Example: `content(C05a): add chapter 5 quiz`.
Add the attribution trailer the environment asks for.

## Phase 0: foundation

### P0.1 Scaffold
- `git init`; `.gitignore` with `source/`, the build spec if any, `.venv/`, `node_modules/`, `dist/`, `data/`,
  `*.db`, caches, `.env`.
- Copy the skill's `scripts/` into `scripts/`. Write `CLAUDE.md` from the template below and a README stub.
- `python3 scripts/ledger.py init --title "<App Name>" --pdf source/<book>.pdf`; `make state` (add a minimal
  Makefile with `state` now); empty `SESSION_LOG.md` and `DECISIONS.md` (format: date, decision, why, alternatives).
- **Done when:** the files exist, `git ls-files source` is empty, the ledger renders, everything is committed.

### P0.2 Extract and plan (GATE: user approval)
1. `uv run --no-project --with pypdf==7.3.1 python scripts/extract_pdf.py probe source/<book>.pdf`. Stop and tell the user
   if there is no text layer (OCR is a separate unit), or if the copyright page shows an early release or a
   different edition from the one they expect. Record the edition: `ledger.py book edition "<edition>"`.
2. `extract_pdf.py toc ...` (or write `source/toc.json` by hand from the printed contents if there are no
   bookmarks), then `extract_pdf.py extract ...`. Spot-check two extracts: page markers match printed pages,
   headings restored, running heads gone.
3. Write `source/course-plan.json`: course identity, chapters and appendices to include, headings to fold into the
   summary, splits for flagged long headings. Run `python3 scripts/build_stubs.py plan`.
4. **Show the user** the plan: edition and page offset; the chapter → module → section map with page ranges; the
   proposed splits; the build units and part checkpoints; the stack; whether to stop at Checkpoint A or continue
   and apply review feedback later; the license choice; for non-engineering books, the name of heading 7. Wait.
5. Apply their changes, re-run `plan` until approved. Then `build_stubs.py write`,
   `ledger.py add-units source/units.json`, `ledger.py book chapters <n>`, `make state`, record the plan in
   `DECISIONS.md`.
- **Done when:** the user approved the map; every included chapter has an extract and a stub `module.json`;
  `course.json` exists; content units and part checkpoints are in the ledger.

## Phase 1: architecture (built against the first chapter)

### P1.1 Backend core
Project setup (uv, ruff, mypy strict, pytest), ORM models for content and learner tables, Alembic `0001`, content
schemas, loader, validator with levels, `sync` and `validate` CLI, typed errors, config module. Make targets
`setup`, `validate`, `content-sync`, `migrate`, `test`, `lint`.
- **Done when:** `make validate` passes on the stubs; pytest covers schemas, validator rules, sync idempotency,
  **re-sync keeps learner rows**, and migrations from empty; ruff and mypy are clean.

### P1.2 Backend API
Every Phase 1 endpoint (architecture.md), FTS5 search, export/import with the conflict check, OpenAPI dump and
`make types`.
- **Done when:** API tests cover each router and the error envelope; export → fresh DB → import restores state;
  `openapi.json` and `schema.d.ts` are generated and committed; the drift test passes.

### P1.3 Frontend
Write `docs/DESIGN.md` first (architecture.md, Design), loading the `frontend-design` skill. Then tokens, shell and
routing, attribution footer, course map (the bold element), reader, glossary, search (`/` focuses it), quiz
player, notes, dashboard. ESLint rule: no `fetch` outside `src/api/`.
- **Done when:** `bun run build` and `tsc` have no errors; component tests pass; every screen checked in a real
  browser at desktop and 390 px; one accessory removed after critique; status never colour-only.

### P1.4 Vertical slice: the first chapter to the full definition of done
Author the first module completely (the content checklist below) and run the smoke path: course map → open a
section → hover a term → mark done → reload and status persists → search a term → take the quiz and see the
attempt saved → export, reset the DB, import, progress restored.
- **Done when:** the content checklist passes, the smoke path passes in the browser, `make test` passes.

### Checkpoint A (GATE: user review, unless the user chose to continue)
Write `docs/ARCHITECTURE.md` (layers, data flow, how to add a chapter, the ID contract), the README (what it does,
setup, make targets, content workflow, Disclaimer, License), `LICENSE`, `content/LICENSE.md`; `make state`;
`git tag v0.1-architecture`. Ask the user to review the first chapter and the app. Their feedback on tone, depth
and quiz difficulty becomes the style guide in `DECISIONS.md`.
- **Done when:** a clean clone runs `make setup`, `make dev` and `make test` following the README; the tag exists;
  the ledger is updated; review requested. **After A, content units never change app code**: a needed capability becomes a
  pending `F-<name>` unit, built in its own session.

## Phase 2: content (one unit per ~30 pages, `C<NN>[a-c]`)

Sub-steps: sections, terms, quiz, flashcards, exercises, resources, validate, self-review. In a split chapter each
unit appends its own questions, cards, at least one exercise and its resources; the unit with
`finalizes_module: true` writes the summary, objectives and prerequisites and sets `content_status: complete`.
Read only the unit's page range: `sed -n '/<!-- p.START -->/,/<!-- p.END+1 -->/p' source/extracted/<id>.md`.

**Content checklist (definition of done for P1.4 and every module):**
1. Every TOC section in range has a section file with the nine headings, in your own words, with page refs.
2. A Mermaid diagram wherever there is a structure, flow or timeline; labels short enough not to wrap and clip;
   the diagram checked rendered.
3. Every term the chapter defines or highlights has a glossary entry (≤ 60-word definition); state the count.
4. Quiz: ≥ 3 questions per section, ≥ 30% scenarios, all three difficulties, every question with explanation,
   `section_ref`, concepts. Vary answer positions; write wrong options as detailed and plausible as the right one,
   so the answer is the longest option only about as often as chance (15–40%), not almost always or almost never;
   write true/false statements both ways; never make every select-all option correct.
5. Flashcards: at least one per term, plus cards for key facts and numbers.
6. Two to four exercises with hints and folded solution outlines, hands-on where possible.
7. Three to eight resources, each opened this session, with `kind`, one-line `why`, `verified_on`. Unverifiable
   ones go to `resources_todo`. If a site blocks automated fetches, use a web-fetch tool or ask the user; never spoof a browser.
8. `make validate` (strict) and `make content-sync` report zero errors and zero warnings.
9. The module renders in the app, search finds its terms, its quiz can be completed.
10. Self-review: re-read the extract range once, list missing or thin concepts, fix them, log the gap list.
11. `python3 scripts/check_overlap.py` reports no prose runs from this module; reword any it finds.

### Part checkpoints (B, C, …; one after each part of the book)
Cross-link terms within the part (first plain mention per section becomes `[[slug]]`; skip generic or ambiguous
words), `make validate`, `make state`, tag `v0.<n>-part<k>`.
- **Done when:** the validator is clean across the part and the tag exists.

## Phase 3: cross-cutting

| Unit | Work | Done when |
| --- | --- | --- |
| X1 | Consolidate the glossary: collisions, near-duplicates, aliases the sections already use, two-way related links (cross-chapter first, capped per term) | No orphan or duplicate terms; validator clean |
| X2 | SM-2 review queue and review page; concept mastery EMA; weak list; "study next"; due reviews as the map's primary action; export version bump | Review flow works in the browser; tests for scheduling and mastery |
| X3 | Concept map: one route per chapter, a stop per term in teaching order, prerequisite arcs, related-term curves for the selected term, roving-tabindex keyboard | All terms and prerequisites render; keyboard paths work |
| X4 | Mixed practice, final exam (N per chapter across difficulties, answers at the end, suggested time), interview/application drill (self-graded, timed) | Sets draw across every module; attempts feed mastery |
| X5 | Night theme, responsive layout (390 px), keyboard and accessibility audit (`docs/ACCESSIBILITY.md`), README | No sideways scroll at 390 px; structure audit clean; AA contrast |
| X6 | Final audit: `check_links.py`, `audit_quiz.py`, `check_overlap.py`, quiz answers checked against explanations, strict validator, fresh-DB sync, clean clone setup and tests, nothing under `source/` tracked | `docs/build/AUDIT.md` written; every check passes or the exception is recorded |

## CLAUDE.md template (P0.1)

```markdown
# <App Name>: agent protocol
You build this app across many sessions with no memory; the ledger is your memory.
Process and specs: the book-to-course skill (run /syllabus-lock:book-to-course with no argument to load it;
it points to stages.md, schema.md and architecture.md). Book: source/<book>.pdf, <edition>. Printed page = PDF page - <offset>.

Every session:
1. Read docs/build/build-state.json and the top 2 entries of docs/build/SESSION_LOG.md.
2. Resume the in_progress unit at its first non-done sub-step, else start next_unit.
3. Read only what that unit needs (one skill file, one extract page range, one finished module for style).
4. Save after every sub-step: files → ledger (scripts/ledger.py) → git commit.
5. Finish with: validate/tests → ledger + resume_note → make state → SESSION_LOG entry → commit → short report.
After a unit is done, start next_unit at once. Stop only at the plan gate and Checkpoint A (if chosen).
Never load the whole PDF. Never commit source/. Never invent links. Original words only.
After Checkpoint A, content units do not change app code (add an F-<name> unit instead).
Commits: <type>(<unit>): <summary>; types feat fix refactor perf test docs style infra db content chore.
Frontend: bun, never npm. Backend: uv. Design brief: docs/DESIGN.md (read before any UI work).
```
