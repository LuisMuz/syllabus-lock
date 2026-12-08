# Architecture

A local, single-user web app that is a **companion to the book**, not a replacement: the learner reads the book;
the app adds structure, retrieval practice, spaced repetition and progress. No authentication, but every learner
table carries `user_id` (default 1).

## Principles

1. **Three things kept apart:** content (files in `content/`), app code (renders and serves content), learner state
   (SQLite `learner_*` tables). After Checkpoint A, adding a chapter means adding content files only.
2. **Content is data.** No book text in code. The validator checks every cross-file reference.
3. **Sync never touches learner state.** Learner rows refer to content by permanent ID strings, with no foreign keys.
4. **Typed end to end.** Pydantic on every boundary; TypeScript types generated from OpenAPI.
5. **Every threshold in one config module** (`backend/app/config.py`), never scattered.
6. **Learning first:** retrieval before reveal, mastery shown apart from "done", the book's page reference always
   visible, due reviews and weak concepts surfaced before "continue reading".

## Stack

| Layer | Choice |
| --- | --- |
| Frontend | Vite, React, TypeScript (strict), React Router, TanStack Query, Tailwind CSS v4 |
| Rendering | react-markdown + remark-gfm, Mermaid (with a zoom dialog for large diagrams), KaTeX only if the book needs math |
| API client | openapi-fetch + types from openapi-typescript (`make types`) |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2 typed ORM (`Mapped[]`), Alembic |
| Database | SQLite (WAL, foreign keys on) with FTS5 |
| Package managers | **uv** for Python (`backend/.venv`), **bun** for the frontend (`bun install`, `bun run`, `bunx`), never npm |
| Tests | pytest (API, schemas, validator, sync, migrations), Vitest + React Testing Library |
| Lint | ruff + mypy (strict), eslint + prettier |
| Tasks | `Makefile`: setup, dev, web, api, test, lint, validate, content-sync, migrate, types, state, extract, check-tools |

Pin versions that lag each other (for example a TypeScript version typescript-eslint supports) and record why in
`DECISIONS.md`.

## Repository layout

```text
<app-slug>/
├─ CLAUDE.md                  # session protocol, under 40 lines, always read first
├─ README.md                  # what it does, setup, make targets, content workflow, disclaimer, license
├─ LICENSE                    # MIT for the code
├─ Makefile
├─ scripts/                   # copied from the skill: extract_pdf, build_stubs, ledger, render_state, audits
├─ source/                    # GITIGNORED: <book>.pdf, toc.json, course-plan.json, units.json, extracted/
├─ content/
│  ├─ LICENSE.md              # CC BY-NC-SA 4.0 for the study material (or the user's choice)
│  ├─ course.json
│  ├─ id-migrations.json
│  ├─ glossary/<slug>.json
│  └─ modules/<id>-<slug>/{module.json, sections/NN-<slug>.md, quiz.json, flashcards.json, exercises.md, resources.json}
├─ backend/
│  ├─ pyproject.toml, alembic.ini, alembic/versions/0001_….py
│  ├─ app/
│  │  ├─ main.py              # create_app() factory: migrate at startup, routers, error handlers, CORS for dev
│  │  ├─ config.py            # Settings + MasteryThresholds, ReviewSettings, PracticeSettings, ContentRules, ApiLimits
│  │  ├─ errors.py            # typed domain exceptions + the one handler
│  │  ├─ db.py, migrations.py, openapi_dump.py
│  │  ├─ models/              # base.py (UTCDateTime), content.py, learner.py
│  │  ├─ content/             # schemas.py, loader.py, validator.py, issues.py, markdown.py, sync.py, cli.py
│  │  ├─ repositories/        # content.py, learner.py: all SQL lives here
│  │  ├─ services/            # course, progress, glossary, search, quiz, notes, dashboard, backup, mastery,
│  │  │                       # review (SM-2), concepts, practice
│  │  └─ api/                 # routers/ (thin), schemas.py (API models), deps.py
│  └─ tests/                  # conftest + factory (tiny synthetic course), api/, test_sync, test_validator, ...
├─ frontend/src/
│  ├─ api/                    # client.ts, openapi.json + schema.d.ts (generated), types.ts (aliases only)
│  ├─ hooks/                  # api.ts (TanStack Query hooks), queryKeys.ts
│  ├─ app/                    # AppShell (nav, search, theme toggle, attribution footer), routes.tsx
│  ├─ features/               # map, module, reader, glossary, search, quiz, review, practice, concepts, survey
│  ├─ components/             # markdown/ (renderer, term cards, Mermaid + zoom), shared UI
│  └─ lib/                    # theme, time, small pure helpers
└─ docs/
   ├─ ARCHITECTURE.md, DESIGN.md, ACCESSIBILITY.md
   └─ build/                  # build-state.json, STATE.md, SESSION_LOG.md, DECISIONS.md, AUDIT.md
```

## Backend

**Layers.** Routers → services → repositories. Routers parse and return API models only. Services hold the rules
(progress, grading, mastery, scheduling) and raise domain errors. Repositories hold all SQL. Content loading
(`app/content`) never imports learner code.

**Errors** (`errors.py`): a `DomainError` base with `status_code` and a stable `code`; subclasses
`ContentNotFoundError` (404), `UnknownTermError` (404), `InvalidRequestError` (400), `ProgressConflictError`
(409), `ContentValidationError` (500, sync refuses). One handler maps them to
`{"error": {"code", "message", "details"}}`. No bare `except`, nothing swallowed. Pydantic request errors use the
same envelope.

**Content pipeline.** `loader` reads files through the strict schemas (`extra="forbid"`, `strict=True`,
`frozen=True`). `validator` returns issues with levels (see schema.md). `sync` validates, migrates the DB to head,
then upserts content and rebuilds `fts_content` in one transaction. `cli` exposes `validate` and `sync`.

**Search.** FTS5 with the porter + unicode61 tokenizer. User input is reduced to quoted words with a prefix match on
the last word, so FTS operators never reach SQLite. Snippets are HTML-escaped first, then `<mark>` is added.

**Learning model** (`services/`, thresholds in `config.py`):
- Section **done** = marked done. Section **mastered** = done and ≥ 80% on the questions covering it (its
  `section_ref`, plus questions whose concepts include its terms; latest answer per question counts). Module
  mastered = all sections mastered and latest module quiz ≥ 80%.
- Spaced repetition: SM-2 (ease 2.5, floor 1.3, intervals 1 then 6 days, then × ease; quality again 1, hard 3,
  good 4, easy 5). The schedule is replayed from the append-only review log. New cards come from sections marked
  done, up to a daily cap.
- Concept mastery: an exponential moving average (alpha 0.3) over quiz points and card grades; weak = observed and
  below 0.6. "Study next" order: due reviews, then the weakest concept, then new cards, then continue reading.
- Practice: seeded, reproducible sets; questions interleaved by chapter, weak and unpractised concepts first.

## API surface

| Phase | Method + path | Purpose |
| --- | --- | --- |
| 1 | `GET /api/course` | Parts, modules, sections, with learner status merged in |
| 1 | `GET /api/modules/{id}`, `GET /api/sections/{id}` | Content plus the learner's state |
| 1 | `PUT /api/progress/sections/{id}`, `POST /api/progress/sections/{id}/visit` | Status; last visited |
| 1 | `GET /api/glossary?module=&q=`, `GET /api/terms/{slug}` | List; term detail with "appears in" backlinks |
| 1 | `GET /api/search?q=&type=` | FTS over sections, terms, questions, notes, with snippets |
| 1 | `GET /api/quiz/{module}`, `POST`/`GET /api/quiz/{module}/attempts` | Questions; grade and store; history |
| 1 | `GET`/`PUT /api/notes/{section_id}` | Private notes, searchable |
| 1 | `GET /api/dashboard` | Coverage per part, continue reading, weak concepts, recent activity, study next |
| 1 | `GET /api/export`, `POST /api/import?force=` | Backup and restore learner state |
| 3 | `GET /api/review/due`, `POST /api/review/{card_id}` | Review queue; grade a card |
| 3 | `GET /api/concepts` | Terms in course order with mastery, chapter prerequisites, related-term edges |
| 3 | `GET /api/practice/{mixed\|exam\|drill}`, `POST`/`GET …/attempts` | Cross-chapter practice, final exam, drill |

Every route has an explicit camelCase `operationId`. A test fails if the committed `openapi.json` drifts from the
app, so `make types` runs after any API change.

## Frontend

- **Data access:** components never call `fetch`; an ESLint rule enforces it. API client → hooks → components.
  Query keys live in one file; learner mutations invalidate the dashboard, course and concept queries.
- **Routes** (a plain array so tests mount them in a memory router): `/` course map, `/modules/:id`,
  `/read/:sectionId`, `/quiz/:moduleId`, `/review`, `/practice`, `/practice/:mode`, `/glossary`,
  `/glossary/:slug`, `/concepts`, `/search?q=`, `/survey` (dashboard).
- **Reader:** Markdown with `[[term]]` hover/focus cards, Mermaid diagrams with an enlarge-and-zoom dialog, "Check
  yourself" answers folded, page reference always visible, "Mark as done", previous/next, notes in the margin.
- **Quiz player:** answers stay hidden until the learner commits (retrieval before reveal); self-graded questions
  show the model answer, then correct/partial/wrong.
- **Review:** one card at a time; Space shows the answer; 1–4 grade it, each button labelled with the next interval.
- **Theme:** day and night tokens; follows the system until the learner chooses; an inline script in `index.html`
  applies the saved choice before first paint; Mermaid re-renders with a palette per theme.

## Design (written per book in docs/DESIGN.md before any UI work)

Load the `frontend-design` skill first. Derive one concept from the book's own subject (its domain's maps,
instruments, materials or vernacular) and make the **course map** the single bold element that expresses it;
everything else stays quiet. Write: concept, 4–6 named colour tokens with roles (one accent reserved for "you are
here" and the primary action), a reading face and a UI face, layout notes, motion (one orchestrated moment that
answers a learner action; none in the reader).

Avoid generic looks: cream + terracotta, dark + acid green, broadsheet hairlines, identical rounded-card grids,
all-caps eyebrow labels, "A · B · C" meta strings, "→" on buttons, stat-tile soup, confetti or streaks. Never
reuse a previous course's concept or palette.

Quality floor: WCAG 2.2 AA contrast (form-field borders ≥ 3:1), status never shown by colour alone (shapes or
text differ), full keyboard paths with visible focus, reduced motion respected, no sideways scroll at 390 px except
inside a deliberately scrollable figure. Verify every UI unit in a real browser (a browser automation tool if available): screenshot,
critique, then remove one accessory. Record results in `docs/ACCESSIBILITY.md`.

## Attribution and licensing (built in from the start)

- `source/` and the build spec stay out of git from the first commit (`.gitignore` in P0.1).
- Every page has a quiet footer: an unofficial companion to *<Book Title>* by <Author> (<Publisher>, <year>), not
  affiliated with or endorsed by the author or publisher, with a link to the book's page (a URL the user gives, or
  one you opened).
- README: a Disclaimer section (unofficial, non-commercial, contains none of the book's text or figures, readers
  need their own copy) and a License section.
- Licenses: ask the user. Default suggestion: MIT for code in `LICENSE`, CC BY-NC-SA 4.0 for `content/` in
  `content/LICENSE.md`. Neither covers the book.
- Original words only. Short code examples may follow the book's running examples; prose may not.
  `scripts/check_overlap.py` finds runs of 12+ words shared with the extracts.

## Testing standards

- A tiny synthetic course in `tests/factory.py` drives API tests; one test validates the real `content/`.
- Tests cover every router, the validator's rules, migrations from empty, and **re-sync keeps learner progress**.
- Component tests for the reader, quiz player, review and each feature page; accessible names asserted by role.
- `make test`, `make lint` and `bun run build` pass before any unit is done.
