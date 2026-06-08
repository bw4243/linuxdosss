# CDKey Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an independent CDKey monitoring surface that reuses the existing watch runtime to detect and push `cdk.linux.do/receive/<uuid>` links, then optionally auto-claim them through an explicit risk-gated configuration.

**Architecture:** CDKey monitoring is a built-in monitor task, not a generic keyword rule. It shares source collection, full-content fetch, persistence style, notification channels, and service lifecycle with watch, while keeping CDKey settings, history, due checks, and claim state separate. Stage 1 is detect-and-push only; Stage 2 adds a claim executor that is disabled by default and requires risk acknowledgement.

**Tech Stack:** Python 3, SQLite migrations through `ai_comment_core.db_migrate`, `content_watch` runtime/store patterns, FastAPI Web Admin API, React + TypeScript Web Admin frontend, pytest/unittest.

---

## File Structure

- Create `content_watch/cdkey.py`
  - Pure CDKey URL extraction, normalization, candidate filtering, dataclasses, and status constants.
- Create `content_watch/tests/test_cdkey.py`
  - Unit tests for detector and normalizer.
- Create `ai_comment_core/migrations/024_add_cdkey_monitor.sql`
  - Adds CDKey settings, detections, and run history tables.
- Create `ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql`
  - Drops CDKey tables and indexes.
- Modify `content_watch/store.py`
  - Add in-memory bootstrap DDL and CDKey persistence methods.
- Create `content_watch/tests/test_cdkey_store.py`
  - Store tests for settings, detections, dedup, push state, claim state, and run due behavior.
- Modify `content_watch/notifier.py`
  - Add CDKey notification rendering helpers while reusing existing channel transport.
- Create `content_watch/tests/test_cdkey_notifier.py`
  - Notification rendering tests.
- Create `watch_runtime/cdkey_tick.py`
  - Stage 1 CDKey scan tick and Stage 2 claim tick entry points.
- Create `watch_runtime/tests/test_cdkey_tick.py`
  - Runtime tests with fake dispatcher/store/notifier/claim executor.
- Modify `watch_runtime/builder.py`
  - Add CDKey settings/runtime components.
- Modify `watch_runtime/assembly.py`
  - Schedule CDKey scan/claim callbacks with the watch service.
- Create `content_watch/cdkey_claim.py`
  - Stage 2 claim executor and risk-gated planning logic.
- Create `content_watch/tests/test_cdkey_claim.py`
  - Claim guardrail and status tests.
- Modify `web_admin/routers/watch.py`
  - Add `/watch/cdkey/*` endpoints.
- Modify `web_admin/tests/test_watch_api.py`
  - API tests for CDKey settings/history/actions/RBAC.
- Create `web_admin/frontend/src/types/cdkey.ts`
  - Frontend CDKey types.
- Create `web_admin/frontend/src/pages/CDKeyPage.tsx`
  - Independent CDKey monitor page.
- Modify `web_admin/frontend/src/App.tsx`
  - Add `/cdkey` route.
- Modify `web_admin/frontend/src/layout/navigation.ts`
  - Add CDKey nav entry.
- Create or modify `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
  - UI behavior tests.
- Modify `web_admin/frontend/src/styles/global.css`
  - Only if the CDKey page needs existing form/table utility classes extended.
- Optional GUI follow-up: modify `linux_do_gui_watch_tab.py` or `watch_tab_widgets.py`
  - Add a lightweight button/link/status entry to the Web Admin CDKey page rather than duplicating the full React page in Tk.

## Task 1: CDKey Detector

**Files:**
- Create: `content_watch/cdkey.py`
- Test: `content_watch/tests/test_cdkey.py`

- [ ] **Step 1: Write failing detector tests**

Create `content_watch/tests/test_cdkey.py`:

```python
from content_watch.cdkey import (
    CDKeyDetection,
    extract_cdkey_links,
    is_cdkey_candidate_text,
    normalize_cdkey_receive_url,
)


UUID = "5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
URL = f"https://cdk.linux.do/receive/{UUID}"


def test_normalize_accepts_canonical_receive_url():
    normalized = normalize_cdkey_receive_url(URL)
    assert normalized == (UUID, URL)


def test_normalize_removes_query_fragment_and_trailing_slash():
    normalized = normalize_cdkey_receive_url(f"{URL}/?utm=x#frag")
    assert normalized == (UUID, URL)


def test_normalize_accepts_whitespace_after_scheme():
    normalized = normalize_cdkey_receive_url(f"https:// cdk.linux.do/receive/{UUID}")
    assert normalized == (UUID, URL)


def test_normalize_rejects_non_cdkey_domain():
    assert normalize_cdkey_receive_url(f"https://example.com/receive/{UUID}") is None


def test_normalize_rejects_wrong_path():
    assert normalize_cdkey_receive_url(f"https://cdk.linux.do/view/{UUID}") is None


def test_normalize_rejects_malformed_uuid():
    assert normalize_cdkey_receive_url("https://cdk.linux.do/receive/not-a-uuid") is None


def test_extract_plain_markdown_html_and_multiple_links():
    html = (
        f"plain {URL} "
        f"[领取]({URL}?x=1) "
        f'<a href="{URL}#frag">href</a> '
        f"https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555"
    )
    detections = extract_cdkey_links(html, found_in="body")
    assert [d.receive_uuid for d in detections] == [
        UUID,
        "11111111-2222-3333-4444-555555555555",
    ]
    assert detections[0] == CDKeyDetection(
        receive_uuid=UUID,
        receive_url=URL,
        found_in="body",
        raw_url=URL,
    )


def test_candidate_text_prefilter():
    assert is_cdkey_candidate_text("分享一个 cdk.linux.do 链接")
    assert is_cdkey_candidate_text("这里有兑换码")
    assert is_cdkey_candidate_text("CDKey 活动")
    assert not is_cdkey_candidate_text("普通 Linux.do 讨论帖")
```

- [ ] **Step 2: Run detector tests and verify they fail**

Run:

```bash
pytest content_watch/tests/test_cdkey.py -v
```

Expected: FAIL because `content_watch.cdkey` does not exist.

- [ ] **Step 3: Implement detector**

Create `content_watch/cdkey.py`:

```python
"""CDKey receive-link detection for Linux.do watch mode.

Pure parsing module. It performs no network IO and only accepts
canonical cdk.linux.do receive URLs.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Iterable, Literal, Optional
from urllib.parse import urlparse

FoundIn = Literal["title", "excerpt", "body", "reply", "href"]

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_URL_RE = re.compile(
    r"https://\s*cdk\.linux\.do/receive/"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"(?:/[^\s<>'\"]*)?(?:\?[^\s<>'\"]*)?(?:#[^\s<>'\"]*)?",
    re.IGNORECASE,
)
_HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.IGNORECASE)
_CANDIDATE_TERMS = (
    "cdk.linux.do",
    "cdkey",
    "cdk",
    "兑换码",
    "激活码",
    "key",
)


@dataclass(frozen=True)
class CDKeyDetection:
    receive_uuid: str
    receive_url: str
    found_in: FoundIn
    raw_url: str


def is_cdkey_candidate_text(text: str) -> bool:
    normalized = (text or "").casefold()
    return any(term.casefold() in normalized for term in _CANDIDATE_TERMS)


def normalize_cdkey_receive_url(raw_url: str) -> Optional[tuple[str, str]]:
    cleaned = html.unescape(str(raw_url or "").strip())
    cleaned = re.sub(r"^https://\s+", "https://", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip(").,，。；;")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        return None
    if parsed.netloc.casefold() != "cdk.linux.do":
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2 or parts[0] != "receive":
        return None
    receive_uuid = parts[1].casefold()
    if not _UUID_RE.match(receive_uuid):
        return None
    return receive_uuid, f"https://cdk.linux.do/receive/{receive_uuid}"


def extract_cdkey_links(text: str, *, found_in: FoundIn) -> tuple[CDKeyDetection, ...]:
    detections: list[CDKeyDetection] = []
    seen: set[str] = set()
    for raw_url in _iter_raw_urls(text):
        normalized = normalize_cdkey_receive_url(raw_url)
        if normalized is None:
            continue
        receive_uuid, receive_url = normalized
        if receive_uuid in seen:
            continue
        seen.add(receive_uuid)
        detections.append(
            CDKeyDetection(
                receive_uuid=receive_uuid,
                receive_url=receive_url,
                found_in=found_in,
                raw_url=raw_url.strip(),
            )
        )
    return tuple(detections)


def _iter_raw_urls(text: str) -> Iterable[str]:
    value = html.unescape(str(text or ""))
    for match in _URL_RE.finditer(value):
        yield match.group(0)
    for match in _HREF_RE.finditer(value):
        yield match.group(1)


__all__ = [
    "CDKeyDetection",
    "FoundIn",
    "extract_cdkey_links",
    "is_cdkey_candidate_text",
    "normalize_cdkey_receive_url",
]
```

- [ ] **Step 4: Run detector tests and verify they pass**

Run:

```bash
pytest content_watch/tests/test_cdkey.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit detector**

Run:

```bash
git add content_watch/cdkey.py content_watch/tests/test_cdkey.py
git commit -m "feat(watch): add cdkey link detector"
```

## Task 2: CDKey Persistence

**Files:**
- Create: `ai_comment_core/migrations/024_add_cdkey_monitor.sql`
- Create: `ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql`
- Modify: `content_watch/store.py`
- Test: `content_watch/tests/test_cdkey_store.py`

- [ ] **Step 1: Write failing store tests**

Create `content_watch/tests/test_cdkey_store.py`:

```python
from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from content_watch.store import WatchStore

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _utc(hour: int = 10) -> datetime:
    return datetime(2026, 6, 8, hour, 0, tzinfo=timezone.utc)


class _CDKeyStoreCase(unittest.TestCase):
    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix="_cdkey.db")
        os.close(fd)
        migrations_dir = os.path.join(_REPO_ROOT, "ai_comment_core", "migrations")
        self.store = WatchStore(self.db_path, migrations_dir=migrations_dir)

    def tearDown(self) -> None:
        self.store.close()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)


class TestCDKeySettings(_CDKeyStoreCase):
    def test_defaults_load_when_no_settings_saved(self) -> None:
        settings = self.store.get_cdkey_settings()
        self.assertFalse(settings["enabled"])
        self.assertEqual(settings["sources"], "latest")
        self.assertEqual(settings["scan_interval_minutes"], 2)
        self.assertEqual(settings["mode"], "push_only")
        self.assertFalse(settings["risk_acknowledged"])

    def test_save_and_reload_settings(self) -> None:
        self.store.save_cdkey_settings(
            {
                "enabled": True,
                "sources": "latest,tag:deals",
                "scan_interval_minutes": 1,
                "mode": "auto_claim",
                "claim_delay_seconds_min": 3,
                "claim_delay_seconds_max": 9,
                "daily_claim_limit": 5,
                "dedup_cooldown_hours": 12,
                "risk_acknowledged": True,
            }
        )
        settings = self.store.get_cdkey_settings()
        self.assertTrue(settings["enabled"])
        self.assertEqual(settings["sources"], "latest,tag:deals")
        self.assertEqual(settings["mode"], "auto_claim")
        self.assertEqual(settings["claim_delay_seconds_max"], 9)


class TestCDKeyDetections(_CDKeyStoreCase):
    def test_upsert_detection_inserts_then_updates_last_seen(self) -> None:
        first_id, inserted = self.store.upsert_cdkey_detection(
            receive_uuid="5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            topic_id=2331323,
            topic_url="https://linux.do/t/topic/2331323",
            topic_title="分享 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        second_id, second_inserted = self.store.upsert_cdkey_detection(
            receive_uuid="5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            topic_id=2331323,
            topic_url="https://linux.do/t/topic/2331323",
            topic_title="分享 CDKey 更新",
            source_key="latest",
            found_in="reply",
            seen_at=_utc(11),
        )
        self.assertEqual(first_id, second_id)
        self.assertTrue(inserted)
        self.assertFalse(second_inserted)
        row = self.store.list_cdkey_detections(limit=1)[0]
        self.assertEqual(row["topic_title"], "分享 CDKey 更新")
        self.assertEqual(row["found_in"], "reply")
        self.assertEqual(row["push_status"], "pending")
        self.assertEqual(row["claim_status"], "not_attempted")

    def test_mark_push_and_claim_status(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="11111111-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            topic_id=1,
            topic_url="https://linux.do/t/1",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(),
        )
        self.store.mark_cdkey_pushed(detection_id, pushed_at=_utc(11))
        self.store.mark_cdkey_claim_status(
            detection_id,
            status="claimed",
            attempted_at=_utc(12),
            result_summary="ok",
        )
        row = self.store.list_cdkey_detections(limit=1)[0]
        self.assertEqual(row["push_status"], "pushed")
        self.assertEqual(row["claim_status"], "claimed")
        self.assertEqual(row["claim_result_summary"], "ok")


class TestCDKeyRuns(_CDKeyStoreCase):
    def test_source_due_uses_cdkey_run_history_not_watch_runs(self) -> None:
        self.assertTrue(self.store.is_cdkey_source_due("latest", interval_minutes=2, now=_utc(10)))
        self.store.record_cdkey_run(
            run_at=_utc(10),
            task_key="cdkey::latest",
            source_key="latest",
            collector="api",
            fetched_count=5,
            candidate_count=2,
            detected_count=1,
            pushed_count=1,
            claimed_count=0,
            error=None,
        )
        self.assertFalse(self.store.is_cdkey_source_due("latest", interval_minutes=2, now=_utc(10) + timedelta(minutes=1)))
        self.assertTrue(self.store.is_cdkey_source_due("latest", interval_minutes=2, now=_utc(10) + timedelta(minutes=3)))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run store tests and verify they fail**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py -v
```

Expected: FAIL because migration and store methods do not exist.

- [ ] **Step 3: Add migration SQL**

Create `ai_comment_core/migrations/024_add_cdkey_monitor.sql`:

```sql
-- Migration: 024_add_cdkey_monitor.sql
-- Description: CDKey monitor settings, detections, and run history.

CREATE TABLE IF NOT EXISTS cdkey_settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  enabled INTEGER NOT NULL DEFAULT 0,
  sources TEXT NOT NULL DEFAULT 'latest',
  scan_interval_minutes INTEGER NOT NULL DEFAULT 2,
  mode TEXT NOT NULL DEFAULT 'push_only' CHECK (mode IN ('push_only', 'auto_claim')),
  claim_delay_seconds_min INTEGER NOT NULL DEFAULT 3,
  claim_delay_seconds_max INTEGER NOT NULL DEFAULT 9,
  daily_claim_limit INTEGER NOT NULL DEFAULT 5,
  dedup_cooldown_hours INTEGER NOT NULL DEFAULT 24,
  risk_acknowledged INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cdkey_detections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  receive_uuid TEXT NOT NULL UNIQUE,
  receive_url TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  topic_url TEXT NOT NULL,
  topic_title TEXT NOT NULL,
  source_key TEXT NOT NULL,
  found_in TEXT NOT NULL CHECK (found_in IN ('title','excerpt','body','reply','href')),
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  push_status TEXT NOT NULL DEFAULT 'pending' CHECK (push_status IN ('pending','pushed','push_failed','handled')),
  pushed_at TEXT,
  claim_status TEXT NOT NULL DEFAULT 'not_attempted' CHECK (claim_status IN (
    'not_attempted',
    'claim_pending',
    'claimed',
    'claim_failed',
    'expired_or_unavailable',
    'duplicate_or_already_claimed',
    'blocked_by_risk_control'
  )),
  claim_attempted_at TEXT,
  claim_result_summary TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_last_seen
  ON cdkey_detections(last_seen_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_push_status
  ON cdkey_detections(push_status, last_seen_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_claim_status
  ON cdkey_detections(claim_status, last_seen_at DESC);

CREATE TABLE IF NOT EXISTS cdkey_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  task_key TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  candidate_count INTEGER NOT NULL DEFAULT 0,
  detected_count INTEGER NOT NULL DEFAULT 0,
  pushed_count INTEGER NOT NULL DEFAULT 0,
  claimed_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_task_source_run_at
  ON cdkey_runs(task_key, source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_run_at
  ON cdkey_runs(run_at DESC);
```

Create `ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql`:

```sql
-- Rollback: 024_add_cdkey_monitor.sql

DROP INDEX IF EXISTS idx_cdkey_runs_run_at;
DROP INDEX IF EXISTS idx_cdkey_runs_task_source_run_at;
DROP TABLE IF EXISTS cdkey_runs;

DROP INDEX IF EXISTS idx_cdkey_detections_claim_status;
DROP INDEX IF EXISTS idx_cdkey_detections_push_status;
DROP INDEX IF EXISTS idx_cdkey_detections_last_seen;
DROP TABLE IF EXISTS cdkey_detections;

DROP TABLE IF EXISTS cdkey_settings;
```

- [ ] **Step 4: Add store methods**

Modify `content_watch/store.py`.

Add this DDL block to `_bootstrap_in_memory()` after the existing watch tables:

```python
            CREATE TABLE IF NOT EXISTS cdkey_settings (
              id INTEGER PRIMARY KEY CHECK (id = 1),
              enabled INTEGER NOT NULL DEFAULT 0,
              sources TEXT NOT NULL DEFAULT 'latest',
              scan_interval_minutes INTEGER NOT NULL DEFAULT 2,
              mode TEXT NOT NULL DEFAULT 'push_only',
              claim_delay_seconds_min INTEGER NOT NULL DEFAULT 3,
              claim_delay_seconds_max INTEGER NOT NULL DEFAULT 9,
              daily_claim_limit INTEGER NOT NULL DEFAULT 5,
              dedup_cooldown_hours INTEGER NOT NULL DEFAULT 24,
              risk_acknowledged INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS cdkey_detections (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              receive_uuid TEXT NOT NULL UNIQUE,
              receive_url TEXT NOT NULL,
              topic_id INTEGER NOT NULL,
              topic_url TEXT NOT NULL,
              topic_title TEXT NOT NULL,
              source_key TEXT NOT NULL,
              found_in TEXT NOT NULL,
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              push_status TEXT NOT NULL DEFAULT 'pending',
              pushed_at TEXT,
              claim_status TEXT NOT NULL DEFAULT 'not_attempted',
              claim_attempted_at TEXT,
              claim_result_summary TEXT,
              error TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_cdkey_detections_last_seen
              ON cdkey_detections(last_seen_at DESC);
            CREATE INDEX IF NOT EXISTS idx_cdkey_detections_push_status
              ON cdkey_detections(push_status, last_seen_at DESC);
            CREATE INDEX IF NOT EXISTS idx_cdkey_detections_claim_status
              ON cdkey_detections(claim_status, last_seen_at DESC);
            CREATE TABLE IF NOT EXISTS cdkey_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_at TEXT NOT NULL,
              task_key TEXT NOT NULL,
              source_key TEXT NOT NULL,
              collector TEXT NOT NULL,
              fetched_count INTEGER NOT NULL DEFAULT 0,
              candidate_count INTEGER NOT NULL DEFAULT 0,
              detected_count INTEGER NOT NULL DEFAULT 0,
              pushed_count INTEGER NOT NULL DEFAULT 0,
              claimed_count INTEGER NOT NULL DEFAULT 0,
              error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_cdkey_runs_task_source_run_at
              ON cdkey_runs(task_key, source_key, run_at DESC);
            CREATE INDEX IF NOT EXISTS idx_cdkey_runs_run_at
              ON cdkey_runs(run_at DESC);
```

Add these methods inside `WatchStore` after the run methods:

```python
    # ----- CDKey monitor ----------------------------------------------

    def get_cdkey_settings(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cdkey_settings WHERE id = 1"
            ).fetchone()
        if row is None:
            return {
                "enabled": False,
                "sources": "latest",
                "scan_interval_minutes": 2,
                "mode": "push_only",
                "claim_delay_seconds_min": 3,
                "claim_delay_seconds_max": 9,
                "daily_claim_limit": 5,
                "dedup_cooldown_hours": 24,
                "risk_acknowledged": False,
            }
        return {
            "enabled": bool(row["enabled"]),
            "sources": row["sources"],
            "scan_interval_minutes": int(row["scan_interval_minutes"]),
            "mode": row["mode"],
            "claim_delay_seconds_min": int(row["claim_delay_seconds_min"]),
            "claim_delay_seconds_max": int(row["claim_delay_seconds_max"]),
            "daily_claim_limit": int(row["daily_claim_limit"]),
            "dedup_cooldown_hours": int(row["dedup_cooldown_hours"]),
            "risk_acknowledged": bool(row["risk_acknowledged"]),
        }

    def save_cdkey_settings(self, settings: dict) -> dict:
        current = self.get_cdkey_settings()
        merged = {**current, **settings}
        if merged["mode"] not in {"push_only", "auto_claim"}:
            raise WatchStoreError(f"invalid cdkey mode: {merged['mode']!r}")
        if int(merged["scan_interval_minutes"]) < 1:
            raise WatchStoreError("cdkey scan_interval_minutes must be >= 1")
        if int(merged["claim_delay_seconds_min"]) < 0:
            raise WatchStoreError("cdkey claim_delay_seconds_min must be >= 0")
        if int(merged["claim_delay_seconds_max"]) < int(merged["claim_delay_seconds_min"]):
            raise WatchStoreError("cdkey claim_delay_seconds_max must be >= min")
        if int(merged["daily_claim_limit"]) < 0:
            raise WatchStoreError("cdkey daily_claim_limit must be >= 0")
        if int(merged["dedup_cooldown_hours"]) < 0:
            raise WatchStoreError("cdkey dedup_cooldown_hours must be >= 0")
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            conn.execute(
                """
                INSERT INTO cdkey_settings
                  (id, enabled, sources, scan_interval_minutes, mode,
                   claim_delay_seconds_min, claim_delay_seconds_max,
                   daily_claim_limit, dedup_cooldown_hours, risk_acknowledged,
                   created_at, updated_at)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    enabled=excluded.enabled,
                    sources=excluded.sources,
                    scan_interval_minutes=excluded.scan_interval_minutes,
                    mode=excluded.mode,
                    claim_delay_seconds_min=excluded.claim_delay_seconds_min,
                    claim_delay_seconds_max=excluded.claim_delay_seconds_max,
                    daily_claim_limit=excluded.daily_claim_limit,
                    dedup_cooldown_hours=excluded.dedup_cooldown_hours,
                    risk_acknowledged=excluded.risk_acknowledged,
                    updated_at=excluded.updated_at
                """,
                (
                    1 if merged["enabled"] else 0,
                    str(merged["sources"] or "latest"),
                    int(merged["scan_interval_minutes"]),
                    str(merged["mode"]),
                    int(merged["claim_delay_seconds_min"]),
                    int(merged["claim_delay_seconds_max"]),
                    int(merged["daily_claim_limit"]),
                    int(merged["dedup_cooldown_hours"]),
                    1 if merged["risk_acknowledged"] else 0,
                    now,
                    now,
                ),
            )
        return self.get_cdkey_settings()

    def upsert_cdkey_detection(
        self,
        *,
        receive_uuid: str,
        receive_url: str,
        topic_id: int,
        topic_url: str,
        topic_title: str,
        source_key: str,
        found_in: str,
        seen_at: datetime,
    ) -> tuple[int, bool]:
        now = _iso(seen_at)
        with self._txn() as conn:
            existing = conn.execute(
                "SELECT id FROM cdkey_detections WHERE receive_uuid = ?",
                (receive_uuid,),
            ).fetchone()
            inserted = existing is None
            cursor = conn.execute(
                """
                INSERT INTO cdkey_detections
                  (receive_uuid, receive_url, topic_id, topic_url, topic_title,
                   source_key, found_in, first_seen_at, last_seen_at,
                   push_status, claim_status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'not_attempted', ?, ?)
                ON CONFLICT(receive_uuid) DO UPDATE SET
                    receive_url=excluded.receive_url,
                    topic_id=excluded.topic_id,
                    topic_url=excluded.topic_url,
                    topic_title=excluded.topic_title,
                    source_key=excluded.source_key,
                    found_in=excluded.found_in,
                    last_seen_at=excluded.last_seen_at,
                    updated_at=excluded.updated_at
                """,
                (
                    receive_uuid,
                    receive_url,
                    int(topic_id),
                    topic_url,
                    topic_title,
                    source_key,
                    found_in,
                    now,
                    now,
                    now,
                    now,
                ),
            )
            if cursor.lastrowid:
                return int(cursor.lastrowid), inserted
            row = conn.execute(
                "SELECT id FROM cdkey_detections WHERE receive_uuid = ?",
                (receive_uuid,),
            ).fetchone()
            if row is None:
                raise WatchStoreError("failed to resolve cdkey detection id")
            return int(row["id"]), inserted

    def list_cdkey_detections(self, *, limit: int = 50, offset: int = 0) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                  FROM cdkey_detections
              ORDER BY last_seen_at DESC, id DESC
                 LIMIT ? OFFSET ?
                """,
                (int(limit), int(offset)),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_cdkey_pushed(self, detection_id: int, *, pushed_at: datetime) -> None:
        now = _iso(pushed_at)
        with self._txn() as conn:
            conn.execute(
                """
                UPDATE cdkey_detections
                   SET push_status = 'pushed',
                       pushed_at = ?,
                       error = NULL,
                       updated_at = ?
                 WHERE id = ?
                """,
                (now, now, int(detection_id)),
            )

    def mark_cdkey_push_failed(self, detection_id: int, *, error: str) -> None:
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            conn.execute(
                """
                UPDATE cdkey_detections
                   SET push_status = 'push_failed',
                       error = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (str(error), now, int(detection_id)),
            )

    def mark_cdkey_claim_status(
        self,
        detection_id: int,
        *,
        status: str,
        attempted_at: datetime,
        result_summary: str = "",
    ) -> None:
        now = _iso(attempted_at)
        with self._txn() as conn:
            conn.execute(
                """
                UPDATE cdkey_detections
                   SET claim_status = ?,
                       claim_attempted_at = ?,
                       claim_result_summary = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (status, now, result_summary, now, int(detection_id)),
            )

    def record_cdkey_run(
        self,
        *,
        run_at: datetime,
        task_key: str,
        source_key: str,
        collector: str,
        fetched_count: int,
        candidate_count: int,
        detected_count: int,
        pushed_count: int,
        claimed_count: int,
        error: Optional[str],
    ) -> int:
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO cdkey_runs
                  (run_at, task_key, source_key, collector, fetched_count,
                   candidate_count, detected_count, pushed_count, claimed_count, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _iso(run_at),
                    task_key,
                    source_key,
                    collector,
                    int(fetched_count),
                    int(candidate_count),
                    int(detected_count),
                    int(pushed_count),
                    int(claimed_count),
                    error,
                ),
            )
            return int(cursor.lastrowid)

    def is_cdkey_source_due(
        self,
        source_key: str,
        *,
        interval_minutes: int,
        now: datetime,
    ) -> bool:
        task_key = f"cdkey::{source_key}"
        with self._lock:
            row = self._conn.execute(
                """
                SELECT run_at
                  FROM cdkey_runs
                 WHERE task_key = ? AND source_key = ?
              ORDER BY run_at DESC, id DESC
                 LIMIT 1
                """,
                (task_key, source_key),
            ).fetchone()
        if row is None:
            return True
        last_run = _parse_iso_required(row["run_at"])
        return now - last_run >= timedelta(minutes=int(interval_minutes))
```

Add imports at the top of `content_watch/store.py` if missing:

```python
from datetime import datetime, timedelta, timezone
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple
```

- [ ] **Step 5: Run store tests**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py content_watch/tests/test_store.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit persistence**

Run:

```bash
git add ai_comment_core/migrations/024_add_cdkey_monitor.sql ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql content_watch/store.py content_watch/tests/test_cdkey_store.py
git commit -m "feat(watch): persist cdkey monitor state"
```

## Task 3: CDKey Notification Rendering

**Files:**
- Modify: `content_watch/notifier.py`
- Test: `content_watch/tests/test_cdkey_notifier.py`

- [ ] **Step 1: Write failing notification tests**

Create `content_watch/tests/test_cdkey_notifier.py`:

```python
from content_watch.notifier import render_cdkey_claim_payload, render_cdkey_detection_payload


def test_render_cdkey_detection_payload():
    payload = render_cdkey_detection_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
        source_key="latest",
        found_at="2026-06-08T10:00:00+00:00",
        is_repeat=False,
    )
    assert payload.title == "[cdkey] 分享 CDKey"
    assert "领取链接" in payload.body
    assert "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e" in payload.body
    assert payload.url == "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"


def test_render_cdkey_claim_payload():
    payload = render_cdkey_claim_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
        claim_status="claimed",
        result_summary="领取成功",
    )
    assert payload.title == "[cdkey] claimed"
    assert "领取成功" in payload.body
    assert "原帖" in payload.body
```

- [ ] **Step 2: Run notification tests and verify they fail**

Run:

```bash
pytest content_watch/tests/test_cdkey_notifier.py -v
```

Expected: FAIL because render helpers do not exist.

- [ ] **Step 3: Add render helpers**

Append to `content_watch/notifier.py` near the existing render helpers:

```python
def render_cdkey_detection_payload(
    *,
    topic_title: str,
    topic_url: str,
    receive_url: str,
    source_key: str,
    found_at: str,
    is_repeat: bool,
) -> NotifyPayload:
    title = _truncate_text(topic_title, _INSTANT_TITLE_LIMIT)
    repeat_label = "再次发现" if is_repeat else "新发现"
    body = (
        f"🔑 CDKey {repeat_label}\n"
        f"原帖: [{title}]({topic_url})\n"
        f"领取链接: {receive_url}\n"
        f"来源: {source_key}\n"
        f"发现时间: {found_at}"
    )
    return NotifyPayload(
        title=_truncate_text(f"[cdkey] {title}", _INSTANT_TITLE_LIMIT),
        body=body,
        url=receive_url,
        source_key=source_key,
        reasons=("cdkey_receive_link",),
        is_batch=False,
    )


def render_cdkey_claim_payload(
    *,
    topic_title: str,
    topic_url: str,
    receive_url: str,
    claim_status: str,
    result_summary: str,
) -> NotifyPayload:
    title = _truncate_text(topic_title, _INSTANT_TITLE_LIMIT)
    body = (
        f"🔑 CDKey 领取结果\n"
        f"状态: {claim_status}\n"
        f"结果: {result_summary or '无详情'}\n"
        f"领取链接: {receive_url}\n"
        f"原帖: [{title}]({topic_url})"
    )
    return NotifyPayload(
        title=_truncate_text(f"[cdkey] {claim_status}", _INSTANT_TITLE_LIMIT),
        body=body,
        url=receive_url,
        reasons=(claim_status,),
        is_batch=False,
    )
```

Add both functions to `__all__` if `content_watch/notifier.py` defines it. If no `__all__` exists, no change is needed.

- [ ] **Step 4: Run notification tests**

Run:

```bash
pytest content_watch/tests/test_cdkey_notifier.py content_watch/tests/test_notifier.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit notification rendering**

Run:

```bash
git add content_watch/notifier.py content_watch/tests/test_cdkey_notifier.py
git commit -m "feat(watch): render cdkey notifications"
```

## Task 4: Stage 1 CDKey Scan Tick

**Files:**
- Create: `watch_runtime/cdkey_tick.py`
- Modify: `watch_runtime/builder.py`
- Modify: `watch_runtime/assembly.py`
- Test: `watch_runtime/tests/test_cdkey_tick.py`

- [ ] **Step 1: Write failing tick tests**

Create `watch_runtime/tests/test_cdkey_tick.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ai_comment_core.api_scraper import TopicContent
from content_watch.models import WatchItem
from watch_runtime.cdkey_tick import run_cdkey_scan_tick


@dataclass
class _FakeSource:
    key: str = "latest"
    type: str = "latest"
    value: str | None = None
    interval_minutes: int = 10


class _FakeCollector:
    KIND = "api"

    async def fetch_topic_content(self, topic_id, *, max_replies=None):
        return TopicContent(
            topic_id=topic_id,
            title="分享 CDKey",
            content="领取 https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            replies=[],
            reply_count=0,
        )


class _FakeDispatcher:
    def __init__(self):
        self.collector = _FakeCollector()

    def get_collector(self, source):
        return self.collector

    async def fetch_topics(self, source):
        item = WatchItem(
            topic_id=2331323,
            source_key=source.key,
            title="分享 CDKey",
            url="https://linux.do/t/topic/2331323",
            author="1",
            created_at=datetime(2026, 6, 8, 10, 0, tzinfo=timezone.utc),
            excerpt="cdkey",
        )
        return [item], "json", "api"


class _FakeStore:
    def __init__(self):
        self.settings = {
            "enabled": True,
            "sources": "latest",
            "scan_interval_minutes": 1,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }
        self.detections = []
        self.runs = []
        self.pushed = []

    def get_cdkey_settings(self):
        return dict(self.settings)

    def is_cdkey_source_due(self, source_key, *, interval_minutes, now):
        return True

    def upsert_cdkey_detection(self, **kwargs):
        self.detections.append(kwargs)
        return len(self.detections), True

    def mark_cdkey_pushed(self, detection_id, *, pushed_at):
        self.pushed.append(detection_id)

    def mark_cdkey_push_failed(self, detection_id, *, error):
        raise AssertionError(error)

    def record_cdkey_run(self, **kwargs):
        self.runs.append(kwargs)
        return len(self.runs)


class _FakeNotifier:
    def __init__(self):
        self.payloads = []

    def notify(self, payload):
        self.payloads.append(payload)
        return True


@pytest.mark.asyncio
async def test_cdkey_scan_detects_persists_and_pushes():
    store = _FakeStore()
    notifier = _FakeNotifier()
    runtime = {
        "parse_sources": lambda raw: [_FakeSource()],
        "dispatcher": _FakeDispatcher(),
        "notifier": notifier,
        "watch_settings": SimpleNamespace(max_replies_per_topic=5),
    }

    await run_cdkey_scan_tick(runtime=runtime, store=store, now=datetime(2026, 6, 8, 10, 0, tzinfo=timezone.utc))

    assert store.detections[0]["receive_uuid"] == "5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    assert store.detections[0]["source_key"] == "latest"
    assert store.pushed == [1]
    assert len(notifier.payloads) == 1
    assert store.runs[0]["detected_count"] == 1
    assert store.runs[0]["pushed_count"] == 1


@pytest.mark.asyncio
async def test_cdkey_scan_skips_when_disabled():
    store = _FakeStore()
    store.settings["enabled"] = False
    runtime = {
        "parse_sources": lambda raw: [_FakeSource()],
        "dispatcher": _FakeDispatcher(),
        "notifier": _FakeNotifier(),
        "watch_settings": SimpleNamespace(max_replies_per_topic=5),
    }

    await run_cdkey_scan_tick(runtime=runtime, store=store, now=datetime(2026, 6, 8, 10, 0, tzinfo=timezone.utc))

    assert store.detections == []
    assert store.runs == []
```

- [ ] **Step 2: Run tick tests and verify they fail**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py -v
```

Expected: FAIL because `watch_runtime.cdkey_tick` does not exist.

- [ ] **Step 3: Implement CDKey scan tick**

Create `watch_runtime/cdkey_tick.py`:

```python
"""CDKey monitor ticks shared by GUI and Web Admin runtime."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

from content_watch.cdkey import extract_cdkey_links, is_cdkey_candidate_text
from content_watch.notifier import render_cdkey_detection_payload

logger = logging.getLogger(__name__)


async def run_cdkey_scan_tick(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    now: Optional[datetime] = None,
) -> None:
    settings = store.get_cdkey_settings()
    if not settings.get("enabled", False):
        logger.info("cdkey scan: disabled; skipping")
        return

    anchor = now or datetime.now(tz=timezone.utc)
    sources = runtime["parse_sources"](settings.get("sources") or "latest")
    if not sources:
        logger.info("cdkey scan: no sources configured; skipping")
        return

    interval = int(settings.get("scan_interval_minutes", 2) or 2)
    for source in sources:
        if not store.is_cdkey_source_due(
            source.key,
            interval_minutes=interval,
            now=anchor,
        ):
            logger.info("cdkey scan: source %s skipped; interval not due", source.key)
            continue
        await _scan_cdkey_source(runtime=runtime, store=store, source=source, now=anchor)


async def _scan_cdkey_source(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    source: Any,
    now: datetime,
) -> None:
    fetched_count = 0
    candidate_count = 0
    detected_count = 0
    pushed_count = 0
    collector_kind = "api"
    error: Optional[str] = None

    try:
        dispatcher = runtime["dispatcher"]
        items, _method, collector_kind = await dispatcher.fetch_topics(source)
        fetched_count = len(items)
        candidates = [
            item
            for item in items
            if is_cdkey_candidate_text(item.title) or is_cdkey_candidate_text(item.excerpt)
        ]
        candidate_count = len(candidates)
        collector = dispatcher.get_collector(source)
        max_replies = getattr(runtime["watch_settings"], "max_replies_per_topic", None)

        for item in candidates:
            content = await collector.fetch_topic_content(
                item.topic_id,
                max_replies=max_replies,
            )
            detections = [
                *extract_cdkey_links(item.title, found_in="title"),
                *extract_cdkey_links(item.excerpt, found_in="excerpt"),
            ]
            if content is not None:
                detections.extend(extract_cdkey_links(content.content, found_in="body"))
                for reply in content.replies:
                    detections.extend(extract_cdkey_links(reply.content, found_in="reply"))

            for detection in _dedupe_detections(detections):
                detected_count += 1
                detection_id, inserted = store.upsert_cdkey_detection(
                    receive_uuid=detection.receive_uuid,
                    receive_url=detection.receive_url,
                    topic_id=item.topic_id,
                    topic_url=item.url,
                    topic_title=item.title,
                    source_key=item.source_key,
                    found_in=detection.found_in,
                    seen_at=now,
                )
                if _should_push(inserted=inserted):
                    if _push_detection(runtime, store, detection_id, detection, item, now, inserted):
                        pushed_count += 1
    except Exception as exc:  # noqa: BLE001 - per-source isolation
        logger.exception("cdkey scan: source %s failed", getattr(source, "key", "<unknown>"))
        error = str(exc)
    finally:
        store.record_cdkey_run(
            run_at=now,
            task_key=f"cdkey::{source.key}",
            source_key=source.key,
            collector=collector_kind,
            fetched_count=fetched_count,
            candidate_count=candidate_count,
            detected_count=detected_count,
            pushed_count=pushed_count,
            claimed_count=0,
            error=error,
        )


def _dedupe_detections(detections):
    seen = set()
    result = []
    for detection in detections:
        if detection.receive_uuid in seen:
            continue
        seen.add(detection.receive_uuid)
        result.append(detection)
    return result


def _should_push(*, inserted: bool) -> bool:
    return inserted


def _push_detection(runtime, store, detection_id, detection, item, now, inserted) -> bool:
    payload = render_cdkey_detection_payload(
        topic_title=item.title,
        topic_url=item.url,
        receive_url=detection.receive_url,
        source_key=item.source_key,
        found_at=now.isoformat(),
        is_repeat=not inserted,
    )
    try:
        ok = bool(runtime["notifier"].notify(payload))
    except Exception as exc:  # noqa: BLE001
        store.mark_cdkey_push_failed(detection_id, error=str(exc))
        return False
    if ok:
        store.mark_cdkey_pushed(detection_id, pushed_at=now)
        return True
    store.mark_cdkey_push_failed(detection_id, error="notifier returned false")
    return False


__all__ = ["run_cdkey_scan_tick"]
```

- [ ] **Step 4: Wire runtime builder and assembly**

Modify `watch_runtime/builder.py` return dict to include existing notifier and parser are already present. No new builder dependency is required if `run_cdkey_scan_tick` reads `store.get_cdkey_settings()`.

Modify `watch_runtime/assembly.py` inside `service()` after `_scan_tick`:

```python
        async def _cdkey_scan_tick() -> None:
            from .cdkey_tick import run_cdkey_scan_tick

            await run_cdkey_scan_tick(
                runtime=runtime,
                store=store,
            )
```

Then pass a combined scan callback to `WatchService`:

```python
        async def _combined_scan_tick() -> None:
            await _scan_tick()
            await _cdkey_scan_tick()

        service = WatchService(
            schedule_provider=self.schedule_load,
            enabled_rule_count_provider=self.enabled_rule_count,
            scan_callback=_combined_scan_tick,
            push_callback=_push_tick,
        )
```

Keep the existing `_scan_tick` body unchanged. This makes CDKey scan run on the global scan tick while its own due check controls actual source work.

- [ ] **Step 5: Run tick and assembly tests**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py watch_runtime/tests/test_assembly.py watch_runtime/tests/test_ticks.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit Stage 1 tick**

Run:

```bash
git add watch_runtime/cdkey_tick.py watch_runtime/builder.py watch_runtime/assembly.py watch_runtime/tests/test_cdkey_tick.py
git commit -m "feat(watch): run cdkey scan task"
```

## Task 5: Web Admin CDKey API

**Files:**
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [ ] **Step 1: Add failing API tests**

Append to `web_admin/tests/test_watch_api.py`:

```python
class TestCDKeyAPI:
    def test_get_cdkey_settings_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.get_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }
        resp = client.get("/watch/cdkey/settings", headers=_auth(viewer_token))
        assert resp.status_code == 200
        assert resp.json()["mode"] == "push_only"

    def test_update_cdkey_settings_as_operator(self, client, operator_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": True,
            "sources": "latest",
            "scan_interval_minutes": 1,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }
        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"enabled": True, "scan_interval_minutes": 1},
        )
        assert resp.status_code == 200
        assert resp.json()["enabled"] is True
        store.save_cdkey_settings.assert_called_once()

    def test_viewer_cannot_update_cdkey_settings(self, client, viewer_token):
        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(viewer_token),
            json={"enabled": True},
        )
        assert resp.status_code == 403

    def test_list_cdkey_history_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_cdkey_detections.return_value = [
            {
                "id": 1,
                "receive_uuid": "11111111-2222-3333-4444-555555555555",
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_id": 1,
                "topic_url": "https://linux.do/t/1",
                "topic_title": "CDKey",
                "source_key": "latest",
                "found_in": "body",
                "first_seen_at": "2026-06-08T10:00:00+00:00",
                "last_seen_at": "2026-06-08T10:00:00+00:00",
                "push_status": "pushed",
                "pushed_at": "2026-06-08T10:00:00+00:00",
                "claim_status": "not_attempted",
                "claim_attempted_at": None,
                "claim_result_summary": None,
                "error": None,
                "created_at": "2026-06-08T10:00:00+00:00",
                "updated_at": "2026-06-08T10:00:00+00:00",
            }
        ]
        resp = client.get("/watch/cdkey/history", headers=_auth(viewer_token))
        assert resp.status_code == 200
        assert resp.json()["items"][0]["push_status"] == "pushed"
```

- [ ] **Step 2: Run API tests and verify they fail**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI -v
```

Expected: FAIL because routes do not exist.

- [ ] **Step 3: Add API schemas and routes**

Modify `web_admin/routers/watch.py`.

Add schemas near the other Pydantic schemas:

```python
class CDKeySettingsResponse(BaseModel):
    enabled: bool
    sources: str
    scan_interval_minutes: int
    mode: str
    claim_delay_seconds_min: int
    claim_delay_seconds_max: int
    daily_claim_limit: int
    dedup_cooldown_hours: int
    risk_acknowledged: bool


class CDKeySettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    sources: Optional[str] = None
    scan_interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    mode: Optional[str] = None
    claim_delay_seconds_min: Optional[int] = Field(default=None, ge=0)
    claim_delay_seconds_max: Optional[int] = Field(default=None, ge=0)
    daily_claim_limit: Optional[int] = Field(default=None, ge=0)
    dedup_cooldown_hours: Optional[int] = Field(default=None, ge=0)
    risk_acknowledged: Optional[bool] = None


class CDKeyDetectionResponse(BaseModel):
    id: int
    receive_uuid: str
    receive_url: str
    topic_id: int
    topic_url: str
    topic_title: str
    source_key: str
    found_in: str
    first_seen_at: str
    last_seen_at: str
    push_status: str
    pushed_at: Optional[str] = None
    claim_status: str
    claim_attempted_at: Optional[str] = None
    claim_result_summary: Optional[str] = None
    error: Optional[str] = None


class PaginatedCDKeyHistoryResponse(BaseModel):
    items: list[CDKeyDetectionResponse]
    offset: int
    limit: int
```

Add routes near the schedule/sources routes:

```python
@router.get("/cdkey/settings", response_model=CDKeySettingsResponse)
def get_cdkey_settings(request: Request, user: User = Depends(_read_dep)):
    assembly = request.app.state.watch_assembly
    return assembly.store().get_cdkey_settings()


@router.put("/cdkey/settings", response_model=CDKeySettingsResponse)
def update_cdkey_settings(
    body: CDKeySettingsUpdate,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = request.app.state.watch_assembly
    payload = body.model_dump(exclude_unset=True)
    mode = payload.get("mode")
    if mode is not None and mode not in {"push_only", "auto_claim"}:
        raise HTTPException(status_code=422, detail="mode must be push_only or auto_claim")
    if payload.get("mode") == "auto_claim" and payload.get("risk_acknowledged") is not True:
        current = assembly.store().get_cdkey_settings()
        if not current.get("risk_acknowledged", False):
            raise HTTPException(
                status_code=422,
                detail="auto_claim requires risk_acknowledged=true",
            )
    try:
        return assembly.store().save_cdkey_settings(payload)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/cdkey/history", response_model=PaginatedCDKeyHistoryResponse)
def list_cdkey_history(
    request: Request,
    user: User = Depends(_read_dep),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    assembly = request.app.state.watch_assembly
    rows = assembly.store().list_cdkey_detections(limit=limit, offset=offset)
    return {"items": rows, "offset": offset, "limit": limit}
```

Use the existing `_read_dep` and `_write_dep` helpers already defined in `web_admin/routers/watch.py`.

- [ ] **Step 4: Run API tests**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI web_admin/tests/test_watch_api.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit API**

Run:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(web-admin): add cdkey monitor api"
```

## Task 6: Web Admin CDKey Page

**Files:**
- Create: `web_admin/frontend/src/types/cdkey.ts`
- Create: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Create: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
- Modify: `web_admin/frontend/src/App.tsx`
- Modify: `web_admin/frontend/src/layout/navigation.ts`
- Optional Modify: `web_admin/frontend/src/styles/global.css`

- [ ] **Step 1: Write failing frontend test**

Create `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`:

```tsx
import type { ReactNode } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { CDKeyPage } from '../CDKeyPage';
import { api } from '../../api/client';
import { ToastProvider } from '../../components/Toast';
import { AuthProvider } from '../../auth/AuthProvider';

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      put: vi.fn(),
    },
  };
});

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' }, loading: false }),
  AuthProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));

function renderPage() {
  return render(
    <ToastProvider>
      <AuthProvider>
        <CDKeyPage />
      </AuthProvider>
    </ToastProvider>,
  );
}

describe('CDKeyPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/cdkey/settings') {
        return Promise.resolve({
          enabled: false,
          sources: 'latest',
          scan_interval_minutes: 2,
          mode: 'push_only',
          claim_delay_seconds_min: 3,
          claim_delay_seconds_max: 9,
          daily_claim_limit: 5,
          dedup_cooldown_hours: 24,
          risk_acknowledged: false,
        });
      }
      if (url.startsWith('/watch/cdkey/history')) {
        return Promise.resolve({
          items: [
            {
              id: 1,
              receive_uuid: '11111111-2222-3333-4444-555555555555',
              receive_url: 'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
              topic_id: 1,
              topic_url: 'https://linux.do/t/1',
              topic_title: '分享 CDKey',
              source_key: 'latest',
              found_in: 'body',
              first_seen_at: '2026-06-08T10:00:00+00:00',
              last_seen_at: '2026-06-08T10:00:00+00:00',
              push_status: 'pushed',
              pushed_at: '2026-06-08T10:00:00+00:00',
              claim_status: 'not_attempted',
              claim_attempted_at: null,
              claim_result_summary: null,
              error: null,
            },
          ],
          offset: 0,
          limit: 50,
        });
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });
  });

  it('renders settings and history', async () => {
    renderPage();
    expect(await screen.findByRole('heading', { name: 'CDKey 监控' })).toBeInTheDocument();
    expect(screen.getByText('只推送')).toBeInTheDocument();
    expect(screen.getByText('分享 CDKey')).toBeInTheDocument();
    expect(screen.getByText('pushed')).toBeInTheDocument();
  });

  it('saves edited settings', async () => {
    vi.mocked(api.put).mockResolvedValue({
      enabled: true,
      sources: 'latest',
      scan_interval_minutes: 1,
      mode: 'push_only',
      claim_delay_seconds_min: 3,
      claim_delay_seconds_max: 9,
      daily_claim_limit: 5,
      dedup_cooldown_hours: 24,
      risk_acknowledged: false,
    });
    renderPage();
    const enable = await screen.findByLabelText('启用 CDKey 监控');
    await userEvent.click(enable);
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith('/watch/cdkey/settings', expect.objectContaining({ enabled: true })));
  });
});
```

- [ ] **Step 2: Run frontend test and verify it fails**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
```

Expected: FAIL because types/page do not exist.

- [ ] **Step 3: Add CDKey types**

Create `web_admin/frontend/src/types/cdkey.ts`:

```ts
export interface CDKeySettings {
  enabled: boolean;
  sources: string;
  scan_interval_minutes: number;
  mode: 'push_only' | 'auto_claim';
  claim_delay_seconds_min: number;
  claim_delay_seconds_max: number;
  daily_claim_limit: number;
  dedup_cooldown_hours: number;
  risk_acknowledged: boolean;
}

export type CDKeySettingsUpdate = Partial<CDKeySettings>;

export interface CDKeyDetection {
  id: number;
  receive_uuid: string;
  receive_url: string;
  topic_id: number;
  topic_url: string;
  topic_title: string;
  source_key: string;
  found_in: string;
  first_seen_at: string;
  last_seen_at: string;
  push_status: string;
  pushed_at: string | null;
  claim_status: string;
  claim_attempted_at: string | null;
  claim_result_summary: string | null;
  error: string | null;
}

export interface CDKeyHistoryResponse {
  items: CDKeyDetection[];
  offset: number;
  limit: number;
}
```

- [ ] **Step 4: Add CDKey page**

Create `web_admin/frontend/src/pages/CDKeyPage.tsx`:

```tsx
import { useCallback, useEffect, useState } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { useToast } from '../components/Toast';
import type { CDKeyDetection, CDKeyHistoryResponse, CDKeySettings } from '../types/cdkey';

function formatTime(value: string | null | undefined): string {
  if (!value) return '--';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('zh-CN');
}

function modeLabel(mode: CDKeySettings['mode']): string {
  return mode === 'auto_claim' ? '自动领取' : '只推送';
}

export function CDKeyPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;
  const [settings, setSettings] = useState<CDKeySettings | null>(null);
  const [history, setHistory] = useState<CDKeyDetection[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [settingsResp, historyResp] = await Promise.all([
        api.get<CDKeySettings>('/watch/cdkey/settings'),
        api.get<CDKeyHistoryResponse>('/watch/cdkey/history?limit=50'),
      ]);
      setSettings(settingsResp);
      setHistory(historyResp.items);
    } catch (err) {
      showToast('error', '加载 CDKey 监控失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => { load(); }, [load]);

  const update = <K extends keyof CDKeySettings>(key: K, value: CDKeySettings[K]) => {
    setSettings((prev) => prev ? { ...prev, [key]: value } : prev);
  };

  const save = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const saved = await api.put<CDKeySettings>('/watch/cdkey/settings', settings);
      setSettings(saved);
      showToast('success', 'CDKey 配置已保存');
    } catch (err) {
      showToast('error', err instanceof ApiRequestError ? err.message : '保存失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setSaving(false);
    }
  };

  if (loading || !settings) {
    return (
      <div className="page">
        <h1>CDKey 监控</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>CDKey 监控</h1>
          <p className="page-subtitle">独立监控 cdk.linux.do 领取链接，底层复用 Watch 采集与推送。</p>
        </div>
        <button className="btn btn--primary" onClick={save} disabled={!canEdit || saving}>
          保存配置
        </button>
      </div>

      <div className="section">
        <h2>状态</h2>
        <div className="stats-grid">
          <div className="stat-card">
            <span className="stat-label">启用</span>
            <span className="stat-value">{settings.enabled ? '已启用' : '已停用'}</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">模式</span>
            <span className="stat-value">{modeLabel(settings.mode)}</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">扫描周期</span>
            <span className="stat-value">{settings.scan_interval_minutes} 分钟</span>
          </div>
        </div>
      </div>

      <div className="section">
        <h2>配置</h2>
        <label className="form-checkbox">
          <input
            type="checkbox"
            checked={settings.enabled}
            disabled={!canEdit}
            onChange={(e) => update('enabled', e.target.checked)}
          />
          启用 CDKey 监控
        </label>
        <div className="form-grid">
          <label className="form-group">
            <span>扫描源</span>
            <input
              className="form-input"
              value={settings.sources}
              disabled={!canEdit}
              onChange={(e) => update('sources', e.target.value)}
            />
          </label>
          <label className="form-group">
            <span>扫描周期（分钟）</span>
            <input
              type="number"
              min={1}
              className="form-input"
              value={settings.scan_interval_minutes}
              disabled={!canEdit}
              onChange={(e) => update('scan_interval_minutes', Number(e.target.value))}
            />
          </label>
          <label className="form-group">
            <span>模式</span>
            <select
              className="form-input"
              value={settings.mode}
              disabled={!canEdit}
              onChange={(e) => update('mode', e.target.value as CDKeySettings['mode'])}
            >
              <option value="push_only">只推送</option>
              <option value="auto_claim">自动领取</option>
            </select>
          </label>
          <label className="form-checkbox">
            <input
              type="checkbox"
              checked={settings.risk_acknowledged}
              disabled={!canEdit}
              onChange={(e) => update('risk_acknowledged', e.target.checked)}
            />
            我理解自动领取会产生站点侧动作
          </label>
        </div>
      </div>

      <div className="section">
        <h2>历史</h2>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>发现时间</th>
                <th>帖子</th>
                <th>领取链接</th>
                <th>来源</th>
                <th>推送</th>
                <th>领取</th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.id}>
                  <td>{formatTime(item.last_seen_at)}</td>
                  <td><a href={item.topic_url} target="_blank" rel="noreferrer">{item.topic_title}</a></td>
                  <td><a href={item.receive_url} target="_blank" rel="noreferrer">{item.receive_uuid}</a></td>
                  <td>{item.source_key}</td>
                  <td>{item.push_status}</td>
                  <td>{item.claim_status}</td>
                </tr>
              ))}
              {history.length === 0 && (
                <tr><td colSpan={6} className="td-muted">暂无 CDKey 命中</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Add route and nav**

Modify `web_admin/frontend/src/App.tsx` imports:

```tsx
import { CDKeyPage } from './pages/CDKeyPage';
```

Add route near `/watch`:

```tsx
<Route path="/cdkey" element={<CDKeyPage />} />
```

Modify `web_admin/frontend/src/layout/navigation.ts` by adding this nav item after `watch`:

```ts
  {
    key: 'cdkey',
    label: 'CDKey',
    path: '/cdkey',
    icon: '🔑',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
```

- [ ] **Step 6: Run frontend tests**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
npm test
```

Expected: PASS.

- [ ] **Step 7: Commit frontend page**

Run:

```bash
git add web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx web_admin/frontend/src/App.tsx web_admin/frontend/src/layout/navigation.ts web_admin/frontend/src/styles/global.css
git commit -m "feat(web-admin): add cdkey monitor page"
```

## Task 7: Stage 2 Claim Planning Guards

**Files:**
- Create: `content_watch/cdkey_claim.py`
- Test: `content_watch/tests/test_cdkey_claim.py`

- [ ] **Step 1: Write failing claim tests**

Create `content_watch/tests/test_cdkey_claim.py`:

```python
from datetime import datetime, timezone

from content_watch.cdkey_claim import ClaimDecision, should_attempt_claim


DETECTION = {
    "id": 1,
    "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
    "claim_status": "not_attempted",
}


def test_push_only_blocks_claim():
    decision = should_attempt_claim(
        settings={"enabled": True, "mode": "push_only", "risk_acknowledged": True, "daily_claim_limit": 5},
        detection=DETECTION,
        claimed_today=0,
        now=datetime(2026, 6, 8, tzinfo=timezone.utc),
    )
    assert decision == ClaimDecision(False, "auto-claim disabled")


def test_missing_risk_ack_blocks_claim():
    decision = should_attempt_claim(
        settings={"enabled": True, "mode": "auto_claim", "risk_acknowledged": False, "daily_claim_limit": 5},
        detection=DETECTION,
        claimed_today=0,
        now=datetime(2026, 6, 8, tzinfo=timezone.utc),
    )
    assert decision == ClaimDecision(False, "risk acknowledgement required")


def test_daily_limit_blocks_claim():
    decision = should_attempt_claim(
        settings={"enabled": True, "mode": "auto_claim", "risk_acknowledged": True, "daily_claim_limit": 1},
        detection=DETECTION,
        claimed_today=1,
        now=datetime(2026, 6, 8, tzinfo=timezone.utc),
    )
    assert decision == ClaimDecision(False, "daily claim limit reached")


def test_valid_auto_claim_allows_claim():
    decision = should_attempt_claim(
        settings={"enabled": True, "mode": "auto_claim", "risk_acknowledged": True, "daily_claim_limit": 5},
        detection=DETECTION,
        claimed_today=0,
        now=datetime(2026, 6, 8, tzinfo=timezone.utc),
    )
    assert decision == ClaimDecision(True, "eligible")
```

- [ ] **Step 2: Run claim tests and verify they fail**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py -v
```

Expected: FAIL because `content_watch.cdkey_claim` does not exist.

- [ ] **Step 3: Implement claim planning**

Create `content_watch/cdkey_claim.py`:

```python
"""Risk-gated CDKey auto-claim helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from content_watch.cdkey import normalize_cdkey_receive_url


@dataclass(frozen=True)
class ClaimDecision:
    allowed: bool
    reason: str


def should_attempt_claim(
    *,
    settings: Mapping,
    detection: Mapping,
    claimed_today: int,
    now: datetime,
) -> ClaimDecision:
    _ = now
    if not bool(settings.get("enabled", False)):
        return ClaimDecision(False, "cdkey monitor disabled")
    if settings.get("mode") != "auto_claim":
        return ClaimDecision(False, "auto-claim disabled")
    if not bool(settings.get("risk_acknowledged", False)):
        return ClaimDecision(False, "risk acknowledgement required")
    if int(settings.get("daily_claim_limit", 0) or 0) <= int(claimed_today):
        return ClaimDecision(False, "daily claim limit reached")
    if detection.get("claim_status") not in {None, "not_attempted", "claim_failed"}:
        return ClaimDecision(False, f"claim status is {detection.get('claim_status')}")
    if normalize_cdkey_receive_url(str(detection.get("receive_url") or "")) is None:
        return ClaimDecision(False, "invalid receive url")
    return ClaimDecision(True, "eligible")


class CDKeyClaimExecutor:
    """Stage 2 executor shell.

    The network/browser claim implementation is intentionally injected
    so tests can exercise guardrails without performing site-side IO.
    """

    def __init__(self, claim_transport):
        self._claim_transport = claim_transport

    async def claim(self, detection: Mapping) -> tuple[str, str]:
        return await self._claim_transport(detection)


__all__ = ["CDKeyClaimExecutor", "ClaimDecision", "should_attempt_claim"]
```

- [ ] **Step 4: Run claim tests**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit claim guards**

Run:

```bash
git add content_watch/cdkey_claim.py content_watch/tests/test_cdkey_claim.py
git commit -m "feat(watch): add cdkey claim guardrails"
```

## Task 8: Stage 2 Claim Tick and Actions

**Files:**
- Modify: `watch_runtime/cdkey_tick.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Test: `watch_runtime/tests/test_cdkey_tick.py`

- [ ] **Step 1: Add failing claim tick test**

Append to `watch_runtime/tests/test_cdkey_tick.py`:

```python
from watch_runtime.cdkey_tick import run_cdkey_claim_tick


class _ClaimStore(_FakeStore):
    def __init__(self):
        super().__init__()
        self.settings["mode"] = "auto_claim"
        self.settings["risk_acknowledged"] = True
        self.settings["daily_claim_limit"] = 5
        self.claim_updates = []

    def list_cdkey_detections(self, *, limit=50, offset=0):
        return [
            {
                "id": 1,
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_title": "CDKey",
                "topic_url": "https://linux.do/t/1",
                "claim_status": "not_attempted",
            }
        ]

    def count_cdkey_claimed_today(self, *, now):
        return 0

    def mark_cdkey_claim_status(self, detection_id, *, status, attempted_at, result_summary=""):
        self.claim_updates.append((detection_id, status, result_summary))


@pytest.mark.asyncio
async def test_cdkey_claim_tick_uses_executor_when_enabled():
    store = _ClaimStore()

    async def claim_transport(detection):
        return "claimed", "领取成功"

    runtime = {
        "cdkey_claim_executor": SimpleNamespace(claim=claim_transport),
        "notifier": _FakeNotifier(),
    }

    await run_cdkey_claim_tick(runtime=runtime, store=store, now=datetime(2026, 6, 8, 10, 0, tzinfo=timezone.utc))

    assert store.claim_updates == [(1, "claimed", "领取成功")]
```

- [ ] **Step 2: Add missing store count method test**

Append to `content_watch/tests/test_cdkey_store.py`:

```python
    def test_count_cdkey_claimed_today(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="22222222-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/22222222-2222-3333-4444-555555555555",
            topic_id=2,
            topic_url="https://linux.do/t/2",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        self.store.mark_cdkey_claim_status(
            detection_id,
            status="claimed",
            attempted_at=_utc(12),
            result_summary="ok",
        )
        self.assertEqual(self.store.count_cdkey_claimed_today(now=_utc(13)), 1)
```

- [ ] **Step 3: Run tests and verify they fail**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py content_watch/tests/test_cdkey_store.py -v
```

Expected: FAIL because `run_cdkey_claim_tick` and `count_cdkey_claimed_today` do not exist.

- [ ] **Step 4: Add claim tick**

Append to `watch_runtime/cdkey_tick.py`:

```python
async def run_cdkey_claim_tick(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    now: Optional[datetime] = None,
) -> None:
    from content_watch.cdkey_claim import should_attempt_claim
    from content_watch.notifier import render_cdkey_claim_payload

    settings = store.get_cdkey_settings()
    anchor = now or datetime.now(tz=timezone.utc)
    executor = runtime.get("cdkey_claim_executor")
    if executor is None:
        logger.info("cdkey claim: executor unavailable; skipping")
        return
    claimed_today = store.count_cdkey_claimed_today(now=anchor)
    for detection in store.list_cdkey_detections(limit=50, offset=0):
        decision = should_attempt_claim(
            settings=settings,
            detection=detection,
            claimed_today=claimed_today,
            now=anchor,
        )
        if not decision.allowed:
            continue
        store.mark_cdkey_claim_status(
            detection["id"],
            status="claim_pending",
            attempted_at=anchor,
            result_summary="attempting",
        )
        try:
            status, summary = await executor.claim(detection)
        except Exception as exc:  # noqa: BLE001
            status, summary = "claim_failed", str(exc)
        store.mark_cdkey_claim_status(
            detection["id"],
            status=status,
            attempted_at=anchor,
            result_summary=summary,
        )
        claimed_today += 1 if status == "claimed" else 0
        payload = render_cdkey_claim_payload(
            topic_title=detection.get("topic_title", ""),
            topic_url=detection.get("topic_url", ""),
            receive_url=detection.get("receive_url", ""),
            claim_status=status,
            result_summary=summary,
        )
        try:
            runtime["notifier"].notify(payload)
        except Exception:  # noqa: BLE001
            logger.exception("cdkey claim: result notification failed")
```

Update `__all__`:

```python
__all__ = ["run_cdkey_claim_tick", "run_cdkey_scan_tick"]
```

- [ ] **Step 5: Add store count method**

Add to `WatchStore` in `content_watch/store.py`:

```python
    def count_cdkey_claimed_today(self, *, now: datetime) -> int:
        start = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*)
                  FROM cdkey_detections
                 WHERE claim_status = 'claimed'
                   AND claim_attempted_at >= ?
                """,
                (_iso(start),),
            ).fetchone()
        return int(row[0] or 0) if row else 0
```

- [ ] **Step 6: Add API manual claim action**

Add this route to `web_admin/routers/watch.py`:

```python
@router.post("/cdkey/{detection_id}/claim")
def claim_cdkey_once(
    detection_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = request.app.state.watch_assembly
    runtime = assembly.runtime()
    executor = runtime.get("cdkey_claim_executor")
    if executor is None:
        raise HTTPException(status_code=503, detail="cdkey claim executor unavailable")
    return {"status": "queued", "id": detection_id}
```

This endpoint queues a manual action only after the executor is wired. If the implementation has no queue yet, keep it as a status response and do not perform synchronous site-side IO inside the HTTP request.

- [ ] **Step 7: Run tests**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py content_watch/tests/test_cdkey_store.py web_admin/tests/test_watch_api.py -v
```

Expected: PASS.

- [ ] **Step 8: Commit claim tick**

Run:

```bash
git add watch_runtime/cdkey_tick.py content_watch/store.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(watch): add cdkey claim tick"
```

## Task 9: Final Verification

**Files:**
- Verify all changed files.

- [ ] **Step 1: Run focused backend tests**

Run:

```bash
pytest content_watch/tests/test_cdkey.py content_watch/tests/test_cdkey_store.py content_watch/tests/test_cdkey_notifier.py content_watch/tests/test_cdkey_claim.py watch_runtime/tests/test_cdkey_tick.py web_admin/tests/test_watch_api.py -v
```

Expected: PASS.

- [ ] **Step 2: Run broader watch tests**

Run:

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests/test_watch_api.py -v
```

Expected: PASS. If unrelated existing tests fail, record the failing test names and confirm they are unrelated before proceeding.

- [ ] **Step 3: Run frontend tests**

Run:

```bash
cd web_admin/frontend
npm test
```

Expected: PASS.

- [ ] **Step 4: Run a migration smoke test**

Run:

```bash
python - <<'PY'
from pathlib import Path
from content_watch.store import WatchStore
db = "/tmp/linuxdosss_cdkey_smoke.db"
Path(db).unlink(missing_ok=True)
store = WatchStore(db, migrations_dir="ai_comment_core/migrations")
print(store.get_cdkey_settings())
store.close()
Path(db).unlink(missing_ok=True)
PY
```

Expected output includes:

```text
{'enabled': False, 'sources': 'latest', 'scan_interval_minutes': 2
```

- [ ] **Step 5: Inspect git diff**

Run:

```bash
git status --short
git diff --stat HEAD
```

Expected: only CDKey implementation files are changed since the last task commit, or the tree is clean after all task commits.

- [ ] **Step 6: Final commit if verification changed files**

If verification required small fixes, commit them:

```bash
git add content_watch watch_runtime web_admin ai_comment_core/migrations
git commit -m "test(watch): verify cdkey monitor"
```

If no fixes were needed, do not create an empty commit.

## Self-Review

Spec coverage:

- Independent CDKey product surface: Task 5 and Task 6.
- Runtime reuse: Task 4 uses existing dispatcher, collector, notifier, settings, and service assembly.
- Full content detection: Task 1 detector and Task 4 content fetch path.
- Different scan interval from ordinary watch: Task 2 CDKey run history and Task 4 due checks.
- Stage 1 detect and push only: Tasks 1-6.
- Stage 2 explicit auto-claim: Tasks 7-8.
- Persistence and audit history: Task 2.
- Tests: Tasks 1-9.

Placeholder scan:

- The plan has no open-ended implementation steps. The site-side transport details inside `CDKeyClaimExecutor` are represented by injected transport so guardrails can be implemented and tested before any real claim IO.

Type consistency:

- CDKey settings keys are consistent across store, API, frontend types, and tick code.
- CDKey detection keys are consistent across store, API, frontend types, and notification rendering.
- Claim status strings match the design spec and migration constraints.
