# GUI General AI Reply Approval Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Convert the GUI welfare/lottery reply flow into a general AI reply workflow that skips lottery/freebie/welfare posts, uses a general reply prompt, and supports unattended approval drafts with title and category context.

**Architecture:** Keep the legacy lottery batch path intact by introducing an explicit reply policy boundary. Add storage facade APIs for GUI review drafts, then wire the GUI general reply tab to save review drafts and call AI generation with the `general` policy.

**Tech Stack:** Python 3, Tkinter GUI, SQLite migrations, `ai_comment_core`, pytest, static GUI regression tests.

## Global Constraints

- The GUI general-reply path must call generation with the `general` policy.
- Existing batch methods such as `process_lottery_posts(...)` and `reply_post(...)` keep the `lottery` policy unless a future task explicitly changes them.
- The lottery detector is reused as an exclusion detector in `general` policy.
- General policy must not require `_is_content_lottery_related(...)`, must not fail replies because content validation says "not lottery related", and must not require generated replies to pass lottery relevance checks.
- Existing custom `AI_REPLY_PROMPT_TEMPLATE` values remain supported and take precedence over the default prompt.
- If `save_gui_review_draft(...)` fails, the GUI logs the failure and must not call `do_reply(...)`.
- No tests should perform live linux.do publishing.
- User-facing GUI copy should describe general AI reply instead of lottery/welfare reply.

---

## File Structure

- `ai_comment_core/migrations/027_add_ai_reply_source_category.sql`: add nullable source-category metadata for pending GUI review drafts.
- `ai_comment_core/migrations/027_add_ai_reply_source_category_rollback.sql`: rollback the new column using the existing copy-table migration style.
- `ai_comment_core/storage.py`: own SQLite queries for GUI review draft insert/update/list/dedup and exclude already-decided rows from batch candidates.
- `ai_comment_core/ai_reply_storage.py`: expose typed facade APIs used by GUI and draft tab.
- `ai_comment_core/config.py`: replace the default fallback prompt with a general forum-reply prompt while keeping template placeholders.
- `ai_comment_core/ai_reply_generator.py`: add policy-aware prompt/default selection and policy-aware generated-reply validation.
- `ai_comment_core/ai_reply_manager.py`: add policy-aware gates so GUI general reply can skip lottery topics while legacy lottery batch behavior remains unchanged.
- `linux_do_gui.py`: accept `review` mode, pass source category through topic objects, call general-policy generation, save review drafts, and render category-aware draft rows.
- `linux_do_gui_lottery_tab.py`: change visible labels from lottery/welfare wording to general AI reply wording and add `review` radio option.
- Tests under `ai_comment_core/tests/`, `tests/`, and `LinuxDo/tests/`: targeted regression coverage without live publishing.

---

### Task 1: Review Draft Storage Facade

**Files:**
- Create: `ai_comment_core/migrations/027_add_ai_reply_source_category.sql`
- Create: `ai_comment_core/migrations/027_add_ai_reply_source_category_rollback.sql`
- Modify: `ai_comment_core/storage.py`
- Modify: `ai_comment_core/ai_reply_storage.py`
- Create: `ai_comment_core/tests/test_review_draft_storage.py`

**Interfaces:**
- Produces: `ai_comment_core.ai_reply_storage.ReviewDraftRow`
- Produces: `ai_comment_core.ai_reply_storage.list_review_drafts(limit: int = 50) -> list[ReviewDraftRow]`
- Produces: `ai_comment_core.ai_reply_storage.has_pending_review_draft(*, topic_id: int | None, url: str) -> bool`
- Produces: `ai_comment_core.ai_reply_storage.save_gui_review_draft(*, topic_id: int | None, url: str, title: str, source_category: str, draft: str) -> int | None`
- Produces: `ai_comment_core.storage.fetch_posts_for_ai_reply(...)` excludes rows with any non-null `ai_reply_decision`.
- Consumes: `ai_comment_core.validators.sanitize_title(...)` and `validate_url(...)` for safe persisted topic metadata.

- [ ] **Step 1: Write failing storage tests**

Create `ai_comment_core/tests/test_review_draft_storage.py`:

```python
from __future__ import annotations

import sqlite3

import pytest

from ai_comment_core import ai_reply_storage, storage


def _reset_storage_db(monkeypatch: pytest.MonkeyPatch, db_path) -> None:
    monkeypatch.setattr(storage.cfg, "db_path", str(db_path), raising=False)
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
```

- [ ] **Step 2: Run storage tests to verify RED**

Run:

```bash
pytest ai_comment_core/tests/test_review_draft_storage.py -q
```

Expected: FAIL with missing attributes such as `save_gui_review_draft`, `list_review_drafts`, or missing `ai_reply_source_category` query support.

- [ ] **Step 3: Add migration files**

Create `ai_comment_core/migrations/027_add_ai_reply_source_category.sql`:

```sql
-- Migration: 027_add_ai_reply_source_category.sql
-- Description: Store source category metadata for GUI AI reply review drafts.

ALTER TABLE posts ADD COLUMN ai_reply_source_category TEXT;

CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_source_category
  ON posts(ai_reply_source_category)
  WHERE ai_reply_source_category IS NOT NULL;
```

Create `ai_comment_core/migrations/027_add_ai_reply_source_category_rollback.sql`:

```sql
-- Rollback: 027_add_ai_reply_source_category.sql
-- Description: Remove ai_reply_source_category from posts.

DROP INDEX IF EXISTS idx_posts_ai_reply_source_category;

CREATE TABLE posts_rollback_tmp (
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
  ai_reply_draft TEXT
);

INSERT INTO posts_rollback_tmp (
  id, topic_id, url, title, status, site, post_created_at, author_user_id,
  ai_reply_status, ai_reply_content, ai_reply_at, created_at, processed_at,
  ai_reply_decision, ai_reply_decided_at, ai_reply_draft
)
SELECT
  id, topic_id, url, title, status, site, post_created_at, author_user_id,
  ai_reply_status, ai_reply_content, ai_reply_at, created_at, processed_at,
  ai_reply_decision, ai_reply_decided_at, ai_reply_draft
FROM posts;

DROP TABLE posts;
ALTER TABLE posts_rollback_tmp RENAME TO posts;

CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_site_url ON posts(site, url);
CREATE INDEX IF NOT EXISTS idx_posts_site_status ON posts(site, status) WHERE status = 'new';
CREATE INDEX IF NOT EXISTS idx_posts_status_ai_reply ON posts(status, ai_reply_status) WHERE status = 'notified' AND ai_reply_status IS NULL;
CREATE INDEX IF NOT EXISTS idx_posts_site_topic_id ON posts(site, topic_id) WHERE topic_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
CREATE INDEX IF NOT EXISTS idx_posts_created_at_desc ON posts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_topic_id ON posts(topic_id);
CREATE INDEX IF NOT EXISTS idx_posts_post_created_at ON posts(post_created_at);
CREATE INDEX IF NOT EXISTS idx_posts_author_user_id ON posts(author_user_id);
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_status ON posts(ai_reply_status);
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_decision
  ON posts(ai_reply_decision)
  WHERE ai_reply_decision IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_covering ON posts(status, ai_reply_status, id, url, title, topic_id)
  WHERE status = 'notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL;
```

- [ ] **Step 4: Add storage functions**

Modify `ai_comment_core/storage.py` imports if needed:

```python
from .validators import sanitize_title, validate_url, validate_post_status, ValidationError
```

Add functions after `fetch_drafted_posts(...)`:

```python
def _canonical_linuxdo_url(url: str) -> str:
    return validate_url(url, allowed_domains=["linux.do"])


def has_pending_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
) -> bool:
    normalized_url = ""
    try:
        normalized_url = _canonical_linuxdo_url(url) if url else ""
    except ValidationError:
        normalized_url = str(url or "").strip()

    clauses = ["ai_reply_decision='drafted'", "ai_reply_draft IS NOT NULL"]
    params: list[Any] = []
    identity_clauses = []
    if isinstance(topic_id, int) and topic_id > 0:
        identity_clauses.append("topic_id=?")
        params.append(topic_id)
    if normalized_url:
        identity_clauses.append("url=?")
        params.append(normalized_url)
    if not identity_clauses:
        return False
    sql = (
        "SELECT 1 FROM posts WHERE "
        + " AND ".join(clauses)
        + " AND ("
        + " OR ".join(identity_clauses)
        + ") LIMIT 1"
    )
    with _get_connection() as conn:
        try:
            return conn.execute(sql, params).fetchone() is not None
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to check pending review draft: {e}")
            return False


def save_gui_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
    title: str,
    source_category: str,
    draft: str,
) -> Optional[int]:
    try:
        normalized_url = _canonical_linuxdo_url(url)
        clean_title = sanitize_title(title)
    except ValidationError as e:
        log.error(f"Invalid GUI review draft topic metadata: {e}")
        return None
    clean_category = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(source_category or ""))
    clean_category = re.sub(r"\s+", " ", clean_category).strip()[:200]
    clean_draft = str(draft or "").strip()
    if not clean_draft:
        log.error("Cannot save empty GUI review draft")
        return None
    clean_topic_id = int(topic_id) if isinstance(topic_id, int) and topic_id > 0 else None

    with _get_connection() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO posts(
                  topic_id, url, title, status, site, ai_reply_decision,
                  ai_reply_decided_at, ai_reply_draft, ai_reply_source_category
                )
                VALUES (?, ?, ?, 'notified', 'linuxdo', 'drafted',
                        CAST(strftime('%s','now') AS INTEGER), ?, ?)
                ON CONFLICT(site, url) DO UPDATE SET
                  topic_id=COALESCE(excluded.topic_id, posts.topic_id),
                  title=excluded.title,
                  status='notified',
                  ai_reply_decision='drafted',
                  ai_reply_decided_at=CAST(strftime('%s','now') AS INTEGER),
                  ai_reply_draft=excluded.ai_reply_draft,
                  ai_reply_source_category=excluded.ai_reply_source_category
                """,
                (clean_topic_id, normalized_url, clean_title, clean_draft, clean_category),
            )
            row = conn.execute(
                "SELECT id FROM posts WHERE site='linuxdo' AND url=?",
                (normalized_url,),
            ).fetchone()
            conn.commit()
            return int(row["id"]) if row is not None else None
        except sqlite3.DatabaseError as e:
            conn.rollback()
            log.exception(f"Failed to save GUI review draft: {e}")
            return None


def fetch_review_drafts(limit: int = 50) -> list[tuple[int, Optional[int], str, str, str, str, Optional[int]]]:
    if not isinstance(limit, int) or limit <= 0:
        limit = 50
    with _get_connection() as conn:
        try:
            rows = conn.execute(
                """
                SELECT id, topic_id, url, COALESCE(ai_reply_source_category, '') AS source_category,
                       title, ai_reply_draft, ai_reply_decided_at
                FROM posts
                WHERE ai_reply_decision='drafted' AND ai_reply_draft IS NOT NULL
                ORDER BY ai_reply_decided_at DESC LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [
                (
                    int(r["id"]),
                    int(r["topic_id"]) if r["topic_id"] is not None else None,
                    str(r["url"]),
                    str(r["source_category"] or ""),
                    str(r["title"]),
                    str(r["ai_reply_draft"]),
                    int(r["ai_reply_decided_at"]) if r["ai_reply_decided_at"] is not None else None,
                )
                for r in rows
            ]
        except sqlite3.DatabaseError as e:
            msg = str(e).lower()
            if "no such table" in msg or "no such column" in msg:
                log.warning("Review draft storage schema not ready", db_path=cfg.db_path, error=str(e))
                return []
            log.exception(f"Failed to fetch review drafts: {e}")
            return []
```

Update `fetch_posts_for_ai_reply(...)` SQL:

```python
    WHERE status='notified'
      AND ai_reply_status IS NULL
      AND ai_reply_decision IS NULL
      AND topic_id IS NOT NULL
```

- [ ] **Step 5: Add facade wrappers**

Modify `ai_comment_core/ai_reply_storage.py`:

```python
from typing import List, NamedTuple, Optional, Sequence, Tuple
```

Extend storage imports:

```python
from .storage import (
    fetch_drafted_posts as _fetch_drafted_posts,
    fetch_review_drafts as _fetch_review_drafts,
    get_ai_reply_metrics_since as _get_ai_reply_metrics_since,
    has_pending_review_draft as _has_pending_review_draft,
    save_gui_review_draft as _save_gui_review_draft,
    update_ai_reply_decision as _update_ai_reply_decision,
    update_ai_reply_status as _update_ai_reply_status,
)
```

Add after `DraftRow`:

```python
class ReviewDraftRow(NamedTuple):
    post_id: int
    topic_id: Optional[int]
    url: str
    source_category: str
    title: str
    draft: str
    decided_at: Optional[int]
```

Add facade functions after `list_drafts(...)`:

```python
def list_review_drafts(limit: int = 50) -> List[ReviewDraftRow]:
    """Return pending GUI review drafts with topic URL and source category."""
    return [
        ReviewDraftRow(
            post_id=post_id,
            topic_id=topic_id,
            url=url,
            source_category=source_category,
            title=title,
            draft=draft,
            decided_at=decided_at,
        )
        for post_id, topic_id, url, source_category, title, draft, decided_at
        in _fetch_review_drafts(limit=limit)
    ]


def has_pending_review_draft(*, topic_id: Optional[int], url: str) -> bool:
    """Return True when a topic already has an unpublished review draft."""
    return _has_pending_review_draft(topic_id=topic_id, url=url)


def save_gui_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
    title: str,
    source_category: str,
    draft: str,
) -> Optional[int]:
    """Persist a GUI-generated reply as a pending human-review draft."""
    return _save_gui_review_draft(
        topic_id=topic_id,
        url=url,
        title=title,
        source_category=source_category,
        draft=draft,
    )
```

- [ ] **Step 6: Run storage tests to verify GREEN**

Run:

```bash
pytest ai_comment_core/tests/test_review_draft_storage.py -q
```

Expected: PASS.

- [ ] **Step 7: Commit storage task**

Run:

```bash
git add ai_comment_core/migrations/027_add_ai_reply_source_category.sql ai_comment_core/migrations/027_add_ai_reply_source_category_rollback.sql ai_comment_core/storage.py ai_comment_core/ai_reply_storage.py ai_comment_core/tests/test_review_draft_storage.py
git commit -m "feat(ai-reply): add gui review draft storage"
```

---

### Task 2: Policy-Aware Reply Gates And General Prompt

**Files:**
- Modify: `ai_comment_core/config.py`
- Modify: `ai_comment_core/ai_reply_generator.py`
- Modify: `ai_comment_core/ai_reply_manager.py`
- Create: `ai_comment_core/tests/test_general_reply_policy.py`
- Create: `ai_comment_core/tests/test_general_reply_prompt.py`

**Interfaces:**
- Produces: `ReplyPolicy = Literal["lottery", "general"]` in `ai_comment_core.ai_reply_manager`.
- Produces: `AIReplyManager.generate_reply_for_content(..., reply_policy: ReplyPolicy = "lottery")`.
- Produces: `AIReplyGenerator.generate_reply(topic_content, reply_policy: str = "lottery")`.
- Produces: `AIReplyGenerator._validate_and_filter_reply(reply_content, topic_id=None, reply_policy="lottery")`.
- Consumes: existing `LotteryPostDetector` for exclusion under `general` policy.

- [ ] **Step 1: Write failing manager policy tests**

Create `ai_comment_core/tests/test_general_reply_policy.py`:

```python
from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai_comment_core.ai_reply_generator import ContentValidation
from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.settings import reset_settings_cache


@contextmanager
def _clean_env(**overrides: str) -> Iterator[None]:
    saved = {key: os.environ[key] for key in overrides if key in os.environ}
    for key in ("AI_API_KEY", "AI_REPLY_VALIDATE_CONTENT"):
        os.environ.pop(key, None)
    try:
        with patch.dict(os.environ, overrides, clear=False):
            reset_settings_cache()
            yield
    finally:
        for key in ("AI_API_KEY", "AI_REPLY_VALIDATE_CONTENT"):
            os.environ.pop(key, None)
        os.environ.update(saved)
        reset_settings_cache()


def _topic(title: str = "普通技术讨论") -> TopicContent:
    return TopicContent(
        topic_id=123,
        title=title,
        content="这里讨论一个实际问题的处理方式。",
        reply_count=5,
        replies=[
            Reply(user_id=i, username=f"user{i}", content=f"有用回复 {i}", created_at="2026-01-01")
            for i in range(5)
        ],
    )


def _manager(*, lottery_match: bool, validation: ContentValidation | None = None):
    from ai_comment_core.ai_reply_manager import AIReplyManager

    manager = AIReplyManager.__new__(AIReplyManager)
    manager.topic_content_fetcher = MagicMock()
    manager.topic_content_fetcher.has_enough_replies.return_value = True
    manager.topic_content_fetcher.should_skip_author.return_value = False
    manager.lottery_detector = MagicMock()
    manager.lottery_detector.is_lottery_post.return_value = lottery_match
    manager.lottery_detector.get_lottery_keywords.return_value = ["抽奖", "福利"]
    manager.ai_reply_generator = MagicMock()
    manager.ai_reply_generator.validate_content = AsyncMock(
        return_value=validation
        or ContentValidation(is_lottery_related=False, is_phishing=False, reason="ordinary")
    )
    manager.ai_reply_generator.generate_reply = AsyncMock(return_value="这点确实值得讨论。")
    manager.trace_logger = MagicMock()
    manager.reply_count_this_run = 0
    manager.reply_attempts_this_run = 0
    manager.max_replies_per_run = 5
    manager.reply_interval_minutes = 0
    manager.last_reply_time = None
    manager.last_generate_failure_reason = ""
    manager.last_generate_failure_detail = ""
    manager.last_review_reason = ""
    manager.last_review_detail = ""
    manager.skip_users = []
    return manager


def test_general_policy_allows_non_lottery_topic_even_when_validation_not_lottery():
    manager = _manager(lottery_match=False)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="general",
            )
        )

    assert skipped is False
    assert reason == ""
    assert draft == "这点确实值得讨论。"
    manager.ai_reply_generator.generate_reply.assert_awaited_once()


def test_general_policy_skips_lottery_topic_before_generation():
    manager = _manager(lottery_match=True)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("抽奖送福利"),
                reply_policy="general",
            )
        )

    assert skipped is True
    assert reason == "excluded_lottery_topic"
    assert draft is None
    manager.ai_reply_generator.generate_reply.assert_not_awaited()


def test_lottery_policy_keeps_existing_not_lottery_gate():
    manager = _manager(lottery_match=False)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="lottery",
            )
        )

    assert skipped is True
    assert reason == "not_lottery"
    assert draft is None
    manager.ai_reply_generator.generate_reply.assert_not_awaited()


def test_general_policy_still_blocks_phishing_validation():
    manager = _manager(
        lottery_match=False,
        validation=ContentValidation(is_lottery_related=False, is_phishing=True, reason="phishing"),
    )

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="general",
            )
        )

    assert skipped is True
    assert reason == "validation_phishing"
    assert draft is None
```

- [ ] **Step 2: Write failing prompt and output-validation tests**

Create `ai_comment_core/tests/test_general_reply_prompt.py`:

```python
from __future__ import annotations

from unittest.mock import patch

from ai_comment_core import config as config_module
from ai_comment_core.ai_reply_generator import AIReplyGenerator, ReplyStyleAnalysis
from ai_comment_core.api_scraper import Reply, TopicContent


def _generator() -> AIReplyGenerator:
    gen = AIReplyGenerator.__new__(AIReplyGenerator)
    gen.context_selector = type("Selector", (), {"select": lambda self, topic: topic})()
    gen.lottery_expressions = ["冲冲冲", "拉低中奖率"]
    gen.forbidden_patterns = []
    gen.allowed_domains = ["linux.do"]
    gen.last_failure_reason = ""
    gen.last_failure_detail = ""
    return gen


def _topic() -> TopicContent:
    return TopicContent(
        topic_id=7,
        title="Python 打包问题讨论",
        content="讨论如何处理依赖冲突。",
        reply_count=2,
        replies=[
            Reply(user_id=1, username="u1", content="这个可以先看锁文件。", created_at="2026-01-01"),
            Reply(user_id=2, username="u2", content="我一般会分环境验证。", created_at="2026-01-01"),
        ],
    )


def _style() -> ReplyStyleAnalysis:
    return ReplyStyleAnalysis(
        avg_length=18,
        median_length=18,
        tone="neutral",
        common_patterns=[],
        has_emojis=False,
        has_mentions=False,
        language_style="casual",
    )


def test_default_ai_reply_prompt_is_general_not_lottery():
    template = config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE
    assert "普通用户" in template
    assert "抽奖/送福利帖子" not in template
    assert "通用" in template or "当前帖子" in template


def test_general_prompt_contains_topic_context_and_avoids_freebie_language():
    gen = _generator()
    with patch.object(config_module.cfg, "ai_reply_prompt_template", config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE):
        prompt = gen._build_reply_prompt(_topic(), _style(), reply_policy="general")

    assert "Python 打包问题讨论" in prompt
    assert "依赖冲突" in prompt
    assert "抽奖/送福利帖子" not in prompt
    assert "避免" in prompt


def test_general_output_validation_does_not_require_lottery_relevance():
    gen = _generator()
    with patch.object(config_module.cfg, "ai_reply_min_reply_length", 5), patch.object(
        config_module.cfg, "ai_reply_max_reply_length", 200
    ):
        result = gen._validate_and_filter_reply(
            "这个可以先从依赖锁定和复现环境排查。",
            topic_id=7,
            reply_policy="general",
        )

    assert result == "这个可以先从依赖锁定和复现环境排查。"
    assert gen.last_failure_reason == ""


def test_lottery_output_validation_keeps_lottery_relevance_guard():
    gen = _generator()
    with patch.object(config_module.cfg, "ai_reply_min_reply_length", 5), patch.object(
        config_module.cfg, "ai_reply_max_reply_length", 200
    ):
        result = gen._validate_and_filter_reply(
            "这个可以先从依赖锁定和复现环境排查。",
            topic_id=7,
            reply_policy="lottery",
        )

    assert result is None
    assert gen.last_failure_reason == "reply_not_lottery_relevant"
```

- [ ] **Step 3: Run policy/prompt tests to verify RED**

Run:

```bash
pytest ai_comment_core/tests/test_general_reply_policy.py ai_comment_core/tests/test_general_reply_prompt.py -q
```

Expected: FAIL because `reply_policy` parameters and the general prompt are not implemented.

- [ ] **Step 4: Update default prompt**

Modify `ai_comment_core/config.py` around `DEFAULT_AI_REPLY_PROMPT_TEMPLATE`:

```python
DEFAULT_AI_REPLY_PROMPT_TEMPLATE = (
    "你是 linux.do 论坛里的普通用户，正在围绕当前帖子自然回复。\n\n"
    "【帖子信息】\n"
    "标题：{title}\n"
    "正文：{content}\n"
    "{requirements_block}\n\n"
    "【最近回复示例】\n"
    "{replies_examples}\n\n"
    "【风格参考】\n"
    "{style_analysis}\n\n"
    "【生成要求】\n"
    "1. 像真人顺手回帖，不要像客服、公告或 AI。\n"
    "2. 回复必须围绕帖子标题和正文的具体内容，不要空泛刷存在感。\n"
    "3. 优先一句话，必要时两句；长度控制在 {target_length_min}-{target_length_max} 个字符之间，且不少于 {min_length} 个字符，不要超过 {max_length} 个字符。\n"
    "4. 可以补充一个具体看法、经验、提醒或追问；不要编造自己没有做过的操作或经历。\n"
    "5. 尽量换个说法，不要复读示例回复，不要只写空泛的“感谢分享/支持一下”。\n"
    "6. 少用夸张语气、连续感叹号和表情；只有示例里常用时再少量模仿。\n"
    "7. 除非帖子本身就在讨论这些内容，不要使用抽奖、中奖、蹲、参与、福利、赠送、活动等福利帖话术。\n"
    "8. 禁止出现“AI”“生成”“作为用户”“我认为”“首先/其次”等生硬表达。\n"
    "9. 直接输出最终回复正文，不要解释，不要加引号，不要带序号。"
)
```

- [ ] **Step 5: Make generator policy-aware**

Modify `ai_comment_core/ai_reply_generator.py` signatures and call sites:

```python
async def generate_reply(
    self,
    topic_content: TopicContent,
    reply_policy: str = "lottery",
) -> Optional[str]:
```

Change the prompt build call:

```python
prompt = self._build_reply_prompt(
    context_topic,
    style_analysis,
    requirements,
    reply_policy=reply_policy,
)
```

Change generated content validation:

```python
validated_reply = self._validate_and_filter_reply(
    reply_content,
    topic_content.topic_id,
    reply_policy=reply_policy,
)
```

Change `_build_reply_prompt` signature:

```python
def _build_reply_prompt(
    self,
    topic_content: TopicContent,
    style_analysis: ReplyStyleAnalysis,
    requirements: Optional[ReplyRequirements] = None,
    reply_policy: str = "lottery",
) -> str:
```

Change fallback call:

```python
return DEFAULT_AI_REPLY_PROMPT_TEMPLATE.format(**prompt_context)
```

Change `_validate_and_filter_reply` signature and lottery relevance block:

```python
def _validate_and_filter_reply(
    self,
    reply_content: str,
    topic_id: Optional[int] = None,
    reply_policy: str = "lottery",
) -> Optional[str]:
    ...
    if reply_policy == "lottery" and not self._is_lottery_relevant(reply_content):
        self._remember_failure("reply_not_lottery_relevant", "生成内容未命中抽奖/福利语义")
        log_skip_reason(
            "Reply not relevant to lottery context",
            topic_id=topic_id,
            additional_data={"reply_content": reply_content},
        )
        return None
```

- [ ] **Step 6: Make manager policy-aware**

Modify `ai_comment_core/ai_reply_manager.py` imports:

```python
from typing import Literal

ReplyPolicy = Literal["lottery", "general"]
```

Change `generate_reply_for_content` signature:

```python
async def generate_reply_for_content(
    self,
    topic_content: TopicContent,
    main_author_id: Optional[int] = None,
    *,
    count_on_draft: bool = True,
    reply_policy: ReplyPolicy = "lottery",
) -> Tuple[bool, str, Optional[str]]:
```

Pass policy through:

```python
gate_result = self._evaluate_reply_gate(
    topic_content,
    main_author_id,
    reply_policy=reply_policy,
)
...
validation_gate = await self._validate_content_safety(
    topic_content,
    main_author_id=main_author_id,
    reply_policy=reply_policy,
)
...
draft = await self._generate_reply(topic_content, reply_policy=reply_policy)
```

Change `_evaluate_reply_gate` signature and first gate:

```python
def _evaluate_reply_gate(
    self,
    topic_content: TopicContent,
    main_author_id: Optional[int] = None,
    *,
    reply_policy: ReplyPolicy = "lottery",
) -> Optional[UseCaseResult]:
    title = (topic_content.title or "").strip()
    is_lottery = self.lottery_detector.is_lottery_post(title)
    if reply_policy == "lottery" and not is_lottery:
        self._remember_review("not_lottery", "标题未命中抽奖关键词")
        result = UseCaseResult(outcome="skipped", reason="not_lottery")
        ...
        return result
    if reply_policy == "general" and is_lottery:
        self._remember_review("excluded_lottery_topic", "通用回复已屏蔽抽奖/福利类帖子")
        result = UseCaseResult(outcome="skipped", reason="excluded_lottery_topic")
        ...
        return result
```

Keep the existing trace-writing block shape for both branches.

Change `_should_reply_to_post` signature and lottery content gate:

```python
def _should_reply_to_post(
    self,
    topic_content: TopicContent,
    *,
    reply_policy: ReplyPolicy = "lottery",
) -> bool:
    ...
    if reply_policy == "lottery" and not self._is_content_lottery_related(topic_content):
        ...
        return False
```

Change `_validate_content_safety` signature and non-lottery validation:

```python
async def _validate_content_safety(
    self,
    topic_content: TopicContent,
    *,
    post_id: Optional[int] = None,
    main_author_id: Optional[int] = None,
    reply_policy: ReplyPolicy = "lottery",
) -> Optional[str]:
    ...
    if reply_policy == "lottery" and not result.is_lottery_related:
        ...
        return _skip("validation_not_lottery", detail)
```

Change `_generate_reply` signature:

```python
async def _generate_reply(
    self,
    topic_content: TopicContent,
    *,
    reply_policy: ReplyPolicy = "lottery",
) -> Optional[str]:
    ...
    reply_content = await self.ai_reply_generator.generate_reply(
        topic_content,
        reply_policy=reply_policy,
    )
```

Update `regenerate_draft(...)` later in Task 4 to pass `reply_policy="general"` for GUI drafts once review rows have a source. Leave it lottery-policy for now if no source is available.

- [ ] **Step 7: Run policy/prompt tests to verify GREEN**

Run:

```bash
pytest ai_comment_core/tests/test_general_reply_policy.py ai_comment_core/tests/test_general_reply_prompt.py ai_comment_core/tests/test_gui_quota_accounting.py -q
```

Expected: PASS.

- [ ] **Step 8: Commit policy/prompt task**

Run:

```bash
git add ai_comment_core/config.py ai_comment_core/ai_reply_generator.py ai_comment_core/ai_reply_manager.py ai_comment_core/tests/test_general_reply_policy.py ai_comment_core/tests/test_general_reply_prompt.py
git commit -m "feat(ai-reply): add general reply policy and prompt"
```

---

### Task 3: GUI General Reply Review Flow

**Files:**
- Modify: `linux_do_gui.py`
- Modify: `linux_do_gui_lottery_tab.py`
- Create: `LinuxDo/tests/test_gui_general_reply_mode.py`

**Interfaces:**
- Consumes: `ai_comment_core.ai_reply_storage.save_gui_review_draft(...)`
- Consumes: `ai_comment_core.ai_reply_storage.has_pending_review_draft(...)`
- Consumes: `AIReplyManager.generate_reply_for_content(..., reply_policy="general")`
- Produces: GUI-visible `review` mode.
- Produces: topic metadata `_source_category` carried from selected category into `browse_topic(...)`.

- [ ] **Step 1: Write failing static GUI tests**

Create `LinuxDo/tests/test_gui_general_reply_mode.py`:

```python
from __future__ import annotations

from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _source() -> str:
    root = _repo_root()
    return "\n".join(
        [
            (root / "linux_do_gui.py").read_text(encoding="utf-8"),
            (root / "linux_do_gui_lottery_tab.py").read_text(encoding="utf-8"),
        ]
    )


def test_gui_visible_copy_uses_general_ai_reply():
    src = _source()
    assert "通用AI回复" in src
    assert "开始通用AI" in src
    assert "启用通用AI回复" in src


def test_review_mode_is_available_and_persisted():
    src = _source()
    assert 'runtime_override in {"off", "dry_run", "review", "live"}' in src
    assert 'value="review"' in src
    assert '"mode": "review"' in src or '"review"' in src


def test_gui_filters_out_lottery_topics_for_general_reply():
    src = _source()
    assert "def _filter_topics_for_ai_reply" in src
    assert "excluded_lottery_topic" in src
    assert "_excluded_lottery_keywords" in src
    assert "命中抽奖/福利关键词" in src


def test_gui_review_mode_saves_draft_without_browser_publish():
    src = _source()
    assert "_save_ai_review_draft" in src
    assert "save_gui_review_draft" in src
    review_pos = src.index('ai_mode == "review"')
    live_pos = src.index('ai_mode == "live"')
    do_reply_pos = src.index("s.do_reply(reply_content)")
    assert review_pos < live_pos < do_reply_pos
    review_block = src[review_pos:live_pos]
    assert "s.do_reply(" not in review_block
    assert 'reply_policy="general"' in src


def test_source_category_is_carried_to_topic_metadata():
    src = _source()
    assert "_topic_with_source_category" in src
    assert "_source_category" in src
```

- [ ] **Step 2: Run GUI static tests to verify RED**

Run:

```bash
pytest LinuxDo/tests/test_gui_general_reply_mode.py -q
```

Expected: FAIL because visible copy, review mode, and review draft save wiring do not exist yet.

- [ ] **Step 3: Import review draft facade functions**

Modify the import block in `linux_do_gui.py` where `_list_drafts` is imported:

```python
_list_review_drafts = None
_has_pending_review_draft = None
_save_gui_review_draft = None
```

Inside the `try` importing `ai_comment_core.ai_reply_storage`:

```python
from ai_comment_core.ai_reply_storage import (
    has_pending_review_draft as _has_pending_review_draft,
    list_drafts as _list_drafts,
    list_review_drafts as _list_review_drafts,
    save_gui_review_draft as _save_gui_review_draft,
    verify_schema as _verify_ai_reply_schema,
)
```

- [ ] **Step 4: Accept `review` as an effective mode**

Modify `_effective_ai_reply_mode(...)`:

```python
if runtime_override in {"off", "dry_run", "review", "live"}:
    return runtime_override
```

- [ ] **Step 5: Carry source category on topic objects**

Add helper near `_normalize_topic_url(...)` in `Bot`:

```python
def _topic_with_source_category(s, topic, cat):
    topic_copy = dict(topic or {})
    category_name = str((cat or {}).get("n") or "").strip()
    category_path = str((cat or {}).get("u") or "").strip()
    topic_copy["_source_category"] = category_name or category_path
    topic_copy["_source_category_path"] = category_path
    return topic_copy
```

In `browse_cat(...)`, after `topics = s.get_topics(cat)`:

```python
topics = [s._topic_with_source_category(topic, cat) for topic in topics]
```

Do this before `_browse_cat_new_topics_only(cat, topics)` so monitor mode also carries the category.

- [ ] **Step 6: Invert GUI topic filtering**

Replace `_filter_topics_for_ai_reply(...)` body with general exclusion semantics:

```python
def _filter_topics_for_ai_reply(s, topics):
    """通用 AI 回复开启时，排除抽奖/赠送/福利活动类帖子。"""
    ai_mode = _effective_ai_reply_mode(s.enable_reply, s.ai_mode_override)
    if not s.enable_reply or ai_mode == "off":
        return list(topics or [])

    detector = s._get_lottery_detector()
    if detector is None:
        return list(topics or [])

    kept = []
    excluded = 0
    for topic in topics or []:
        title = (topic.get("title") or "").strip()
        if not title:
            continue
        if detector.is_lottery_post(title):
            excluded += 1
            topic["_excluded_lottery_keywords"] = detector.get_matched_keywords(title)
            continue
        kept.append(dict(topic))

    s.lg(
        f"[通用AI] 标题筛选：候选 {len(topics or [])} 个，"
        f"已屏蔽命中抽奖/福利关键词 {excluded} 个，保留 {len(kept)} 个"
    )
    return kept
```

Update empty-list logs in `browse_cat(...)` and `_browse_cat_new_topics_only(...)`:

```python
s.lg("该板块暂无可用于通用 AI 回复的新帖子（抽奖/福利类已屏蔽）")
```

- [ ] **Step 7: Add review draft save helper**

Add near `_generate_ai_reply_content(...)`:

```python
def _save_ai_review_draft(s, topic, reply_content):
    if _save_gui_review_draft is None:
        s.lg("AI 草稿存储不可用，已跳过保存；不会自动发布")
        return False
    topic_id = s._extract_topic_id(topic)
    normalized_url = s._normalize_topic_url(topic.get("url", ""))
    if _has_pending_review_draft is not None and _has_pending_review_draft(
        topic_id=topic_id if topic_id > 0 else None,
        url=normalized_url,
    ):
        s.lg(f"[review] 已存在待审草稿，跳过重复保存: {topic.get('title', '')}")
        return True
    post_id = _save_gui_review_draft(
        topic_id=topic_id if topic_id > 0 else None,
        url=normalized_url,
        title=str(topic.get("title") or ""),
        source_category=str(topic.get("_source_category") or ""),
        draft=reply_content,
    )
    if post_id is None:
        s.lg("[review] 保存待审草稿失败，已跳过发布")
        return False
    s.lg(f"[review] 已保存待审草稿 post_id={post_id}: {topic.get('title', '')}")
    s._remember_ai_topic(topic, reply_status="review_drafted")
    return True
```

- [ ] **Step 8: Generate with general policy and branch review mode before live**

Modify `_generate_ai_reply_content(...)` call to manager:

```python
manager.generate_reply_for_content(
    topic_content,
    main_author_id=main_author_id,
    count_on_draft=count_on_draft,
    reply_policy="general",
)
```

Modify the AI reply branch in `browse_topic(...)`:

```python
if ai_mode == "review":
    if s._save_ai_review_draft(topic, reply_content):
        s._last_browse_should_retry = False
    else:
        s._last_browse_should_retry = True
elif ai_mode == "live":
    s.ai_reply_manager.record_reply_attempt()
    if s.do_reply(reply_content):
        s.ai_reply_manager.record_reply_success()
        s._remember_ai_topic(topic, reply_status="live_replied")
        s._last_browse_should_retry = False
    else:
        s._last_browse_should_retry = True
else:
    s.lg(
        "[dry_run 预览] AI 评论内容（仅本次日志可见，不进入草稿页）:\n"
        f"{reply_content}"
    )
    s._last_browse_should_retry = False
```

Ensure the `count_on_draft` argument stays:

```python
count_on_draft=(ai_mode != "live")
```

- [ ] **Step 9: Update visible GUI copy and review radio**

Modify `linux_do_gui_lottery_tab.py` visible labels:

```python
s.notebook.add(ai_tab, text="通用AI回复")
...
text=" 通用 AI 回复说明 "
...
intro_text = (
    "用于普通帖子的一般性 AI 回复。\n"
    "会自动屏蔽抽奖/赠送/福利/活动类帖子；可选择预览、待审或直接发布。"
)
...
text="开始通用AI"
...
text=" 通用回复板块 "
...
text="通用 AI 日志"
...
text="启用通用AI回复"
```

Add a review radio button between dry_run and live:

```python
tk.Radiobutton(
    row1,
    text="待审(review)",
    variable=s.ai_reply_mode_var,
    value="review",
    bg="#1a1a2e",
    fg="#eaeaea",
    selectcolor="#16213e",
    activebackground="#1a1a2e",
).pack(side=tk.LEFT, padx=(0, 5))
```

Update `s.ai_reply_mode_var` choices:

```python
{"dry_run", "review", "live"}
```

Update `linux_do_gui.py` tab-routing strings:

```python
if tab_label == "通用AI回复":
    s._start_lottery()
...
messagebox.showinfo("提示", "请切换到“普通浏览”或“通用AI回复”标签页后再启动。")
```

Keep method names such as `_start_lottery` for this task to reduce blast radius; only visible copy changes.

- [ ] **Step 10: Run GUI static tests to verify GREEN**

Run:

```bash
pytest LinuxDo/tests/test_gui_general_reply_mode.py -q
```

Expected: PASS.

- [ ] **Step 11: Commit GUI task**

Run:

```bash
git add linux_do_gui.py linux_do_gui_lottery_tab.py LinuxDo/tests/test_gui_general_reply_mode.py
git commit -m "feat(gui): add general ai reply review mode"
```

---

### Task 4: Draft Tab Category Display And Regression Sweep

**Files:**
- Modify: `linux_do_gui.py`
- Modify: `LinuxDo/tests/test_gui_lottery_monitor_mode.py`
- Modify: `LinuxDo/tests/test_gui_reply_mode.py`
- Create: `LinuxDo/tests/test_gui_review_draft_display.py`

**Interfaces:**
- Consumes: `ai_comment_core.ai_reply_storage.list_review_drafts(...) -> list[ReviewDraftRow]`
- Produces: draft tab rows stored as `(post_id, topic_id, url, source_category, title, draft, decided_at)`.
- Produces: Treeview column `source_category` with heading `版块`.

- [ ] **Step 1: Write failing draft-display static test**

Create `LinuxDo/tests/test_gui_review_draft_display.py`:

```python
from __future__ import annotations

from pathlib import Path


def _gui_source() -> str:
    return (Path(__file__).resolve().parents[2] / "linux_do_gui.py").read_text(encoding="utf-8")


def test_draft_tab_uses_review_drafts_with_source_category():
    src = _gui_source()
    assert "_list_review_drafts" in src
    assert "list_review_drafts" in src
    assert '"source_category"' in src
    assert 'text="版块"' in src
    assert "row.source_category" in src


def test_draft_row_shape_includes_url_and_category():
    src = _gui_source()
    assert "post_id, topic_id, url, source_category, title, draft, decided_at" in src
    assert "s._draft_rows[iid] = (post_id, topic_id, url, source_category, title, draft, decided_at)" in src
```

- [ ] **Step 2: Run draft-display test to verify RED**

Run:

```bash
pytest LinuxDo/tests/test_gui_review_draft_display.py -q
```

Expected: FAIL because the draft tab still uses `list_drafts(...)` and has no `版块` column.

- [ ] **Step 3: Use review draft rows in draft tab**

Modify `_init_draft_tab(...)` Treeview columns:

```python
s._draft_tree = ttk.Treeview(
    tree_frame,
    columns=("source_category", "topic_id", "title", "decided_at"),
    show="headings",
    height=8,
)
s._draft_tree.heading("source_category", text="版块")
s._draft_tree.heading("topic_id", text="Topic")
s._draft_tree.heading("title", text="标题")
s._draft_tree.heading("decided_at", text="生成时间")
s._draft_tree.column("source_category", width=120, anchor="w", stretch=False)
s._draft_tree.column("topic_id", width=80, anchor="w", stretch=False)
s._draft_tree.column("title", width=420, anchor="w")
s._draft_tree.column("decided_at", width=140, anchor="w", stretch=False)
```

Modify `_draft_refresh(...)`:

```python
if _list_review_drafts is None:
    s._draft_status.set("LinuxDo 包不可用")
    return
...
rows = _list_review_drafts(limit=50)
...
for row in rows:
    post_id = row.post_id
    topic_id = row.topic_id
    url = row.url
    source_category = row.source_category
    title = row.title
    draft = row.draft
    decided_at = row.decided_at
    iid = str(post_id)
    s._draft_rows[iid] = (post_id, topic_id, url, source_category, title, draft, decided_at)
    decided_label = (
        datetime.fromtimestamp(decided_at).strftime("%Y-%m-%d %H:%M")
        if decided_at
        else ""
    )
    s._draft_tree.insert(
        "",
        tk.END,
        iid=iid,
        values=(source_category, topic_id or "", title, decided_label),
    )
```

Modify `_on_draft_select(...)`:

```python
_post_id, _topic_id, _url, _source_category, _title, draft, _ts = row
```

Modify `_draft_publish(...)`:

```python
post_id, topic_id, _url, _source_category, _title, draft, _ts = row
```

Modify `_draft_discard(...)`:

```python
post_id, topic_id, _url, _source_category, _title, _draft, _ts = row
```

Modify `_draft_regenerate(...)`:

```python
post_id, topic_id, _url, _source_category, _title, _draft, _ts = row
```

- [ ] **Step 4: Update schema preflight columns**

Modify `_ensure_draft_storage_ready(...)` required columns:

```python
required_columns = [
    "ai_reply_decision",
    "ai_reply_decided_at",
    "ai_reply_draft",
    "ai_reply_source_category",
]
```

- [ ] **Step 5: Update old GUI static tests to new copy**

Modify `LinuxDo/tests/test_gui_lottery_monitor_mode.py` assertions that still require old copy:

```python
def test_general_reply_endless_mode_is_labeled_as_monitor():
    source = _gui_source()
    assert 'text="新帖监控"' in source
    assert 'value="endless"' in source
```

Replace assertions for messages such as `"该板块暂无命中抽奖关键词的待处理帖子"` with:

```python
assert "抽奖/福利类已屏蔽" in source
```

Keep monitor-state assertions that are about runtime behavior and not visible product naming.

Modify `LinuxDo/tests/test_gui_reply_mode.py` parametrized mode list:

```python
@pytest.mark.parametrize("mode", ["off", "dry_run", "review", "live"])
```

Add review assertion:

```python
if mode == "review":
    assert 'mode == "review"' in source
```

- [ ] **Step 6: Run GUI and storage regression subset**

Run:

```bash
pytest LinuxDo/tests/test_gui_general_reply_mode.py LinuxDo/tests/test_gui_review_draft_display.py LinuxDo/tests/test_gui_lottery_monitor_mode.py LinuxDo/tests/test_gui_reply_mode.py ai_comment_core/tests/test_review_draft_storage.py ai_comment_core/tests/test_general_reply_policy.py ai_comment_core/tests/test_general_reply_prompt.py -q
```

Expected: PASS.

- [ ] **Step 7: Run broader AI reply regression subset**

Run:

```bash
pytest ai_comment_core/tests/test_gui_quota_accounting.py ai_comment_core/tests/test_config_mode_matrix.py tests/test_ai_comment_core_config.py tests/test_fetch_failures.py -q
```

Expected: PASS. If `tests/test_ai_comment_core_config.py` does not exist in this checkout, replace it with:

```bash
pytest tests/test_ai_comment_core_config.py -q
```

and record the exact missing-file error in the task notes before running the available tests.

- [ ] **Step 8: Commit draft display and regressions**

Run:

```bash
git add linux_do_gui.py LinuxDo/tests/test_gui_lottery_monitor_mode.py LinuxDo/tests/test_gui_reply_mode.py LinuxDo/tests/test_gui_review_draft_display.py
git commit -m "feat(gui): show category in ai review drafts"
```

---

## Final Verification

- [ ] **Step 1: Run targeted test suite**

Run:

```bash
pytest ai_comment_core/tests/test_review_draft_storage.py ai_comment_core/tests/test_general_reply_policy.py ai_comment_core/tests/test_general_reply_prompt.py ai_comment_core/tests/test_gui_quota_accounting.py LinuxDo/tests/test_gui_general_reply_mode.py LinuxDo/tests/test_gui_review_draft_display.py LinuxDo/tests/test_gui_lottery_monitor_mode.py LinuxDo/tests/test_gui_reply_mode.py -q
```

Expected: PASS.

- [ ] **Step 2: Run migration smoke tests**

Run:

```bash
pytest LinuxDo/tests/test_db_migrate_smoke.py LinuxDo/tests/test_migration_reply_decision.py -q
```

Expected: PASS, or skip only if these tests are explicitly legacy-path incompatible in the current checkout and document the failure output.

- [ ] **Step 3: Run diff checks**

Run:

```bash
git diff --check
```

Expected: no output and exit code 0.

- [ ] **Step 4: Inspect changed files**

Run:

```bash
git status --short
git diff --stat HEAD
```

Expected: only files from this plan plus pre-existing unrelated dirty files. Do not stage or revert unrelated user changes.

## Self-Review

- Spec coverage: Task 1 covers review draft persistence, title/category fields, duplicate detection, and candidate exclusion. Task 2 covers general policy, lottery exclusion semantics, custom templates, default prompt, and policy-aware validation. Task 3 covers GUI mode controls, visible copy, topic filtering, category metadata propagation, review-mode save, and no auto-publish. Task 4 covers draft tab category display and regression updates.
- Placeholder scan: no task contains open-ended implementation markers; every code-writing step names exact files and snippets.
- Type consistency: `ReviewDraftRow` fields are used consistently as `post_id`, `topic_id`, `url`, `source_category`, `title`, `draft`, and `decided_at`; GUI row tuples follow the same order.
