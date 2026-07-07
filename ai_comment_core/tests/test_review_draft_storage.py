from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from ai_comment_core import ai_reply_storage, storage


def _reset_storage_db(monkeypatch: pytest.MonkeyPatch, db_path) -> None:
    monkeypatch.setattr(storage, "cfg", SimpleNamespace(db_path=str(db_path)))
    monkeypatch.setattr(storage, "_connection_pool", None)


def _init_posts_schema(db_path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE posts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          topic_id INTEGER,
          url TEXT NOT NULL,
          title TEXT NOT NULL,
          status TEXT NOT NULL,
          site TEXT NOT NULL DEFAULT 'linuxdo',
          post_created_at DATETIME,
          author_user_id INTEGER,
          ai_reply_status TEXT,
          ai_reply_content TEXT,
          ai_reply_at DATETIME,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
          processed_at DATETIME,
          ai_reply_decision TEXT,
          ai_reply_decided_at INTEGER,
          ai_reply_draft TEXT,
          ai_reply_source_category TEXT
        );
        CREATE UNIQUE INDEX idx_posts_site_url ON posts(site, url);
        """
    )
    conn.commit()
    conn.close()


def _init_posts_schema_without_site_url_index(db_path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE posts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          topic_id INTEGER,
          url TEXT NOT NULL,
          title TEXT NOT NULL,
          status TEXT NOT NULL,
          site TEXT NOT NULL DEFAULT 'linuxdo',
          post_created_at DATETIME,
          author_user_id INTEGER,
          ai_reply_status TEXT,
          ai_reply_content TEXT,
          ai_reply_at DATETIME,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
          processed_at DATETIME,
          ai_reply_decision TEXT,
          ai_reply_decided_at INTEGER,
          ai_reply_draft TEXT,
          ai_reply_source_category TEXT
        );
        """
    )
    conn.commit()
    conn.close()


def test_save_gui_review_draft_inserts_review_row(monkeypatch, tmp_path):
    db_path = tmp_path / "drafts.db"
    _init_posts_schema(db_path)
    _reset_storage_db(monkeypatch, db_path)

    post_id = ai_reply_storage.save_gui_review_draft(
        topic_id=42,
        url="https://linux.do/t/example/42?utm=1#frag",
        title="通用帖子标题",
        source_category="搞七捻三",
        draft="这条回复比较贴近主题。",
    )

    assert isinstance(post_id, int)
    rows = ai_reply_storage.list_review_drafts()
    assert len(rows) == 1
    row = rows[0]
    assert row.post_id == post_id
    assert row.topic_id == 42
    assert row.url == "https://linux.do/t/example/42"
    assert row.source_category == "搞七捻三"
    assert row.title == "通用帖子标题"
    assert row.draft == "这条回复比较贴近主题。"
    assert isinstance(row.decided_at, int)


def test_save_gui_review_draft_does_not_require_site_url_unique_index(monkeypatch, tmp_path):
    db_path = tmp_path / "legacy_without_unique_index.db"
    _init_posts_schema_without_site_url_index(db_path)
    _reset_storage_db(monkeypatch, db_path)

    post_id = ai_reply_storage.save_gui_review_draft(
        topic_id=2531605,
        url="https://linux.do/t/example/2531605",
        title="旧库也能保存草稿",
        source_category="搞七捻三",
        draft="这是一条旧库兼容的待审草稿。",
    )

    assert isinstance(post_id, int)
    rows = ai_reply_storage.list_review_drafts()
    assert len(rows) == 1
    assert rows[0].post_id == post_id
    assert rows[0].title == "旧库也能保存草稿"
    assert rows[0].draft == "这是一条旧库兼容的待审草稿。"


def test_save_gui_review_draft_updates_existing_url(monkeypatch, tmp_path):
    db_path = tmp_path / "drafts.db"
    _init_posts_schema(db_path)
    _reset_storage_db(monkeypatch, db_path)

    first_id = ai_reply_storage.save_gui_review_draft(
        topic_id=42,
        url="https://linux.do/t/example/42",
        title="旧标题",
        source_category="旧版块",
        draft="旧草稿",
    )
    second_id = ai_reply_storage.save_gui_review_draft(
        topic_id=42,
        url="https://linux.do/t/example/42/",
        title="新标题",
        source_category="新版块",
        draft="新草稿",
    )

    assert second_id == first_id
    rows = ai_reply_storage.list_review_drafts()
    assert len(rows) == 1
    assert rows[0].title == "新标题"
    assert rows[0].source_category == "新版块"
    assert rows[0].draft == "新草稿"


def test_has_pending_review_draft_matches_topic_id_and_url(monkeypatch, tmp_path):
    db_path = tmp_path / "drafts.db"
    _init_posts_schema(db_path)
    _reset_storage_db(monkeypatch, db_path)
    ai_reply_storage.save_gui_review_draft(
        topic_id=42,
        url="https://linux.do/t/example/42",
        title="标题",
        source_category="版块",
        draft="草稿",
    )

    assert ai_reply_storage.has_pending_review_draft(
        topic_id=42,
        url="https://linux.do/t/other/999",
    )
    assert ai_reply_storage.has_pending_review_draft(
        topic_id=None,
        url="https://linux.do/t/example/42?utm=x",
    )
    assert not ai_reply_storage.has_pending_review_draft(
        topic_id=99,
        url="https://linux.do/t/other/99",
    )


def test_fetch_posts_for_ai_reply_excludes_decided_rows(monkeypatch, tmp_path):
    db_path = tmp_path / "drafts.db"
    _init_posts_schema(db_path)
    _reset_storage_db(monkeypatch, db_path)
    conn = sqlite3.connect(str(db_path))
    conn.executemany(
        """
        INSERT INTO posts(
          topic_id, url, title, status, site, author_user_id,
          ai_reply_status, ai_reply_decision, ai_reply_draft
        ) VALUES (?, ?, ?, 'notified', 'linuxdo', 1, NULL, ?, ?)
        """,
        [
            (1, "https://linux.do/t/a/1", "eligible", None, None),
            (2, "https://linux.do/t/b/2", "pending", "drafted", "draft"),
            (3, "https://linux.do/t/c/3", "published", "published", "sent"),
        ],
    )
    conn.commit()
    conn.close()

    rows = storage.fetch_posts_for_ai_reply()

    assert [(row[3], row[2]) for row in rows] == [(1, "eligible")]
