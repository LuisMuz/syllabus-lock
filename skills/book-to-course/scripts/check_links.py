#!/usr/bin/env python3
"""Check every URL in content/modules/*/resources.json.

    python scripts/check_links.py           # exit 1 if any link fails

Sends an honest user agent and never pretends to be a browser. A 401/403/429 usually means the site blocks
automated clients: open that URL with a web-fetch tool (or ask the user) instead of working around the block.
A link that is really gone moves to `resources_todo`; never guess a replacement URL.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

AGENT = "book-to-course-linkcheck/1.0 (local study app; link verification)"
BLOCKED = {401, 403, 429, 999}


def status(url: str) -> int | str:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return f"error: {exc}"


def main() -> int:
    files = sorted(Path("content/modules").glob("*/resources.json"))
    if not files:
        print("error: no resources.json under content/modules (run from the repo root)", file=sys.stderr)
        return 2
    failed = blocked = total = 0
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        for r in data.get("resources", []):
            total += 1
            code = status(r["url"])
            if isinstance(code, int) and 200 <= code < 400:
                continue
            if code in BLOCKED:
                blocked += 1
                print(f"BLOCKED {code}  {r['url']}  ({f.parent.name}) -> verify with a web-fetch tool or by hand")
            else:
                failed += 1
                print(f"FAILED  {code}  {r['url']}  ({f.parent.name})")
    print(f"{total} links: {total - failed - blocked} ok, {blocked} blocked, {failed} failed")
    return 1 if failed or blocked else 0


if __name__ == "__main__":
    sys.exit(main())
