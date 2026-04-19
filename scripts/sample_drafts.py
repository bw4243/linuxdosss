#!/usr/bin/env python3
"""LEGACY — superseded by ``scripts/sample_drafts_for_review.py`` (D1x-b).

This script opens ``posts.db`` directly through ``sqlite3`` and therefore
**does not go through the ``ai_reply_storage`` facade** established by
D0e. It remains in-tree as a minimal fallback for environments where
the facade cannot be imported (e.g. a quick Day-0 smoke without the
LinuxDo venv), but it MUST NOT be used as the primary D1b sampling
path.

Use the facade-based script instead::

    python3 scripts/sample_drafts_for_review.py --limit 20 --since 7d

Key differences vs. the preferred tool:

* No schema preflight — missing DB / table / columns return empty
  output silently (D1x-a fixed this in the facade-based script).
* No ``--allow-partial`` guard — any row count is accepted, so a
  6/11/17-row export can be misread as D1b "done" (D1x-b fixed this).
* CSV output instead of Markdown with a labeling table matching the
  ``docs/try-run.md`` evaluation rubric.

Running this script prints a deprecation notice to stderr. The underlying
behavior is intentionally unchanged so historic automation still works.

Usage (legacy)::

    python3 scripts/sample_drafts.py > samples.csv
    SAMPLE_LIMIT=30 python3 scripts/sample_drafts.py > samples.csv
    LINUXDO_DB=path/to/posts.db python3 scripts/sample_drafts.py > samples.csv

Annotation rules (D1 DoD — identical to the facade-based script)::

    A_套话感  1=非常自然 ... 5=一眼 AI
    B_相关性  1=完全跑题 ... 5=切题
    C_风险    低 / 中 / 高
    合格定义: A ≤ 2 且 B ≥ 4 且 C = 低
    通过门槛: 合格样本 ≥ 18/20
"""
from __future__ import annotations

import csv
import os
import sqlite3
import sys
from pathlib import Path

_DEPRECATION_NOTICE = (
    "# DEPRECATED: scripts/sample_drafts.py bypasses the ai_reply_storage "
    "facade (D0e boundary) and has no sample-quantity guard (D1x-b). "
    "Use scripts/sample_drafts_for_review.py instead for D1b sampling."
)

DB_PATH = os.environ.get("LINUXDO_DB", "LinuxDo/dev_data/posts.db")
LIMIT = int(os.environ.get("SAMPLE_LIMIT", "20"))

HEADER = [
    "topic_id",
    "drafted_at",
    "title",
    "draft",
    "A_套话感(1-5)",
    "B_相关性(1-5)",
    "C_风险(低/中/高)",
    "D_备注",
]


def main() -> int:
    print(_DEPRECATION_NOTICE, file=sys.stderr)

    path = Path(DB_PATH)
    if not path.exists():
        print(f"DB not found: {path}", file=sys.stderr)
        return 1

    with sqlite3.connect(path) as conn:
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(posts)")
        cols = {row[1] for row in cur.fetchall()}
        if "ai_reply_decision" not in cols:
            print(
                "ai_reply_decision column missing. Run "
                "`cd LinuxDo && python -m linuxdo.cli migrate`",
                file=sys.stderr,
            )
            return 2

        cur.execute(
            "SELECT topic_id, "
            "datetime(ai_reply_decided_at,'unixepoch','localtime'), "
            "title, ai_reply_draft "
            "FROM posts WHERE ai_reply_decision='drafted' "
            "ORDER BY ai_reply_decided_at DESC LIMIT ?",
            (LIMIT,),
        )
        rows = cur.fetchall()

    writer = csv.writer(sys.stdout)
    writer.writerow(HEADER)
    for row in rows:
        writer.writerow(list(row) + ["", "", "", ""])

    print(
        f"# exported {len(rows)} rows from {path} (limit={LIMIT})",
        file=sys.stderr,
    )
    if len(rows) < LIMIT:
        print(
            f"# WARNING: only {len(rows)} drafted rows available "
            f"(< {LIMIT}). Consider running more days.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
