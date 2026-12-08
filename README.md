# Syllabus Lock

A Claude Code plugin that turns a technical book you own (a PDF) into a local, stateful study web app. Each
chapter becomes a module of sections explained in original words, with diagrams, a glossary, full-text search,
quizzes, spaced-repetition flashcards, hands-on exercises, checked external resources, and progress and mastery
tracking. The app is a companion to the book: every section points back to the pages to read.

The plugin provides one skill, `book-to-course`. It runs the build in stages across many sessions and keeps a build
ledger in the project, so any session can pick up where the last one stopped. It stops twice for you: to approve the
chapter-to-module plan before anything is built, and (if you choose) to review the first finished chapter.

## Install

From Claude Code:

```text
/plugin marketplace add LuisMuz/syllabus-lock
/plugin install syllabus-lock@luis-plugins
```

Or from a terminal:

```bash
claude plugin marketplace add LuisMuz/syllabus-lock
claude plugin install syllabus-lock@luis-plugins
```

## Use

Start Claude Code in an empty folder for the new course and pass the path to your book:

```text
/syllabus-lock:book-to-course ./book.pdf
```

The skill checks the PDF (text layer, edition, bookmarks), extracts each chapter locally, and shows you the proposed
chapter → module → section map with page ranges, build units and a few choices (license, review stop). Nothing is
built until you approve it. In later sessions, run `/syllabus-lock:book-to-course` with no argument inside the same
folder to resume from the ledger.

**What gets built:** a FastAPI + SQLite (FTS5) backend and a Vite + React + TypeScript frontend, with content kept as
validated JSON and Markdown files apart from your learner data. See `skills/book-to-course/architecture.md`.

**Requirements:** `git`, [uv](https://docs.astral.sh/uv/) (Python), [Bun](https://bun.sh) (frontend), and
`poppler-utils` (`pdftotext`, `pdfinfo`). Use a text-based PDF of a book you own; scanned PDFs need OCR first.

## Copyright and your book

Your PDF and everything extracted from it stay in the project's `source/` folder, which the skill gitignores before
the first commit. The course is written in original words, never copied from the book, and a script checks for
passages that repeat the book's wording. The generated app includes a disclaimer and a footer crediting the book and
its author. Publishing a course you build is your decision and your responsibility.

## Scripts

The skill copies these Python scripts into the new project's `scripts/` folder. They are plain, readable source and
use only the standard library, except `extract_pdf.py`, which needs `pypdf==7.3.1` (run through
`uv run --no-project --with pypdf==7.3.1`, which downloads it from PyPI the first time). Only `check_links.py` makes
network requests.

| Script | Reads | Writes | Network |
| --- | --- | --- | --- |
| `extract_pdf.py` | The book PDF (via pypdf and poppler) | `source/toc.json`, `source/extracted/*.md` | No |
| `build_stubs.py` | `source/toc.json`, `source/course-plan.json` | `source/units.json`; after approval `content/course.json` and stub `module.json` files | No |
| `ledger.py` | `docs/build/build-state.json`, a units file | `docs/build/build-state.json` | No |
| `render_state.py` | `docs/build/build-state.json` | `docs/build/STATE.md` | No |
| `check_overlap.py` | `source/extracted/`, `content/` | Nothing (prints matches) | No |
| `audit_quiz.py` | `content/modules/*/quiz.json`, `module.json` | Nothing (prints problems) | No |
| `check_links.py` | `content/modules/*/resources.json` | Nothing (prints results) | Yes: one GET per resource URL, with an honest user agent |

## License

MIT. See [LICENSE](LICENSE).
