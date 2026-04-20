#!/usr/bin/env python3
"""Daily dry-run draft inspection for D1 observation period.

Usage:
    python3 scripts/check_drafts.py
    LINUXDO_DB=path/to/posts.db python3 scripts/check_drafts.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("LINUXDO_DB", str(REPO_ROOT / "dev_data" / "posts.db"))


def main() -> int:
    path = Path(DB_PATH)
    if not path.exists():
        print(f"DB not found: {path}", file=sys.stderr)
        print("Set LINUXDO_DB env if your DB lives elsewhere.", file=sys.stderr)
        return 1

    with sqlite3.connect(path) as conn:
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(posts)")
        cols = {row[1] for row in cur.fetchall()}
        if "ai_reply_decision" not in cols:
            print(
                "ai_reply_decision column missing. Run:\n"
                "  PYTHONPATH=LinuxDo python -m linuxdo.cli migrate",
                file=sys.stderr,
            )
            return 2

        print(f"DB: {path}")
        print("-" * 60)

        cur.execute(
            "SELECT COALESCE(ai_reply_decision,'<null>'), COUNT(*) "
            "FROM posts GROUP BY ai_reply_decision"
        )
        dist = dict(cur.fetchall())
        print("decision distribution:", dist)

        cur.execute(
            "SELECT COUNT(*) FROM posts "
            "WHERE ai_reply_decision='drafted' "
            "AND ai_reply_decided_at >= strftime('%s','now','-1 day')"
        )
        print("drafted in last 24h:", cur.fetchone()[0])

        cur.execute(
            "SELECT COUNT(*) FROM posts "
            "WHERE ai_reply_decision='drafted' "
            "AND ai_reply_decided_at >= strftime('%s','now','-7 day')"
        )
        print("drafted in last 7 days:", cur.fetchone()[0])

        print("-" * 60)
        print("5 most recent drafts:")
        cur.execute(
            "SELECT topic_id, "
            "datetime(ai_reply_decided_at,'unixepoch','localtime'), "
            "substr(title,1,40), substr(ai_reply_draft,1,80) "
            "FROM posts WHERE ai_reply_decision='drafted' "
            "ORDER BY ai_reply_decided_at DESC LIMIT 5"
        )
        rows = cur.fetchall()
        if not rows:
            print("  (none yet — GUI を起動して AI 评论を有効化してください)")
        for topic_id, when, title, draft in rows:
            print(f"  [{when}] topic={topic_id}")
            print(f"    title: {title!r}")
            print(f"    draft: {draft!r}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
