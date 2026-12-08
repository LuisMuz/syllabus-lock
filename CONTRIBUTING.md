# Contributing

Bug reports and pull requests are welcome.

## Test a change locally

```bash
git clone https://github.com/LuisMuz/syllabus-lock.git
cd syllabus-lock
claude plugin validate --strict .
claude plugin marketplace add ./
claude plugin install syllabus-lock@luis-plugins
```

The local marketplace reads from your clone, so edits apply in the next Claude Code session.

Lint the scripts with [ruff](https://docs.astral.sh/ruff/):

```bash
uvx ruff@0.17.6 check --line-length 120 --select E,F,W,I,B,UP skills/book-to-course/scripts
uvx ruff@0.17.6 format --line-length 120 --check skills/book-to-course/scripts
```

## Rules

- Nothing specific to one book: titles, page offsets and chapter lists come from the PDF or the user.
- No book text, PDFs or other binaries in the repo. Images only in `assets/` and `.claude-plugin/icon.png`.
- Scripts use the Python standard library plus pypdf. Any package is pinned to an exact version.
- One change per pull request, with a short note on why.
