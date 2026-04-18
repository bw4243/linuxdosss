"""Tests for storage.fetch_drafted_posts (C2).

Covers:
- filter by ai_reply_decision='drafted' (skipped/published/NULL rows excluded)
- NULL ai_reply_draft rows excluded
- ordering by ai_reply_decided_at DESC
- limit parameter (default 50, explicit, invalid/non-positive falls back to 50)
- empty result when table has no drafted rows
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from unittest.mock import patch

import pytest

from linuxdo.storage import fetch_drafted_posts, init_db
from linuxdo import storage as _storage


@pytest.fixture
def drafts_db():
    """Temp DB with minimal schema plus seeded rows."""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    # Reset the module-level connection pool so it binds to the new temp DB.
    prev_pool = _storage._connection_pool
    _storage._connection_pool = None
    try:
        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = db_path
            init_db()
            conn = sqlite3.connect(db_path)
            try:
                # Add the A2 decision columns if init_db didn't.
                cols = {row[1] for row in conn.execute("PRAGMA table_info(posts)").fetchall()}
                for col, decl in (
                    ("ai_reply_decision", "TEXT"),
                    ("ai_reply_decided_at", "INTEGER"),
                    ("ai_reply_draft", "TEXT"),
                ):
                    if col not in cols:
                        conn.execute(f"ALTER TABLE posts ADD COLUMN {col} {decl}")
                conn.commit()
            finally:
                conn.close()
            yield db_path
    finally:
        # Close all pool connections before unlinking (Windows file lock).
        if _storage._connection_pool is not None:
            try:
                _storage._connection_pool.close_all()
            except Exception:
                pass
        _storage._connection_pool = prev_pool
        try:
            if os.path.exists(db_path):
                os.unlink(db_path)
        except OSError:
            pass


def _insert(db_path, *, url, title, topic_id, decision, decided_at, draft):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO posts (url, title, status, site, topic_id, "
            "ai_reply_decision, ai_reply_decided_at, ai_reply_draft) "
            "VALUES (?, ?, 'notified', 'linuxdo', ?, ?, ?, ?)",
            (url, title, topic_id, decision, decided_at, draft),
        )
        conn.commit()
    finally:
        conn.close()


class TestFetchDraftedPosts:
    def test_returns_empty_when_no_drafted_rows(self, drafts_db):
        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            assert fetch_drafted_posts() == []

    def test_filters_by_drafted_decision(self, drafts_db):
        _insert(drafts_db, url="http://x/1", title="t1", topic_id=1,
                decision="drafted", decided_at=1000, draft="d1")
        _insert(drafts_db, url="http://x/2", title="t2", topic_id=2,
                decision="skipped", decided_at=1001, draft="d2")
        _insert(drafts_db, url="http://x/3", title="t3", topic_id=3,
                decision="published", decided_at=1002, draft="d3")
        _insert(drafts_db, url="http://x/4", title="t4", topic_id=4,
                decision=None, decided_at=None, draft=None)

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts()

        assert len(rows) == 1
        assert rows[0][2] == "t1"
        assert rows[0][3] == "d1"

    def test_excludes_rows_with_null_draft(self, drafts_db):
        _insert(drafts_db, url="http://x/1", title="t1", topic_id=1,
                decision="drafted", decided_at=1000, draft=None)
        _insert(drafts_db, url="http://x/2", title="t2", topic_id=2,
                decision="drafted", decided_at=1001, draft="d2")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts()

        assert [r[2] for r in rows] == ["t2"]

    def test_orders_by_decided_at_desc(self, drafts_db):
        _insert(drafts_db, url="http://x/1", title="old", topic_id=1,
                decision="drafted", decided_at=1000, draft="d1")
        _insert(drafts_db, url="http://x/2", title="new", topic_id=2,
                decision="drafted", decided_at=2000, draft="d2")
        _insert(drafts_db, url="http://x/3", title="mid", topic_id=3,
                decision="drafted", decided_at=1500, draft="d3")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts()

        assert [r[2] for r in rows] == ["new", "mid", "old"]

    def test_respects_limit(self, drafts_db):
        for i in range(5):
            _insert(drafts_db, url=f"http://x/{i}", title=f"t{i}",
                    topic_id=i, decision="drafted", decided_at=1000 + i, draft=f"d{i}")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts(limit=3)

        assert len(rows) == 3

    @pytest.mark.parametrize("bad", [0, -1, None, "abc", 3.5])
    def test_invalid_limit_falls_back_to_50(self, drafts_db, bad):
        for i in range(3):
            _insert(drafts_db, url=f"http://x/{i}", title=f"t{i}",
                    topic_id=i, decision="drafted", decided_at=1000 + i, draft=f"d{i}")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts(limit=bad)  # type: ignore[arg-type]

        # Default 50 is applied; 3 rows fit.
        assert len(rows) == 3

    def test_row_shape_matches_contract(self, drafts_db):
        _insert(drafts_db, url="http://x/1", title="t1", topic_id=42,
                decision="drafted", decided_at=1700000000, draft="hello")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts()

        assert len(rows) == 1
        post_id, topic_id, title, draft, decided_at = rows[0]
        assert isinstance(post_id, int) and post_id > 0
        assert topic_id == 42
        assert title == "t1"
        assert draft == "hello"
        assert decided_at == 1700000000

    def test_row_handles_null_topic_id(self, drafts_db):
        _insert(drafts_db, url="http://x/1", title="t1", topic_id=None,
                decision="drafted", decided_at=1000, draft="hello")

        with patch("linuxdo.storage.cfg") as mock_cfg:
            mock_cfg.db_path = drafts_db
            rows = fetch_drafted_posts()

        assert len(rows) == 1
        assert rows[0][1] is None
