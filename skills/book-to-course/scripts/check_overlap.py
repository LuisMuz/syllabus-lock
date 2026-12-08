#!/usr/bin/env python3
"""Find passages in content/ that repeat the book's wording: runs of N+ identical words shared with the extracts.

    python scripts/check_overlap.py                 # prose runs of 12+ words; exit 1 if any
    python scripts/check_overlap.py --min 10 --include-code

Code (fenced blocks and `inline code`) is skipped by default: short functional examples that follow the book's
running examples are acceptable; prose must be in original words. Product lists, numbers and quoted, credited
sources can be kept after review. Matching ignores case, punctuation and line breaks.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SEED = 6  # shingle length used to find candidate matches
SKIP = {"resources.json", "id-migrations.json", "course.json"}


def norm(text: str) -> str:
    return text.replace("’", "'").replace("‘", "'").lower()


def blank_code(text: str) -> str:
    """Replace code with spaces, keeping newlines so line numbers stay right."""

    def spaces(m: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    text = re.sub(r"```.*?```", spaces, text, flags=re.S)
    return re.sub(r"`[^`]+`", spaces, text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extracts", type=Path, default=Path("source/extracted"))
    ap.add_argument("--content", type=Path, default=Path("content"))
    ap.add_argument("--min", type=int, default=12)
    ap.add_argument("--include-code", action="store_true")
    args = ap.parse_args()
    if not args.extracts.is_dir():
        print(f"error: missing {args.extracts}", file=sys.stderr)
        return 2
    book: list[str] = []
    for f in sorted(args.extracts.glob("*.md")):
        book += WORD.findall(re.sub(r"-\n", "", norm(f.read_text(encoding="utf-8"))))
    index: dict[tuple[str, ...], list[int]] = {}
    for i in range(len(book) - SEED + 1):
        index.setdefault(tuple(book[i : i + SEED]), []).append(i)

    hits = 0
    for f in sorted(args.content.rglob("*")):
        if f.suffix not in (".md", ".json") or f.name in SKIP:
            continue
        raw = f.read_text(encoding="utf-8")
        text = norm(raw if args.include_code else blank_code(raw))
        matches = list(WORD.finditer(text))
        words = [m.group() for m in matches]
        i = 0
        while i <= len(words) - SEED:
            best = 0
            for s in index.get(tuple(words[i : i + SEED]), []):
                n = SEED
                while i + n < len(words) and s + n < len(book) and words[i + n] == book[s + n]:
                    n += 1
                best = max(best, n)
            if best >= args.min:
                a = text.count("\n", 0, matches[i].start()) + 1
                b = text.count("\n", 0, matches[i + best - 1].end()) + 1
                print(f"{f}:{a}-{b}  [{best} words]  {' '.join(words[i : i + best])[:200]}")
                hits += 1
                i += best
            else:
                i += 1
    print(f"{hits} run(s) of {args.min}+ words shared with the book")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
