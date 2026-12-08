# Data schema

Three kinds of data, kept apart: **Phase 0 inputs** (`source/`, gitignored), **content** (`content/`, written by
you, validated, synced into `content_*` tables), and **learner state** (`learner_*` tables, never touched by sync).
Pydantic models for every content file live in `backend/app/content/schemas.py`; TypeScript types are generated
from the API's OpenAPI schema, never written by hand.

## IDs: a permanent contract

| Thing | Pattern | Example |
| --- | --- | --- |
| Module | `^(ch\|ap)\d{2}$` | `ch05` (chapter 5), `ap01` (appendix A) |
| Section | `<module>.s\d{2}` | `ch05.s02` |
| Question | `<module>.q\d{2,3}` | `ch05.q07` |
| Flashcard | `<module>.f\d{2,3}` | `ch05.f03` |
| Term | kebab-case slug | `leader-election` |
| Section file | `sections/NN-<slug>.md` | `sections/02-<section-slug>.md` |

Never renumber an ID once content or learner data refers to it. If one must change, add an entry to
`content/id-migrations.json`; sync renames the learner rows that use it. Settle section splits during the P0.2
plan, because section IDs freeze when the stubs are written.

## Phase 0 files (source/, gitignored)

### source/toc.json (written by `extract_pdf.py toc`, or by hand when the PDF has no bookmarks)

```json
{
  "source": "source/<book>.pdf",
  "title": "<Book Title>",
  "edition": "<edition from the copyright page>",
  "page_offset": 22,
  "page_offset_uniform": true,
  "pdf_pages": 600,
  "front_matter": [{"title": "Preface", "pdf_page": 15, "page": null}],
  "parts": [{"number": 1, "title": "<Part title>", "pdf_page": 23, "chapters": ["ch01", "ch02"]}],
  "chapters": [
    {
      "id": "ch01", "kind": "chapter", "number": 1, "title": "<Chapter title>", "part": 1,
      "pdf_page": 25, "page": 3, "end_pdf_page": 48, "end_page": 26,
      "toc": [
        {"level": 1, "title": "<Top heading>", "pdf_page": 26, "page": 4, "end_pdf_page": 28, "end_page": 6},
        {"level": 2, "title": "<Sub-heading>", "pdf_page": 27, "page": 5, "end_pdf_page": 28, "end_page": 6}
      ]
    }
  ],
  "back_matter": [{"title": "Glossary", "pdf_page": 575, "page": 553}]
}
```

`page` is the printed page number (what the learner sees); `pdf_page = page + page_offset`. Heading end pages
overlap the next heading's start page, because headings start mid-page. A book without parts gets `"part": null`
on every chapter; `build_stubs.py` then puts all modules in one part named after the book.

### source/course-plan.json (you write it during P0.2; see `scripts/build_stubs.py` for every key)

Course identity (`id`, `title`, `author`, `edition`), which chapters and appendices to include, headings folded
into the module summary, split threshold and unit size, slug overrides, and `splits`: for a long top heading, the
sections it becomes and the sub-headings each covers.

### source/extracted/<module-id>.md

The chapter's text with `<!-- p.N -->` before each printed page, TOC headings restored as `##`/`###`, running heads
removed, and `<!-- references -->` where a numbered reference list starts. Fetch a page range with
`sed -n '/<!-- p.152 -->/,/<!-- p.162 -->/p'`. `glossary.md` (the book's own glossary) is for checking term
coverage only.

## Content files (content/)

### course.json

```json
{
  "id": "<course-id>", "title": "<Book Title>", "author": "<Author>", "edition": "<edition>",
  "page_numbers": "Printed page numbers of the <edition>.",
  "parts": [{"number": 1, "title": "<Part title>", "intro_pages": null, "modules": ["ch01", "ch02"]}]
}
```

### modules/<id>-<slug>/module.json

```json
{
  "id": "ch05", "part": 2, "order": 5, "title": "<Chapter title>", "slug": "<slug>",
  "book_pages": [151, 198],
  "content_status": "stub",
  "summary": "Two to four sentences in your own words (required once not a stub).",
  "learning_objectives": ["<Verb-led, checkable objective>"],
  "prerequisites": ["ch03"],
  "sections": [
    {
      "id": "ch05.s01", "title": "<Section title>", "book_pages": [152, 161],
      "file": "sections/01-<slug>.md", "estimated_minutes": 30,
      "covers": ["<TOC heading>", "<TOC sub-heading>"],
      "terms": ["<term-slug>"],
      "key_takeaways": ["<One-line takeaway>"]
    }
  ]
}
```

`content_status`: `stub` (from the TOC, shown as "coming soon"), `draft` (partly written, e.g. between the a/b
units of a split chapter), `complete` (passes the definition of done). Section IDs are sequential and each file
name starts with its number.

### sections/NN-<slug>.md: nine `##` headings, exactly these, in this order

1. `## Big idea`: two or three sentences.
2. `## Explanation`: the core material in your own words. Mark terms inline as `[[slug]]` or `[[slug|text]]`.
3. `## Diagram`: a Mermaid diagram wherever there is a structure, flow or timeline, with a one-line caption.
4. `## Trade-offs`: a table comparing the options.
5. `## In real systems`: which tools, products or practices do this, and how. Add a **Since publication** note,
   with a source, where current practice differs from the book.
6. `## Pitfalls and misconceptions`
7. `## Interview angle`: how the topic is tested or applied in practice, plus one sample question. (For
   non-engineering books rename the heading once, in the plan, e.g. `## Applying it`; keep it fixed afterwards.)
8. `## Check yourself`: two or three `<details><summary>Question</summary>Answer</details>` blocks.
9. `## Read in the book`: `Read: pp. 152–161.`

### glossary/<slug>.json

```json
{"slug": "<slug>", "term": "<Term>", "aliases": ["<abbrev>"], "definition": "Own words, at most 60 words.",
 "long_explanation_md": null, "related": ["<other-slug>"], "first_section": "ch05.s01"}
```

One file per term; modules refer to it by slug. Related links are two-way where sensible (X1 completes them).

### quiz.json: a list of questions

```json
{"id": "ch05.q07", "type": "scenario", "prompt": "...", "options": ["...", "..."], "answer": 1,
 "explanation": "Why the answer is right and the tempting wrong answer is wrong.",
 "section_ref": "ch05.s02", "concepts": ["<term-slug>"], "difficulty": 2}
```

| `type` | `options` | `answer` | Graded |
| --- | --- | --- | --- |
| `single` | 2+ | option index | auto |
| `multi` | 2+ | non-empty list of distinct indexes; never all of them | auto, exact set only |
| `true_false` | none | `true` / `false` | auto |
| `short_answer` | none | model answer text | self-graded: correct 1, partial 0.5, wrong 0 |
| `scenario` | optional | index if options, else model answer text | auto or self-graded |

Balance rules (checked by `scripts/audit_quiz.py`): true/false 35–65% True across the course; no single answer
position above 40%; the correct option is the single longest in 15–40% of questions (about chance: neither
"pick the longest" nor "never pick the longest" may pay off); every select-all question has at least one
plausible wrong option.

### flashcards.json: a list

```json
{"id": "ch05.f03", "front": "Question or cue", "back": "Short answer", "concepts": ["<slug>"], "section_ref": "ch05.s01"}
```

### exercises.md

Two to four `## Exercise N: <title>` headings, each with goal, steps, hints, and a folded solution outline in a
`<details>` block. Prefer hands-on work (build a toy version, simulate the failure, design for a workload).

### resources.json

```json
{
  "resources": [{"title": "...", "url": "https://...", "kind": "paper", "why": "One line.",
                 "section_refs": ["ch05.s02"], "verified_on": "2026-01-31"}],
  "resources_todo": [{"title": "...", "kind": "talk", "author": "...", "why": "...", "note": "404 on 2026-01-31"}]
}
```

`kind`: `video`, `paper`, `article`, `docs`, `course`, `talk`. A URL goes in `resources` only after you opened it
this session; otherwise the candidate goes in `resources_todo`, without a guessed URL.

### id-migrations.json

`{"migrations": [{"kind": "section", "old": "ch05.s03", "new": "ch05.s04", "date": "...", "reason": "..."}]}`

## Validator

`python -m app.content.cli validate [--strict] [--verbose]` loads every file through the schemas, then checks
references: term slugs in `[[links]]`, `terms`, `concepts`, `related` and `first_section`; `section_ref`s;
prerequisites; file paths; the nine section headings and their order; folded check-yourself answers.

| Level | Meaning | Effect |
| --- | --- | --- |
| error | Broken schema or reference, template drift | Always fails; sync refuses to run |
| warning | Definition-of-done gap on a `complete` module | Fails `--strict` (`make validate`) |
| info | The same gaps on a `draft` module | Shown with `--verbose` |

## Database (SQLite, Alembic migrations)

Content tables (`content_` prefix) are replaced by sync in one transaction (upsert, delete stale rows):
`content_meta` (key/value course metadata), `content_parts`, `content_modules`, `content_sections` (with
`body_md`), `content_terms`, `content_section_terms` (section↔term, with relation), `content_questions`,
`content_flashcards`, `content_resources` (plus `resources_todo` JSON on the module). FTS5 tables:
`fts_content` (sections, terms, questions; rebuilt by sync) and `fts_notes` (maintained by the notes service).

Learner tables (`learner_` prefix) have `user_id` (default 1), refer to content only by ID strings, and have no
foreign keys into content tables, so re-syncing content can never cascade-delete progress:

| Table | Columns |
| --- | --- |
| `learner_section_progress` | user_id, section_id (PK), status `not_started`/`reading`/`done`, first_opened_at, completed_at, last_visited_at, updated_at |
| `learner_quiz_attempts` | id, user_id, module_id (a module ID, or `mixed`/`exam`/`drill`), started_at, submitted_at, score, max_score |
| `learner_quiz_answers` | id, attempt_id (FK, cascade), question_id, response (JSON), self_grade, points |
| `learner_notes` | user_id, section_id (PK), body_md, created_at, updated_at |
| `learner_card_reviews` | id, user_id, card_id, reviewed_at, grade `again`/`hard`/`good`/`easy` (append-only; the SM-2 schedule is replayed from it) |

All datetimes are stored as UTC and are timezone-aware at the API.

### Export file (`GET /api/export`, `POST /api/import`)

`{"format": "<course-id>-study-export", "version": N, "exported_at": "...", "user_id": 1, "section_progress": [...],
"notes": [...], "quiz_attempts": [{"...", "answers": [...]}], "card_reviews": [...]}`. Import replaces all learner
state in one transaction and refuses with 409 `progress_conflict` if the database has changes newer than
`exported_at`, unless `?force=true`. Bump `version` when a table is added; keep importing older versions.

## Build ledger (docs/build/build-state.json)

Created by `scripts/ledger.py init`, extended by `ledger.py add-units source/units.json`:

```json
{
  "schema_version": 1, "app": "<App Name>",
  "book": {"pdf": "source/<book>.pdf", "edition": "<edition>", "chapters": 12},
  "current_phase": 2,
  "checkpoints": {"A": {"status": "done", "date": "...", "git_tag": "v0.1-architecture", "depends_on": ["P1.4"]}},
  "units": [{"id": "C05a", "phase": 2, "module": "ch05", "title": "...", "status": "in_progress",
             "depends_on": ["C04"], "book_pages": [151, 175], "finalizes_module": false,
             "sub_steps": [{"name": "sections", "status": "done"}, {"name": "terms", "status": "pending"}],
             "resume_note": "s01-s03 written. Next: terms for s01-s03.",
             "started": "...", "completed": null, "verified": null}],
  "next_unit": "C05a", "totals": {"units": 38, "done": 9}
}
```

Statuses: `pending`, `in_progress` (one at a time), `done`, `blocked`, `needs_review`. `STATE.md` is generated from
it by `make state`; never edit it by hand.
