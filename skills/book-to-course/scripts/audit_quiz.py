#!/usr/bin/env python3
"""Audit quiz.json files for coverage and for answer patterns a learner could game without knowing the material.

    python scripts/audit_quiz.py            # all modules; exit 1 if any problem
    python scripts/audit_quiz.py ch03       # one module

Per module (complete modules only, unless named): at least 3 questions per section, at least 30% scenarios, all
three difficulties. Across the course: true/false answers within 35-65% True, no single-choice answer position
above 40%, the correct option the longest in 15-40% of questions (near chance, in either direction), no select-all
question where every option is correct.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

MIN_PER_SECTION = 3
MIN_SCENARIO = 0.30
# With 3-4 options, chance puts the answer as the single longest option roughly a quarter to a third of the time.
LONGEST_MIN, LONGEST_MAX = 0.15, 0.40


def main(argv: list[str]) -> int:
    modules_dir = Path("content/modules")
    if not modules_dir.is_dir():
        print("error: run from the repo root (content/modules missing)", file=sys.stderr)
        return 2
    only = argv[0] if argv else None
    problems: list[str] = []
    tf: Counter[bool] = Counter()
    positions: Counter[int] = Counter()
    longest = singles = 0
    for mdir in sorted(modules_dir.iterdir()):
        module = json.loads((mdir / "module.json").read_text(encoding="utf-8"))
        if only and module["id"] != only:
            continue
        qfile = mdir / "quiz.json"
        if not qfile.exists():
            continue
        questions = json.loads(qfile.read_text(encoding="utf-8"))
        if isinstance(questions, dict):
            questions = questions.get("questions", [])
        complete = module["content_status"] == "complete" or only == module["id"]
        per_section = Counter(q["section_ref"] for q in questions)
        for q in questions:
            opts, ans = q.get("options"), q["answer"]
            if q["type"] == "true_false":
                tf[bool(ans)] += 1
            if q["type"] in ("single", "scenario") and opts and isinstance(ans, int):
                singles += 1
                positions[ans] += 1
                lengths = [len(o) for o in opts]
                if lengths[ans] == max(lengths) and lengths.count(max(lengths)) == 1:
                    longest += 1
            if q["type"] == "multi" and opts and len(ans) == len(opts):
                problems.append(f"{q['id']}: every option is correct; add a plausible wrong option")
            if q["type"] == "multi" and len(ans) == 1:
                problems.append(f"{q['id']}: multi with one answer; make it single")
        if not complete:
            continue
        for s in module["sections"]:
            if per_section[s["id"]] < MIN_PER_SECTION:
                problems.append(f"{s['id']}: {per_section[s['id']]} questions (< {MIN_PER_SECTION})")
        if questions:
            share = sum(q["type"] == "scenario" for q in questions) / len(questions)
            if share < MIN_SCENARIO:
                problems.append(f"{module['id']}: scenario share {share:.0%} (< {MIN_SCENARIO:.0%})")
            missing = {1, 2, 3} - {q["difficulty"] for q in questions}
            if missing:
                problems.append(f"{module['id']}: no questions at difficulty {sorted(missing)}")
    n_tf = sum(tf.values())
    if n_tf >= 8 and not 0.35 <= tf[True] / n_tf <= 0.65:
        problems.append(f"true/false: {tf[True]} True vs {tf[False]} False; rebalance to 35-65% True")
    if singles >= 12:
        top, count = positions.most_common(1)[0]
        if count / singles > 0.40:
            problems.append(f"single choice: answer is option {top} in {count}/{singles}; vary the position")
        share = longest / singles
        if share > LONGEST_MAX:
            problems.append(
                f"single choice: the correct option is the longest in {longest}/{singles} ({share:.0%}); make wrong "
                "options as detailed and plausible as the answer"
            )
        elif share < LONGEST_MIN:
            problems.append(
                f"single choice: the correct option is the longest in only {longest}/{singles} ({share:.0%}); "
                "'never pick the longest' is now the tell"
            )
    print(
        f"true/false {dict(tf)}; single-choice positions {dict(sorted(positions.items()))}; "
        f"correct option longest {longest}/{singles}"
    )
    for p in problems:
        print(f"problem: {p}")
    print(f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
