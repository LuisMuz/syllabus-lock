# Syllabus Lock

A Claude Code plugin that turns a technical book you own (a PDF) into a local, stateful study web app. Each
chapter becomes a module of sections explained in original words, with diagrams, a glossary, full-text search,
quizzes, spaced-repetition flashcards, hands-on exercises, checked external resources, and progress and mastery
tracking. The app is a companion to the book: every section points back to the pages to read.

The plugin provides one skill, `book-to-course`. It runs the build in stages across many sessions and keeps a build
ledger in the project, so any session can pick up where the last one stopped. It stops twice for you: to approve the
chapter-to-module plan before anything is built, and (if you choose) to review the first finished chapter.

## Screenshots

From [ddia](https://github.com/LuisMuz/ddia), a course built with this plugin.

![Course map: chapters as routes, finished sections filled in](assets/chart.png)

![Lesson page: explanation, book pages to read, note and terms](assets/reader.png)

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

## Usage

1. **Start a project.** Make an empty folder for the course, open Claude Code in it, and pass your book:

   ```text
   /syllabus-lock:book-to-course ./book.pdf
   ```

2. **Approve the plan.** The skill checks the PDF (text layer, edition, bookmarks), extracts each chapter into
   `source/`, and shows the chapter → module → section map with page ranges, the build units and a few choices
   (license, whether to stop for a review). Ask for changes until it looks right. Nothing is built before you approve.
3. **Let it build.** It builds the app against the first chapter, then adds one chapter per unit, then the review,
   practice and accessibility work. It commits after every step and moves to the next unit without waiting.
4. **Review the first chapter** (if you chose the stop). Your notes on tone, depth and quiz difficulty become the
   style guide for every later chapter.
5. **Resume any time.** When a session ends, open Claude Code in the same folder and run the skill with no argument.
   It reads the ledger in `docs/build/` and continues where it stopped:

   ```text
   /syllabus-lock:book-to-course
   ```

6. **Study.** Once the first chapter is done, the app runs locally:

   ```bash
   make setup
   make dev    # open http://localhost:5173
   ```

Progress so far is always in `docs/build/STATE.md`.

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
