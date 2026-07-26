"""Watch-mode SQLite repository / facade (P2-2).

Single-source-of-truth wrapper for the four tables created by
``006_add_watch_tables.sql`` / ``007_add_watch_rule_versions.sql``:

- ``watch_rules``  — user-authored filters
- ``watch_runs``   — per-run telemetry
- ``watch_items``  — candidate topics
- ``watch_hits``   — (item, rule) pairs that crossed the threshold
- ``watch_rule_versions`` — rule snapshots for compare / rollback

Why a facade instead of raw SQL at call sites?

1. The GUI watch tab (P3-1) MUST NOT carry SQL strings — it just calls
   ``store.list_pending_hits()`` and renders.
2. Tuple-typed dataclass fields (include_keywords, regex_patterns, ...)
   need consistent JSON serde. Doing it in one place avoids drift.
3. Dedup verdicts produce upserts keyed on ``dedup_key`` — only the
   repo knows whether to INSERT or UPDATE based on conflict.
4. Tests want a "spin a fresh DB and assert behaviour" entry point;
   ``WatchStore(":memory:")`` should just work.

Concurrency:
    The watch runner uses a single dedicated background loop (P0-3),
    so the repository takes a per-instance ``threading.Lock`` around
    every connection use. No connection pool — the watch DB sees
    low-throughput writes and the simple model removes a class of
    "which thread holds the connection?" bugs from later phases.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple

from ai_comment_core.db_migrate import DatabaseMigrator

from content_watch.dedup import (
    DedupAction,
    DedupVerdict,
    compute_dedup_key,
    compute_rule_hash,
    normalize_url,
)
from content_watch.eval_models import WatchEvalObservation, validate_feedback_label
from content_watch.models import (
    WatchCollectorKind,
    WatchHit,
    WatchHitStatus,
    WatchItem,
    WatchRule,
    WatchRun,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class WatchStoreError(RuntimeError):
    """Raised for unrecoverable repository failures."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _iso(dt: datetime) -> str:
    """Serialize a datetime to ISO-8601 TEXT.

    Naive timestamps are coerced to UTC — the dataclass layer already
    rejects naive timestamps in some paths, but we belt-and-suspender
    here to keep the column contract uniform.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if value is None:
        return None
    # ``fromisoformat`` accepts the ``+00:00`` produced by ``_iso``;
    # the few rows written via SQL DEFAULT CURRENT_TIMESTAMP are naive,
    # so reattach UTC for downstream callers that expect tz-aware values.
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _parse_iso_required(value: str) -> datetime:
    parsed = _parse_iso(value)
    if parsed is None:
        raise WatchStoreError(f"Expected non-null timestamp, got NULL: {value!r}")
    return parsed


def _json_list(values: Sequence[str]) -> str:
    return json.dumps([str(value) for value in values], ensure_ascii=False)


def _from_json_list(value: str) -> Tuple[str, ...]:
    if not value:
        return ()
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError as exc:
        raise WatchStoreError(f"Corrupt JSON list in DB: {value!r}") from exc
    if not isinstance(loaded, list):
        raise WatchStoreError(f"Expected JSON list, got {type(loaded).__name__}")
    return tuple(str(item) for item in loaded)


def _normalize_username(username: str) -> str:
    return str(username or "").strip().casefold()


def _rule_snapshot_payload(rule: WatchRule) -> dict:
    return {
        "name": rule.name,
        "enabled": bool(rule.enabled),
        "source_expr": rule.source_expr,
        "include_keywords": list(rule.include_keywords),
        "exclude_keywords": list(rule.exclude_keywords),
        "regex_patterns": list(rule.regex_patterns),
        "author_blacklist": list(rule.author_blacklist),
        "threshold": float(rule.threshold),
        "weight": float(rule.weight),
        "matching_mode": rule.matching_mode,
        "llm_prompt": rule.llm_prompt,
        "llm_must_match_keywords": bool(rule.llm_must_match_keywords),
    }


def _rule_snapshot_json(rule: WatchRule) -> str:
    return json.dumps(_rule_snapshot_payload(rule), ensure_ascii=False)


def _rule_from_snapshot_json(snapshot: str) -> WatchRule:
    try:
        payload = json.loads(snapshot)
    except json.JSONDecodeError as exc:
        raise WatchStoreError(f"Corrupt rule snapshot JSON: {snapshot!r}") from exc
    if not isinstance(payload, dict):
        raise WatchStoreError(
            f"Rule snapshot must decode to object, got {type(payload).__name__}"
        )
    matching_mode = payload.get("matching_mode", "keyword") or "keyword"
    llm_prompt = payload.get("llm_prompt")
    # Backward compat: old snapshots without llm_prompt but matching_mode=llm_first
    # would fail validation. Force keyword mode for old snapshots missing prompt.
    if matching_mode == "llm_first" and not (llm_prompt or "").strip():
        matching_mode = "keyword"
    return WatchRule(
        name=str(payload["name"]),
        enabled=bool(payload.get("enabled", True)),
        source_expr=str(payload["source_expr"]),
        include_keywords=tuple(str(v) for v in payload.get("include_keywords", [])),
        exclude_keywords=tuple(str(v) for v in payload.get("exclude_keywords", [])),
        regex_patterns=tuple(str(v) for v in payload.get("regex_patterns", [])),
        author_blacklist=tuple(str(v) for v in payload.get("author_blacklist", [])),
        threshold=float(payload.get("threshold", 1.0)),
        weight=float(payload.get("weight", 1.0)),
        matching_mode=matching_mode,
        llm_prompt=llm_prompt,
        llm_must_match_keywords=bool(payload.get("llm_must_match_keywords", False)),
    )


def _observation_key(obs: WatchEvalObservation) -> str:
    rule_hash = obs.rule_hash or ""
    return (
        f"{obs.source_key}::{obs.topic_id}::{normalize_url(obs.url)}::"
        f"{obs.stage}::{rule_hash}"
    )


# ---------------------------------------------------------------------------
# Repository
# ---------------------------------------------------------------------------


class WatchStore:
    """Repository / facade over the watch tables.

    Construct with a SQLite path or ``":memory:"``. ``ensure_schema``
    runs the migrator so the watch tables exist before any call lands.
    Tests typically pass ``ensure_schema=False`` and apply migrations
    themselves.
    """

    # ----- construction / lifecycle ------------------------------------

    def __init__(
        self,
        db_path: str,
        *,
        ensure_schema: bool = True,
        migrations_dir: Optional[str] = None,
    ) -> None:
        if not db_path:
            raise WatchStoreError("WatchStore requires a non-empty db_path")
        self._db_path = db_path
        self._lock = threading.Lock()

        if db_path != ":memory:":
            Path(os.path.dirname(db_path) or ".").mkdir(parents=True, exist_ok=True)

        # Single shared connection; the lock serialises threads. Keep
        # ``check_same_thread=False`` so the watch runner can hand the
        # repo to a worker without re-opening.
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

        if ensure_schema:
            self._run_migrations(migrations_dir)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                logger.exception("WatchStore.close: ignoring sqlite error")

    def __enter__(self) -> "WatchStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    @property
    def db_path(self) -> str:
        return self._db_path

    # ----- migration plumbing ------------------------------------------

    def _run_migrations(self, migrations_dir: Optional[str]) -> None:
        if self._db_path == ":memory:":
            # The migrator opens its own connection by path, so it
            # cannot share an in-memory DB with us. For ``:memory:``
            # callers must apply migrations against this same connection
            # directly. We do a minimal bootstrap here so the watch
            # watch tables exist; the rest of the migration history is
            # only relevant for on-disk databases.
            self._bootstrap_in_memory()
            return
        migrator = DatabaseMigrator(
            db_path=self._db_path, migrations_dir=migrations_dir
        )
        result = migrator.migrate()
        if result["status"] != "success":
            raise WatchStoreError(
                f"WatchStore migration failed: {result.get('message')!r}"
            )

    def _bootstrap_in_memory(self) -> None:
        # Mirrors the watch-core migrations. Kept as a single script so an
        # in-memory store has the same shape as on-disk.
        ddl = """
            CREATE TABLE IF NOT EXISTS watch_rules (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL UNIQUE,
              enabled INTEGER NOT NULL DEFAULT 1,
              source_expr TEXT NOT NULL,
              include_keywords TEXT NOT NULL DEFAULT '[]',
              exclude_keywords TEXT NOT NULL DEFAULT '[]',
              regex_patterns TEXT NOT NULL DEFAULT '[]',
              author_blacklist TEXT NOT NULL DEFAULT '[]',
              threshold REAL NOT NULL DEFAULT 1.0,
              weight REAL NOT NULL DEFAULT 1.0,
              rule_hash TEXT NOT NULL,
              notify_channels TEXT NOT NULL DEFAULT '[]',
              matching_mode TEXT NOT NULL DEFAULT 'keyword',
              llm_prompt TEXT DEFAULT NULL,
              llm_must_match_keywords INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_watch_rules_enabled
              ON watch_rules(enabled) WHERE enabled = 1;
            CREATE INDEX IF NOT EXISTS idx_watch_rules_rule_hash
              ON watch_rules(rule_hash);

            CREATE TABLE IF NOT EXISTS watch_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_at TEXT NOT NULL,
              source_key TEXT NOT NULL,
              collector TEXT NOT NULL CHECK (collector IN ('api', 'gui', 'browser_worker')),
              fetched_count INTEGER NOT NULL DEFAULT 0,
              hit_count INTEGER NOT NULL DEFAULT 0,
              notify_count INTEGER NOT NULL DEFAULT 0,
              error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_watch_runs_source_run_at
              ON watch_runs(source_key, run_at DESC);
            CREATE INDEX IF NOT EXISTS idx_watch_runs_run_at
              ON watch_runs(run_at DESC);

            CREATE TABLE IF NOT EXISTS watch_items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              topic_id INTEGER NOT NULL,
              source_key TEXT NOT NULL,
              title TEXT NOT NULL,
              url TEXT NOT NULL,
              url_normalized TEXT NOT NULL,
              author TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              excerpt TEXT NOT NULL DEFAULT '',
              matched_rules TEXT NOT NULL DEFAULT '[]',
              score REAL NOT NULL DEFAULT 0.0,
              first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              UNIQUE (source_key, topic_id, url_normalized)
            );
            CREATE INDEX IF NOT EXISTS idx_watch_items_source_topic
              ON watch_items(source_key, topic_id);
            CREATE INDEX IF NOT EXISTS idx_watch_items_last_seen
              ON watch_items(last_seen_at DESC);

            CREATE TABLE IF NOT EXISTS watch_hits (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              item_id INTEGER NOT NULL,
              rule_id TEXT NOT NULL,
              dedup_key TEXT NOT NULL UNIQUE,
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'notified', 'skipped')),
              notified_at TEXT,
              score REAL NOT NULL DEFAULT 0.0,
              reasons TEXT NOT NULL DEFAULT '[]',
              judge_status TEXT,
              judge_confidence REAL,
              judge_reason TEXT,
              FOREIGN KEY (item_id) REFERENCES watch_items(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_watch_hits_status_pending
              ON watch_hits(status) WHERE status = 'pending';
            CREATE INDEX IF NOT EXISTS idx_watch_hits_item ON watch_hits(item_id);
            CREATE INDEX IF NOT EXISTS idx_watch_hits_rule ON watch_hits(rule_id);
            CREATE INDEX IF NOT EXISTS idx_watch_hits_last_seen
              ON watch_hits(last_seen_at DESC);

            CREATE TABLE IF NOT EXISTS watch_rule_versions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              rule_name TEXT NOT NULL,
              event TEXT NOT NULL
                CHECK (event IN ('save', 'delete', 'rollback')),
              snapshot TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_watch_rule_versions_rule_name_created
              ON watch_rule_versions(rule_name, created_at DESC, id DESC);

            CREATE TABLE IF NOT EXISTS watch_author_allowlist (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              username TEXT NOT NULL,
              username_normalized TEXT NOT NULL,
              user_id INTEGER NOT NULL,
              enabled INTEGER NOT NULL DEFAULT 1,
              note TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              last_verified_at TEXT NOT NULL,
              UNIQUE (user_id),
              UNIQUE (username_normalized)
            );
            CREATE INDEX IF NOT EXISTS idx_watch_author_allowlist_enabled
              ON watch_author_allowlist(enabled, user_id)
              WHERE enabled = 1;

            CREATE TABLE IF NOT EXISTS watch_eval_observations (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              observation_key TEXT NOT NULL UNIQUE,
              created_at TEXT NOT NULL,
              source_key TEXT NOT NULL,
              topic_id INTEGER NOT NULL,
              url TEXT NOT NULL,
              url_normalized TEXT NOT NULL,
              title TEXT NOT NULL,
              excerpt TEXT NOT NULL DEFAULT '',
              stage TEXT NOT NULL CHECK (stage IN (
                'fetched',
                'first_pass_candidate',
                'unmatched_sample',
                'enriched_hit',
                'llm_rejected',
                'content_unavailable'
              )),
              disposition TEXT NOT NULL CHECK (disposition IN (
                'unmatched',
                'candidate',
                'hit',
                'notified',
                'skipped',
                'suppressed'
              )),
              rule_name TEXT,
              rule_hash TEXT,
              content_preview TEXT NOT NULL DEFAULT '',
              content_hash TEXT,
              first_pass_score REAL,
              second_pass_score REAL,
              matched_rules TEXT NOT NULL DEFAULT '[]',
              reasons TEXT NOT NULL DEFAULT '[]',
              semantic_status TEXT,
              semantic_confidence REAL,
              semantic_reason TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_created
              ON watch_eval_observations(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_source_stage
              ON watch_eval_observations(source_key, stage, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_rule
              ON watch_eval_observations(rule_name, created_at DESC);

            CREATE TABLE IF NOT EXISTS watch_eval_feedback (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              observation_id INTEGER NOT NULL,
              user TEXT NOT NULL,
              label TEXT NOT NULL CHECK (label IN ('relevant', 'irrelevant')),
              note TEXT,
              created_at TEXT NOT NULL,
              UNIQUE (observation_id, user),
              FOREIGN KEY (observation_id) REFERENCES watch_eval_observations(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_watch_eval_feedback_observation
              ON watch_eval_feedback(observation_id);

            CREATE TABLE IF NOT EXISTS cdkey_settings (
              id INTEGER PRIMARY KEY CHECK (id = 1),
              enabled INTEGER NOT NULL DEFAULT 0,
              sources TEXT NOT NULL DEFAULT 'latest',
              scan_interval_minutes INTEGER NOT NULL DEFAULT 2,
              mode TEXT NOT NULL DEFAULT 'push_only'
                CHECK (mode IN ('push_only', 'auto_claim')),
              claim_delay_seconds_min INTEGER NOT NULL DEFAULT 3,
              claim_delay_seconds_max INTEGER NOT NULL DEFAULT 9,
              daily_claim_limit INTEGER NOT NULL DEFAULT 5,
              claim_failure_cooldown_minutes INTEGER NOT NULL DEFAULT 60,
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
              found_in TEXT NOT NULL
                CHECK (found_in IN ('title','excerpt','body','reply','href')),
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              push_status TEXT NOT NULL DEFAULT 'pending'
                CHECK (push_status IN ('pending','pushed','push_failed','handled')),
              pushed_at TEXT,
              claim_status TEXT NOT NULL DEFAULT 'not_attempted'
                CHECK (claim_status IN (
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

            CREATE TABLE IF NOT EXISTS cdkey_manual_claim_queue (
              detection_id INTEGER PRIMARY KEY,
              queued_at TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_cdkey_manual_claim_queue_queued_at
              ON cdkey_manual_claim_queue(queued_at);

            CREATE TABLE IF NOT EXISTS cdkey_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_at TEXT NOT NULL,
              task_key TEXT NOT NULL,
              source_key TEXT NOT NULL,
              collector TEXT NOT NULL CHECK (collector IN ('api', 'gui', 'browser_worker')),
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
        """
        with self._lock:
            self._conn.executescript(ddl)
            self._conn.commit()

    @contextmanager
    def _txn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    # ----- rules -------------------------------------------------------

    def upsert_rule(self, rule: WatchRule, *, event: str = "save") -> int:
        """Insert a rule or update its body if ``name`` already exists.

        Returns the surrogate ``watch_rules.id``. ``rule_hash`` is
        recomputed on every write so a rule editing pass naturally
        invalidates the dedup cache for that rule.
        """
        if event not in {"save", "delete", "rollback"}:
            raise WatchStoreError(f"invalid rule version event: {event!r}")
        rule_hash = compute_rule_hash(rule)
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO watch_rules
                  (name, enabled, source_expr, include_keywords, exclude_keywords,
                   regex_patterns, author_blacklist, threshold, weight, rule_hash,
                   notify_channels, matching_mode, llm_prompt, llm_must_match_keywords,
                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    enabled=excluded.enabled,
                    source_expr=excluded.source_expr,
                    include_keywords=excluded.include_keywords,
                    exclude_keywords=excluded.exclude_keywords,
                    regex_patterns=excluded.regex_patterns,
                    author_blacklist=excluded.author_blacklist,
                    threshold=excluded.threshold,
                    weight=excluded.weight,
                    rule_hash=excluded.rule_hash,
                    notify_channels=excluded.notify_channels,
                    matching_mode=excluded.matching_mode,
                    llm_prompt=excluded.llm_prompt,
                    llm_must_match_keywords=excluded.llm_must_match_keywords,
                    updated_at=excluded.updated_at
                """,
                (
                    rule.name,
                    1 if rule.enabled else 0,
                    rule.source_expr,
                    _json_list(rule.include_keywords),
                    _json_list(rule.exclude_keywords),
                    _json_list(rule.regex_patterns),
                    _json_list(rule.author_blacklist),
                    rule.threshold,
                    rule.weight,
                    rule_hash,
                    _json_list(rule.notify_channels),
                    rule.matching_mode,
                    rule.llm_prompt,
                    1 if rule.llm_must_match_keywords else 0,
                    now,
                    now,
                ),
            )
            self._record_rule_version(conn, rule, event=event, created_at=now)
            if cursor.lastrowid:
                return int(cursor.lastrowid)
            row = conn.execute(
                "SELECT id FROM watch_rules WHERE name = ?", (rule.name,)
            ).fetchone()
            if row is None:
                raise WatchStoreError(
                    f"upsert_rule: failed to resolve id for {rule.name!r}"
                )
            return int(row[0])

    def list_rules(self, *, enabled_only: bool = False) -> List[WatchRule]:
        sql = "SELECT * FROM watch_rules"
        params: Tuple = ()
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY id ASC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_rule(r) for r in rows]

    def get_rule_by_name(self, name: str) -> Optional[WatchRule]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM watch_rules WHERE name = ?", (name,)
            ).fetchone()
        return self._row_to_rule(row) if row else None

    def delete_rule(self, name: str) -> bool:
        with self._txn() as conn:
            row = conn.execute(
                "SELECT * FROM watch_rules WHERE name = ?", (name,)
            ).fetchone()
            if row is not None:
                self._record_rule_version(
                    conn,
                    self._row_to_rule(row),
                    event="delete",
                    created_at=_iso(datetime.now(tz=timezone.utc)),
                )
            cursor = conn.execute(
                "DELETE FROM watch_rules WHERE name = ?", (name,)
            )
        return cursor.rowcount > 0

    # ----- author allowlist -------------------------------------------

    def upsert_author_allowlist_entry(
        self,
        *,
        username: str,
        user_id: int,
        enabled: bool = True,
        note: str = "",
        verified_at: Optional[datetime] = None,
    ) -> int:
        """Insert or update one verified author allowlist identity."""
        clean_username = str(username or "").strip()
        normalized = _normalize_username(clean_username)
        if not clean_username:
            raise WatchStoreError("username is required")
        try:
            clean_user_id = int(user_id)
        except (TypeError, ValueError) as exc:
            raise WatchStoreError("user_id must be positive") from exc
        if clean_user_id <= 0:
            raise WatchStoreError("user_id must be positive")

        now = datetime.now(tz=timezone.utc)
        verified = verified_at or now
        with self._txn() as conn:
            conn.execute(
                """
                INSERT INTO watch_author_allowlist
                  (username, username_normalized, user_id, enabled, note,
                   created_at, updated_at, last_verified_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    username_normalized = excluded.username_normalized,
                    enabled = excluded.enabled,
                    note = excluded.note,
                    updated_at = excluded.updated_at,
                    last_verified_at = excluded.last_verified_at
                """,
                (
                    clean_username,
                    normalized,
                    clean_user_id,
                    1 if enabled else 0,
                    str(note or ""),
                    _iso(now),
                    _iso(now),
                    _iso(verified),
                ),
            )
            row = conn.execute(
                "SELECT id FROM watch_author_allowlist WHERE user_id = ?",
                (clean_user_id,),
            ).fetchone()
            if row is None:
                raise WatchStoreError("author allowlist upsert did not return a row")
            return int(row["id"])

    def update_author_allowlist_entry(
        self,
        entry_id: int,
        *,
        username: Optional[str] = None,
        user_id: Optional[int] = None,
        enabled: Optional[bool] = None,
        note: Optional[str] = None,
        verified_at: Optional[datetime] = None,
    ) -> bool:
        """Update one author allowlist entry by local id."""
        existing = self.get_author_allowlist_entry(entry_id)
        if existing is None:
            return False

        next_username = str(
            existing["username"] if username is None else username
        ).strip()
        if not next_username:
            raise WatchStoreError("username is required")
        try:
            next_user_id = int(existing["user_id"] if user_id is None else user_id)
        except (TypeError, ValueError) as exc:
            raise WatchStoreError("user_id must be positive") from exc
        if next_user_id <= 0:
            raise WatchStoreError("user_id must be positive")

        next_enabled = bool(existing["enabled"] if enabled is None else enabled)
        next_note = str(existing["note"] if note is None else note)
        next_verified = verified_at or _parse_iso_required(existing["last_verified_at"])

        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE watch_author_allowlist
                   SET username = ?,
                       username_normalized = ?,
                       user_id = ?,
                       enabled = ?,
                       note = ?,
                       updated_at = ?,
                       last_verified_at = ?
                 WHERE id = ?
                """,
                (
                    next_username,
                    _normalize_username(next_username),
                    next_user_id,
                    1 if next_enabled else 0,
                    next_note,
                    _iso(datetime.now(tz=timezone.utc)),
                    _iso(next_verified),
                    int(entry_id),
                ),
            )
        return cursor.rowcount > 0

    def list_author_allowlist_entries(
        self,
        *,
        enabled_only: bool = False,
    ) -> List[dict]:
        sql = "SELECT * FROM watch_author_allowlist"
        params: Tuple = ()
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY enabled DESC, username_normalized ASC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_author_allowlist_entry(row) for row in rows]

    def get_author_allowlist_entry(self, entry_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM watch_author_allowlist WHERE id = ?",
                (int(entry_id),),
            ).fetchone()
        return self._row_to_author_allowlist_entry(row) if row else None

    def delete_author_allowlist_entry(self, entry_id: int) -> bool:
        with self._txn() as conn:
            cursor = conn.execute(
                "DELETE FROM watch_author_allowlist WHERE id = ?",
                (int(entry_id),),
            )
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_author_allowlist_entry(row: sqlite3.Row) -> dict:
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "username_normalized": row["username_normalized"],
            "user_id": int(row["user_id"]),
            "enabled": bool(row["enabled"]),
            "note": row["note"] or "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_verified_at": row["last_verified_at"],
        }

    def list_rule_versions(
        self,
        rule_name: str,
        *,
        limit: int = 20,
    ) -> List["WatchRuleVersion"]:
        if not rule_name.strip() or limit <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                  FROM watch_rule_versions
                 WHERE rule_name = ?
              ORDER BY created_at DESC, id DESC
                 LIMIT ?
                """,
                (rule_name, int(limit)),
            ).fetchall()
        return [self._row_to_rule_version(row) for row in rows]

    def list_rule_version_summaries(
        self,
        rule_name: str,
        *,
        limit: int = 20,
    ) -> List["WatchRuleVersionSummary"]:
        """Return version snapshots plus their hit telemetry for compare UI."""
        versions = self.list_rule_versions(rule_name, limit=limit)
        if not versions:
            return []
        summaries: List[WatchRuleVersionSummary] = []
        for version in versions:
            stats = self._rule_hit_stats(compute_rule_hash(version.rule))
            summaries.append(
                WatchRuleVersionSummary(
                    id=version.id,
                    rule_name=version.rule_name,
                    event=version.event,
                    rule=version.rule,
                    created_at=version.created_at,
                    hits_total=stats[0],
                    pending_count=stats[1],
                    notified_count=stats[2],
                    skipped_count=stats[3],
                    last_seen_at=stats[4],
                )
            )
        return summaries

    def rollback_rule_version(self, version_id: int) -> WatchRule:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM watch_rule_versions WHERE id = ?",
                (int(version_id),),
            ).fetchone()
        if row is None:
            raise WatchStoreError(f"unknown rule version id: {version_id!r}")
        version = self._row_to_rule_version(row)
        self.upsert_rule(version.rule, event="rollback")
        return version.rule

    def _record_rule_version(
        self,
        conn: sqlite3.Connection,
        rule: WatchRule,
        *,
        event: str,
        created_at: str,
    ) -> int:
        cursor = conn.execute(
            """
            INSERT INTO watch_rule_versions
              (rule_name, event, snapshot, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                rule.name,
                event,
                _rule_snapshot_json(rule),
                created_at,
            ),
        )
        return int(cursor.lastrowid)

    def _rule_hit_stats(
        self,
        rule_hash: str,
    ) -> tuple[int, int, int, int, Optional[datetime]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(id) AS hits_total,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                    SUM(CASE WHEN status = 'notified' THEN 1 ELSE 0 END) AS notified_count,
                    SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) AS skipped_count,
                    MAX(last_seen_at) AS last_seen_at
                  FROM watch_hits
                 WHERE rule_id = ?
                """,
                (rule_hash,),
            ).fetchone()
        if row is None:
            return 0, 0, 0, 0, None
        return (
            int(row["hits_total"] or 0),
            int(row["pending_count"] or 0),
            int(row["notified_count"] or 0),
            int(row["skipped_count"] or 0),
            _parse_iso(row["last_seen_at"]),
        )

    def _rule_hash_name_map(self) -> dict[str, str]:
        """Map current and historical rule hashes to stable rule names."""
        mapping: dict[str, str] = {}
        with self._lock:
            current_rows = self._conn.execute(
                "SELECT name, rule_hash FROM watch_rules"
            ).fetchall()
            version_rows = self._conn.execute(
                "SELECT rule_name, snapshot FROM watch_rule_versions"
            ).fetchall()
        for row in current_rows:
            mapping[str(row["rule_hash"])] = str(row["name"])
        for row in version_rows:
            try:
                rule_hash = compute_rule_hash(_rule_from_snapshot_json(row["snapshot"]))
            except Exception:  # noqa: BLE001 - ignore corrupt legacy snapshots
                continue
            mapping.setdefault(rule_hash, str(row["rule_name"]))
        return mapping

    def _rule_hashes_for_name(self, rule_name: str) -> tuple[str, ...]:
        clean = rule_name.strip()
        if not clean:
            return ()
        hashes: list[str] = []
        with self._lock:
            current_rows = self._conn.execute(
                "SELECT rule_hash FROM watch_rules WHERE name = ?",
                (clean,),
            ).fetchall()
            version_rows = self._conn.execute(
                "SELECT snapshot FROM watch_rule_versions WHERE rule_name = ?",
                (clean,),
            ).fetchall()
        for row in current_rows:
            value = str(row["rule_hash"])
            if value not in hashes:
                hashes.append(value)
        for row in version_rows:
            try:
                value = compute_rule_hash(_rule_from_snapshot_json(row["snapshot"]))
            except Exception:  # noqa: BLE001 - ignore corrupt legacy snapshots
                continue
            if value not in hashes:
                hashes.append(value)
        return tuple(hashes)

    def _rule_hit_stats_for_hashes(
        self,
        rule_hashes: Sequence[str],
    ) -> tuple[int, int, int, int, Optional[datetime]]:
        hashes = tuple(str(value) for value in rule_hashes if str(value).strip())
        if not hashes:
            return 0, 0, 0, 0, None
        placeholders = ",".join("?" for _ in hashes)
        with self._lock:
            row = self._conn.execute(
                f"""
                SELECT
                    COUNT(id) AS hits_total,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                    SUM(CASE WHEN status = 'notified' THEN 1 ELSE 0 END) AS notified_count,
                    SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) AS skipped_count,
                    MAX(last_seen_at) AS last_seen_at
                  FROM watch_hits
                 WHERE rule_id IN ({placeholders})
                """,
                hashes,
            ).fetchone()
        if row is None:
            return 0, 0, 0, 0, None
        return (
            int(row["hits_total"] or 0),
            int(row["pending_count"] or 0),
            int(row["notified_count"] or 0),
            int(row["skipped_count"] or 0),
            _parse_iso(row["last_seen_at"]),
        )

    @staticmethod
    def _row_to_rule(row: sqlite3.Row) -> WatchRule:
        notify_channels_raw = row["notify_channels"] if "notify_channels" in row.keys() else "[]"
        matching_mode = row["matching_mode"] if "matching_mode" in row.keys() else "keyword"
        llm_prompt = row["llm_prompt"] if "llm_prompt" in row.keys() else None
        llm_must_match_keywords = bool(row["llm_must_match_keywords"]) if "llm_must_match_keywords" in row.keys() else False
        return WatchRule(
            name=row["name"],
            enabled=bool(row["enabled"]),
            source_expr=row["source_expr"],
            include_keywords=_from_json_list(row["include_keywords"]),
            exclude_keywords=_from_json_list(row["exclude_keywords"]),
            regex_patterns=_from_json_list(row["regex_patterns"]),
            author_blacklist=_from_json_list(row["author_blacklist"]),
            threshold=float(row["threshold"]),
            weight=float(row["weight"]),
            notify_channels=_from_json_list(notify_channels_raw or "[]"),
            matching_mode=matching_mode or "keyword",
            llm_prompt=llm_prompt,
            llm_must_match_keywords=llm_must_match_keywords,
        )

    @staticmethod
    def _row_to_rule_version(row: sqlite3.Row) -> "WatchRuleVersion":
        return WatchRuleVersion(
            id=int(row["id"]),
            rule_name=row["rule_name"],
            event=row["event"],
            rule=_rule_from_snapshot_json(row["snapshot"]),
            created_at=_parse_iso_required(row["created_at"]),
        )

    # ----- runs --------------------------------------------------------

    def record_run(self, run: WatchRun) -> int:
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO watch_runs
                    (run_at, source_key, collector, fetched_count, hit_count,
                     notify_count, error)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _iso(run.run_at),
                    run.source_key,
                    run.collector,
                    run.fetched_count,
                    run.hit_count,
                    run.notify_count,
                    run.error,
                ),
            )
        return int(cursor.lastrowid)

    def latest_ok_watch_run_at(self) -> Optional[datetime]:
        """Return ``run_at`` of the most recent error-free run, if any.

        Read-only feed for the Web Admin stall alert (07-26): a stall is
        "the newest successful scan is older than the alert threshold".
        Returns ``None`` when no successful run has ever been recorded so
        cold starts do not raise false alarms.
        """
        with self._lock:
            row = self._conn.execute(
                """
                SELECT run_at
                  FROM watch_runs
                 WHERE error IS NULL OR error = ''
              ORDER BY run_at DESC
                 LIMIT 1
                """
            ).fetchone()
        if row is None:
            return None
        return _parse_iso_required(row["run_at"])

    def list_recent_runs(
        self,
        *,
        source_key: Optional[str] = None,
        limit: int = 50,
    ) -> List[WatchRun]:
        sql = "SELECT * FROM watch_runs"
        params: List = []
        if source_key:
            sql += " WHERE source_key = ?"
            params.append(source_key)
        sql += " ORDER BY run_at DESC LIMIT ?"
        params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_run(r) for r in rows]

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> WatchRun:
        collector = row["collector"]
        if collector not in ("api", "gui", "browser_worker"):
            raise WatchStoreError(f"Unexpected collector value: {collector!r}")
        return WatchRun(
            run_at=_parse_iso_required(row["run_at"]),
            source_key=row["source_key"],
            collector=collector,  # type: ignore[arg-type]
            fetched_count=int(row["fetched_count"]),
            hit_count=int(row["hit_count"]),
            notify_count=int(row["notify_count"]),
            error=row["error"],
        )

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
                "claim_failure_cooldown_minutes": 60,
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
            "claim_failure_cooldown_minutes": int(row["claim_failure_cooldown_minutes"]),
            "dedup_cooldown_hours": int(row["dedup_cooldown_hours"]),
            "risk_acknowledged": bool(row["risk_acknowledged"]),
        }

    def save_cdkey_settings(self, settings: dict) -> dict:
        current = self.get_cdkey_settings()
        merged = {**current, **settings}

        mode = str(merged["mode"])
        if mode not in {"push_only", "auto_claim"}:
            raise WatchStoreError(f"invalid cdkey mode: {mode!r}")

        scan_interval_minutes = int(merged["scan_interval_minutes"])
        claim_delay_seconds_min = int(merged["claim_delay_seconds_min"])
        claim_delay_seconds_max = int(merged["claim_delay_seconds_max"])
        daily_claim_limit = int(merged["daily_claim_limit"])
        claim_failure_cooldown_minutes = int(merged["claim_failure_cooldown_minutes"])
        dedup_cooldown_hours = int(merged["dedup_cooldown_hours"])
        if scan_interval_minutes < 1:
            raise WatchStoreError("cdkey scan_interval_minutes must be >= 1")
        if claim_delay_seconds_min < 0:
            raise WatchStoreError("cdkey claim_delay_seconds_min must be >= 0")
        if claim_delay_seconds_max < 0:
            raise WatchStoreError("cdkey claim_delay_seconds_max must be >= 0")
        if claim_delay_seconds_max < claim_delay_seconds_min:
            raise WatchStoreError("cdkey claim_delay_seconds_max must be >= min")
        if daily_claim_limit < 0:
            raise WatchStoreError("cdkey daily_claim_limit must be >= 0")
        if claim_failure_cooldown_minutes < 0:
            raise WatchStoreError("cdkey claim_failure_cooldown_minutes must be >= 0")
        if dedup_cooldown_hours < 0:
            raise WatchStoreError("cdkey dedup_cooldown_hours must be >= 0")

        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            conn.execute(
                """
                INSERT INTO cdkey_settings
                  (id, enabled, sources, scan_interval_minutes, mode,
                   claim_delay_seconds_min, claim_delay_seconds_max,
                   daily_claim_limit, claim_failure_cooldown_minutes,
                   dedup_cooldown_hours, risk_acknowledged, created_at, updated_at)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    enabled=excluded.enabled,
                    sources=excluded.sources,
                    scan_interval_minutes=excluded.scan_interval_minutes,
                    mode=excluded.mode,
                    claim_delay_seconds_min=excluded.claim_delay_seconds_min,
                    claim_delay_seconds_max=excluded.claim_delay_seconds_max,
                    daily_claim_limit=excluded.daily_claim_limit,
                    claim_failure_cooldown_minutes=excluded.claim_failure_cooldown_minutes,
                    dedup_cooldown_hours=excluded.dedup_cooldown_hours,
                    risk_acknowledged=excluded.risk_acknowledged,
                    updated_at=excluded.updated_at
                """,
                (
                    1 if merged["enabled"] else 0,
                    str(merged["sources"] or "latest"),
                    scan_interval_minutes,
                    mode,
                    claim_delay_seconds_min,
                    claim_delay_seconds_max,
                    daily_claim_limit,
                    claim_failure_cooldown_minutes,
                    dedup_cooldown_hours,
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
        if found_in not in {"title", "excerpt", "body", "reply", "href"}:
            raise WatchStoreError(f"invalid cdkey found_in: {found_in!r}")
        seen = _iso(seen_at)
        with self._txn() as conn:
            existing = conn.execute(
                "SELECT id FROM cdkey_detections WHERE receive_uuid = ?",
                (receive_uuid,),
            ).fetchone()
            inserted = existing is None
            conn.execute(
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
                    seen,
                    seen,
                    seen,
                    seen,
                ),
            )
            row = conn.execute(
                "SELECT id FROM cdkey_detections WHERE receive_uuid = ?",
                (receive_uuid,),
            ).fetchone()
            if row is None:
                raise WatchStoreError("failed to resolve cdkey detection id")
            return int(row["id"]), inserted

    def list_cdkey_detections(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        push_status: str | None = None,
        claim_status: str | None = None,
        source_key: str | None = None,
        query: str | None = None,
    ) -> list[dict]:
        if limit <= 0:
            return []
        where: list[str] = []
        params: list[object] = []
        if push_status:
            where.append("push_status = ?")
            params.append(str(push_status))
        if claim_status:
            where.append("claim_status = ?")
            params.append(str(claim_status))
        if source_key:
            where.append("source_key = ?")
            params.append(str(source_key))
        if query:
            like = f"%{str(query).strip()}%"
            where.append("(topic_title LIKE ? OR receive_uuid LIKE ? OR receive_url LIKE ?)")
            params.extend([like, like, like])
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        params.extend([int(limit), int(offset)])
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT *
                  FROM cdkey_detections
                  {where_sql}
              ORDER BY last_seen_at DESC, id DESC
                 LIMIT ? OFFSET ?
                """,
                tuple(params),
            ).fetchall()
        return [dict(row) for row in rows]

    def cdkey_detection_status_summary(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS detections_total,
                       COUNT(CASE WHEN push_status = 'push_failed' THEN 1 END) AS push_failed,
                       COUNT(CASE WHEN claim_status = 'claim_failed' THEN 1 END) AS claim_failed,
                       COUNT(CASE WHEN claim_status = 'blocked_by_risk_control' THEN 1 END) AS risk_blocked
                  FROM cdkey_detections
                """
            ).fetchone()
        return {
            "detections_total": int(row["detections_total"] or 0) if row else 0,
            "push_failed": int(row["push_failed"] or 0) if row else 0,
            "claim_failed": int(row["claim_failed"] or 0) if row else 0,
            "risk_blocked": int(row["risk_blocked"] or 0) if row else 0,
        }

    def get_cdkey_detection(self, detection_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cdkey_detections WHERE id = ?",
                (int(detection_id),),
            ).fetchone()
        return dict(row) if row is not None else None

    def should_push_cdkey_detection(
        self,
        detection_id: int,
        *,
        now: datetime,
        cooldown_hours: int,
    ) -> bool:
        """Return whether a CDKey detection should be pushed now.

        New detections are pushed by the caller via the ``inserted`` flag.
        Existing detections only repeat-push after the configured cooldown.
        """
        if cooldown_hours <= 0:
            return True
        detection = self.get_cdkey_detection(detection_id)
        if detection is None:
            return False
        pushed_at = _parse_iso(detection.get("pushed_at"))
        if pushed_at is None:
            return True
        anchor = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
        return anchor - pushed_at >= timedelta(hours=int(cooldown_hours))

    def enqueue_cdkey_manual_claim(self, detection_id: int) -> bool:
        now_dt = datetime.now(tz=timezone.utc)
        now = _iso(now_dt)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO cdkey_manual_claim_queue
                  (detection_id, queued_at, created_at)
                VALUES (?, ?, ?)
                """,
                (int(detection_id), now, now),
            )
        queued = cursor.rowcount > 0
        if queued:
            self.record_cdkey_claim_event(
                detection_id=int(detection_id),
                event_type="queued",
                event_at=now_dt,
                source="manual",
                status="queued",
                summary="manual claim queued",
            )
        return queued

    def drain_cdkey_manual_claims(self, *, limit: int = 20) -> list[int]:
        if limit <= 0:
            return []
        with self._txn() as conn:
            rows = conn.execute(
                """
                SELECT detection_id
                  FROM cdkey_manual_claim_queue
              ORDER BY queued_at ASC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            ids = [int(row["detection_id"]) for row in rows]
            if ids:
                conn.executemany(
                    "DELETE FROM cdkey_manual_claim_queue WHERE detection_id = ?",
                    [(detection_id,) for detection_id in ids],
                )
        return ids

    def count_cdkey_manual_claim_queue(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM cdkey_manual_claim_queue"
            ).fetchone()
        return int(row["count"] or 0) if row else 0

    def record_cdkey_claim_event(
        self,
        *,
        detection_id: Optional[int],
        event_type: str,
        event_at: datetime,
        source: str = "auto",
        status: Optional[str] = None,
        summary: str = "",
    ) -> int:
        if source not in {"auto", "manual", "system"}:
            raise WatchStoreError(f"invalid cdkey claim event source: {source!r}")
        when = _iso(event_at)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO cdkey_claim_events
                  (event_at, detection_id, event_type, source, status, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    when,
                    int(detection_id) if detection_id is not None else None,
                    str(event_type),
                    source,
                    status,
                    str(summary or ""),
                    when,
                ),
            )
        return int(cursor.lastrowid)

    def list_recent_cdkey_claim_events(self, *, limit: int = 20) -> list[dict]:
        if limit <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT e.*,
                       d.receive_uuid,
                       d.receive_url,
                       d.topic_title,
                       d.topic_url,
                       d.source_key
                  FROM cdkey_claim_events e
             LEFT JOIN cdkey_detections d ON d.id = e.detection_id
              ORDER BY e.event_at DESC, e.id DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_cdkey_pushed(self, detection_id: int, *, pushed_at: datetime) -> bool:
        when = _iso(pushed_at)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE cdkey_detections
                   SET push_status = 'pushed',
                       pushed_at = ?,
                       error = NULL,
                       updated_at = ?
                 WHERE id = ?
                """,
                (when, when, int(detection_id)),
            )
        return cursor.rowcount > 0

    def mark_cdkey_push_failed(self, detection_id: int, *, error: str) -> bool:
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE cdkey_detections
                   SET push_status = 'push_failed',
                       error = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (str(error), now, int(detection_id)),
            )
        return cursor.rowcount > 0

    def mark_cdkey_claim_status(
        self,
        detection_id: int,
        *,
        status: str,
        attempted_at: datetime,
        result_summary: str = "",
    ) -> bool:
        valid_statuses = {
            "not_attempted",
            "claim_pending",
            "claimed",
            "claim_failed",
            "expired_or_unavailable",
            "duplicate_or_already_claimed",
            "blocked_by_risk_control",
        }
        if status not in valid_statuses:
            raise WatchStoreError(f"invalid cdkey claim status: {status!r}")
        when = _iso(attempted_at)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE cdkey_detections
                   SET claim_status = ?,
                       claim_attempted_at = ?,
                       claim_result_summary = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (status, when, result_summary, when, int(detection_id)),
            )
        return cursor.rowcount > 0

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
        if collector not in {"api", "gui", "browser_worker"}:
            raise WatchStoreError(f"invalid cdkey collector: {collector!r}")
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

    def list_recent_cdkey_runs(self, *, limit: int = 20) -> list[dict]:
        if limit <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                  FROM cdkey_runs
              ORDER BY run_at DESC, id DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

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

    def count_cdkey_claimed_today(self, *, now: datetime) -> int:
        anchor = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
        start = anchor.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS claimed_count
                  FROM cdkey_detections
                 WHERE claim_status = 'claimed'
                   AND claim_attempted_at >= ?
                   AND claim_attempted_at < ?
                """,
                (_iso(start), _iso(end)),
            ).fetchone()
        return int(row["claimed_count"] or 0) if row else 0

    # ----- items -------------------------------------------------------

    def upsert_item(self, item: WatchItem) -> int:
        """Insert or refresh a candidate topic.

        Existing rows (matched on ``(source_key, topic_id, url_normalized)``)
        get their last_seen_at, score, matched_rules, title, excerpt
        and author updated; first_seen_at is preserved.
        """
        ids = self.bulk_upsert_items((item,))
        return ids[0]

    def bulk_upsert_items(self, items: Iterable[WatchItem]) -> List[int]:
        ids: List[int] = []
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            for item in items:
                url_norm = normalize_url(item.url)
                conn.execute(
                    """
                    INSERT INTO watch_items
                      (topic_id, source_key, title, url, url_normalized,
                       author, created_at, excerpt, matched_rules, score,
                       first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_key, topic_id, url_normalized) DO UPDATE SET
                        title=excluded.title,
                        author=excluded.author,
                        excerpt=excluded.excerpt,
                        matched_rules=excluded.matched_rules,
                        score=excluded.score,
                        last_seen_at=excluded.last_seen_at
                    """,
                    (
                        item.topic_id,
                        item.source_key,
                        item.title,
                        item.url,
                        url_norm,
                        item.author,
                        _iso(item.created_at),
                        item.excerpt,
                        _json_list(item.matched_rules),
                        item.score,
                        now,
                        now,
                    ),
                )
                row = conn.execute(
                    """
                    SELECT id FROM watch_items
                    WHERE source_key = ? AND topic_id = ? AND url_normalized = ?
                    """,
                    (item.source_key, item.topic_id, url_norm),
                ).fetchone()
                if row is None:
                    raise WatchStoreError(
                        "bulk_upsert_items: failed to resolve id after insert"
                    )
                ids.append(int(row[0]))
        return ids

    def get_item(self, item_id: int) -> Optional[WatchItem]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM watch_items WHERE id = ?", (item_id,)
            ).fetchone()
        return self._row_to_item(row) if row else None

    def list_items_for_source(
        self,
        source_key: str,
        *,
        limit: int = 100,
    ) -> List[WatchItem]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM watch_items
                WHERE source_key = ?
                ORDER BY last_seen_at DESC
                LIMIT ?
                """,
                (source_key, int(limit)),
            ).fetchall()
        return [self._row_to_item(r) for r in rows]

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> WatchItem:
        return WatchItem(
            topic_id=int(row["topic_id"]),
            source_key=row["source_key"],
            title=row["title"],
            url=row["url"],
            author=row["author"] or "",
            created_at=_parse_iso_required(row["created_at"]),
            excerpt=row["excerpt"] or "",
            matched_rules=_from_json_list(row["matched_rules"]),
            score=float(row["score"]),
        )

    # ----- hits --------------------------------------------------------

    def record_hit(
        self,
        verdict: DedupVerdict,
        *,
        item_id: int,
        score: float = 0.0,
        reasons: Sequence[str] = (),
        status: WatchHitStatus = "pending",
        notified_at: Optional[datetime] = None,
    ) -> int:
        """Persist a dedup verdict as a (possibly upserted) hit row.

        - ``DedupAction.NEW``      → INSERT a fresh row.
        - ``DedupAction.REFRESH``  → UPDATE last_seen_at + caller-provided
                                     status. The default remains
                                     ``pending`` so ordinary refreshes can be
                                     picked up by the next batch push, while
                                     LLM-rejected refreshes can be persisted as
                                     ``skipped``.
        - ``DedupAction.SUPPRESS`` → still UPSERT last_seen_at so the
                                     row reflects the latest sighting,
                                     but caller should not push.
        """
        rows = self.bulk_record_hits(
            [(verdict, item_id, score, tuple(reasons), status, notified_at)]
        )
        return rows[0]

    def bulk_record_hits(
        self,
        rows: Iterable[
            Tuple[
                DedupVerdict,
                int,
                float,
                Tuple[str, ...],
                WatchHitStatus,
                Optional[datetime],
            ]
        ],
    ) -> List[int]:
        ids: List[int] = []
        with self._txn() as conn:
            for verdict, item_id, score, reasons, status, notified_at in rows:
                if status not in ("pending", "notified", "skipped"):
                    raise WatchStoreError(f"invalid hit status: {status!r}")
                # On NEW we insert; otherwise we upsert (REFRESH /
                # SUPPRESS both update last_seen_at).
                if verdict.action == DedupAction.NEW:
                    cursor = conn.execute(
                        """
                        INSERT INTO watch_hits
                          (item_id, rule_id, dedup_key, first_seen_at,
                           last_seen_at, status, notified_at, score, reasons)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(dedup_key) DO UPDATE SET
                            last_seen_at=excluded.last_seen_at,
                            status=excluded.status,
                            notified_at=excluded.notified_at,
                            score=excluded.score,
                            reasons=excluded.reasons
                        """,
                        (
                            item_id,
                            verdict.rule_hash,
                            verdict.dedup_key,
                            _iso(verdict.first_seen_at),
                            _iso(verdict.last_seen_at),
                            status,
                            _iso(notified_at) if notified_at else None,
                            score,
                            _json_list(reasons),
                        ),
                    )
                else:
                    # REFRESH or SUPPRESS — keep first_seen_at, refresh
                    # last_seen_at + score + reasons. REFRESH applies
                    # the caller-provided status (default: pending);
                    # SUPPRESS leaves status alone.
                    if verdict.action == DedupAction.REFRESH:
                        conn.execute(
                            """
                            UPDATE watch_hits
                               SET last_seen_at = ?,
                                   status = ?,
                                   notified_at = ?,
                                   score = ?,
                                   reasons = ?
                             WHERE dedup_key = ?
                            """,
                            (
                                _iso(verdict.last_seen_at),
                                status,
                                _iso(notified_at) if notified_at else None,
                                score,
                                _json_list(reasons),
                                verdict.dedup_key,
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE watch_hits
                               SET last_seen_at = ?,
                                   score = ?,
                                   reasons = ?
                             WHERE dedup_key = ?
                            """,
                            (
                                _iso(verdict.last_seen_at),
                                score,
                                _json_list(reasons),
                                verdict.dedup_key,
                            ),
                        )
                    cursor = conn.execute(
                        "SELECT id FROM watch_hits WHERE dedup_key = ?",
                        (verdict.dedup_key,),
                    )
                    fetched = cursor.fetchone()
                    if fetched is None:
                        # First-ever sighting for SUPPRESS / REFRESH (rare
                        # but possible if the in-memory dedup state is
                        # rehydrated from somewhere lossy).
                        # For SUPPRESS, force status to 'skipped' so the
                        # batch sweep does not pick it up for dispatch.
                        insert_status = (
                            "skipped"
                            if verdict.action == DedupAction.SUPPRESS
                            else status
                        )
                        cursor = conn.execute(
                            """
                            INSERT INTO watch_hits
                              (item_id, rule_id, dedup_key, first_seen_at,
                               last_seen_at, status, notified_at, score, reasons)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                item_id,
                                verdict.rule_hash,
                                verdict.dedup_key,
                                _iso(verdict.first_seen_at),
                                _iso(verdict.last_seen_at),
                                insert_status,
                                _iso(notified_at) if notified_at else None,
                                score,
                                _json_list(reasons),
                            ),
                        )

                row = conn.execute(
                    "SELECT id FROM watch_hits WHERE dedup_key = ?",
                    (verdict.dedup_key,),
                ).fetchone()
                if row is None:
                    raise WatchStoreError(
                        f"bulk_record_hits: missing row for {verdict.dedup_key!r}"
                    )
                ids.append(int(row[0]))
        return ids

    def list_pending_hits(self, *, limit: int = 100) -> List[Tuple[WatchHit, WatchItem]]:
        """Return pending hits paired with their item, oldest first.

        ``WatchHit.item_id`` is the surrogate watch_items.id (not
        topic_id); the runner / notifier uses the paired item to
        render push payloads.
        """
        rows = self._fetch_pending_rows(limit=limit)
        return [(hit, item) for _hit_id, hit, item, _score, _reasons in rows]

    def list_pending_hit_dispatch_rows(
        self, *, limit: int = 100
    ) -> List[Tuple[int, WatchHit, WatchItem, float, Tuple[str, ...]]]:
        """Return pending hits with their surrogate id + score + reasons.

        Public dispatch-friendly view for the push strategy (P2-4):
        every tuple is ``(hit_id, hit, item, score, reasons)``. We expose
        ``hit_id`` here because ``WatchHit`` does not carry it (the
        dataclass mirrors the in-memory contract from P0-2 / P1-5).
        Callers feed ``hit_id`` straight to ``mark_hit_notified``.
        """
        return self._fetch_pending_rows(limit=limit)

    def _fetch_pending_rows(
        self, *, limit: int
    ) -> List[Tuple[int, WatchHit, WatchItem, float, Tuple[str, ...]]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT h.id            AS h_id,
                       h.item_id       AS h_item_id,
                       h.rule_id       AS h_rule_id,
                       h.first_seen_at AS h_first_seen_at,
                       h.last_seen_at  AS h_last_seen_at,
                       h.status        AS h_status,
                       h.notified_at   AS h_notified_at,
                       h.judge_status  AS h_judge_status,
                       h.score         AS h_score,
                       h.reasons       AS h_reasons,
                       i.topic_id      AS i_topic_id,
                       i.source_key    AS i_source_key,
                       i.title         AS i_title,
                       i.url           AS i_url,
                       i.author        AS i_author,
                       i.created_at    AS i_created_at,
                       i.excerpt       AS i_excerpt,
                       i.matched_rules AS i_matched_rules,
                       i.score         AS i_score
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
                 WHERE h.status = 'pending'
                 ORDER BY h.last_seen_at ASC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        out: List[Tuple[int, WatchHit, WatchItem, float, Tuple[str, ...]]] = []
        for row in rows:
            hit = WatchHit(
                item_id=int(row["h_item_id"]),
                rule_id=row["h_rule_id"],
                first_seen_at=_parse_iso_required(row["h_first_seen_at"]),
                last_seen_at=_parse_iso_required(row["h_last_seen_at"]),
                status=row["h_status"],  # type: ignore[arg-type]
                notified_at=_parse_iso(row["h_notified_at"]),
                judge_status=row["h_judge_status"],
            )
            item = WatchItem(
                topic_id=int(row["i_topic_id"]),
                source_key=row["i_source_key"],
                title=row["i_title"],
                url=row["i_url"],
                author=row["i_author"] or "",
                created_at=_parse_iso_required(row["i_created_at"]),
                excerpt=row["i_excerpt"] or "",
                matched_rules=_from_json_list(row["i_matched_rules"]),
                score=float(row["i_score"]),
            )
            out.append((
                int(row["h_id"]),
                hit,
                item,
                float(row["h_score"]),
                _from_json_list(row["h_reasons"]),
            ))
        return out

    def mark_hit_notified(
        self,
        hit_id: int,
        *,
        notified_at: Optional[datetime] = None,
    ) -> bool:
        when = notified_at or datetime.now(tz=timezone.utc)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE watch_hits
                   SET status = 'notified',
                       notified_at = ?
                 WHERE id = ?
                """,
                (_iso(when), hit_id),
            )
        return cursor.rowcount > 0

    def mark_hit_skipped(self, hit_id: int) -> bool:
        with self._txn() as conn:
            cursor = conn.execute(
                "UPDATE watch_hits SET status = 'skipped' WHERE id = ?",
                (hit_id,),
            )
        return cursor.rowcount > 0

    def mark_hit_pending(self, hit_id: int) -> bool:
        """Set a hit's status back to ``pending`` so the next batch flush retries it.

        Used by ``POST /watch/hits/{id}/repush``. ``notified_at`` is
        cleared so the push log treats the re-push as a fresh event.
        """
        with self._txn() as conn:
            cursor = conn.execute(
                "UPDATE watch_hits SET status = 'pending', notified_at = NULL WHERE id = ?",
                (hit_id,),
            )
        return cursor.rowcount > 0

    def set_hit_judge_status(
        self,
        hit_id: int,
        *,
        status: str,
        confidence: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Persist the LLM judge verdict for a hit.

        ``status`` is a short tag like ``approved``, ``rejected``,
        ``skipped_no_content``, ``fail_open_timeout``. Callers should
        treat unknown values as opaque so the column can evolve without
        a schema change.
        """
        with self._txn() as conn:
            cursor = conn.execute(
                """
                UPDATE watch_hits
                   SET judge_status = ?,
                       judge_confidence = ?,
                       judge_reason = ?
                 WHERE id = ?
                """,
                (status, confidence, reason, hit_id),
            )
        return cursor.rowcount > 0

    def get_hit_detail(self, hit_id: int) -> Optional[dict]:
        """Return a full hit row joined with rule + item for /watch/hits/{id}.

        Returns ``None`` when the hit row does not exist. The dict is
        intentionally shaped for direct JSON serialisation in the API
        layer — Pydantic models do the final coercion.
        """
        rule_names = self._rule_hash_name_map()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT h.id              AS h_id,
                       h.item_id         AS h_item_id,
                       h.rule_id         AS h_rule_id,
                       h.first_seen_at   AS h_first_seen_at,
                       h.last_seen_at    AS h_last_seen_at,
                       h.status          AS h_status,
                       h.notified_at     AS h_notified_at,
                       h.score           AS h_score,
                       h.reasons         AS h_reasons,
                       h.judge_status    AS h_judge_status,
                       h.judge_confidence AS h_judge_confidence,
                       h.judge_reason    AS h_judge_reason,
                       i.topic_id        AS i_topic_id,
                       i.source_key      AS i_source_key,
                       i.title           AS i_title,
                       i.url             AS i_url,
                       i.author          AS i_author,
                       i.excerpt         AS i_excerpt
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
                 WHERE h.id = ?
                """,
                (int(hit_id),),
            ).fetchone()
        if row is None:
            return None
        try:
            reasons = json.loads(row["h_reasons"]) if row["h_reasons"] else []
        except Exception:  # noqa: BLE001
            reasons = []
        return {
            "id": int(row["h_id"]),
            "rule_name": rule_names.get(str(row["h_rule_id"]), ""),
            "rule_hash": row["h_rule_id"],
            "topic_id": int(row["i_topic_id"]),
            "source_key": row["i_source_key"],
            "title": row["i_title"],
            "url": row["i_url"],
            "author": row["i_author"],
            "excerpt": row["i_excerpt"],
            "first_seen_at": str(row["h_first_seen_at"]),
            "last_seen_at": str(row["h_last_seen_at"]),
            "status": str(row["h_status"]),
            "notified_at": None if row["h_notified_at"] is None else str(row["h_notified_at"]),
            "score": float(row["h_score"] or 0.0),
            "reasons": reasons,
            "judge_status": None if row["h_judge_status"] is None else str(row["h_judge_status"]),
            "judge_confidence": None if row["h_judge_confidence"] is None else float(row["h_judge_confidence"]),
            "judge_reason": None if row["h_judge_reason"] is None else str(row["h_judge_reason"]),
        }

    def upsert_hit_feedback(
        self,
        *,
        hit_id: int,
        user: str,
        label: str,
        note: Optional[str] = None,
    ) -> dict:
        """Insert or update (hit_id, user) feedback row.

        Each user has at most one feedback per hit; re-submitting
        overwrites the previous label / note.
        """
        if label not in ("good", "bad"):
            raise ValueError("label must be 'good' or 'bad'")
        with self._txn() as conn:
            conn.execute(
                """
                INSERT INTO web_admin_hit_feedback (hit_id, user, label, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(hit_id, user) DO UPDATE SET
                    label = excluded.label,
                    note = excluded.note,
                    created_at = excluded.created_at
                """,
                (
                    int(hit_id),
                    str(user),
                    label,
                    note,
                    datetime.now(tz=timezone.utc).isoformat(),
                ),
            )
        return {"hit_id": int(hit_id), "user": user, "label": label, "note": note}

    def list_hit_feedback(self, hit_id: int) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT hit_id, user, label, note, created_at
                  FROM web_admin_hit_feedback
                 WHERE hit_id = ?
              ORDER BY created_at DESC
                """,
                (int(hit_id),),
            ).fetchall()
        return [
            {
                "hit_id": int(r["hit_id"]),
                "user": r["user"],
                "label": r["label"],
                "note": r["note"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def keyword_feedback_summary(
        self,
        *,
        limit: int = 20,
        rule_name: str | None = None,
        source_key: str | None = None,
        judge_status: str | None = None,
        false_negative_limit: int = 10,
    ) -> dict:
        rule_names = self._rule_hash_name_map()
        hit_where: list[str] = []
        hit_params: list[object] = []
        rule_hashes: list[str] = []
        if rule_name:
            rule_hashes = self._rule_hashes_for_name(rule_name)
            if not rule_hashes:
                hit_where.append("1 = 0")
            else:
                hit_where.append(
                    f"h.rule_id IN ({','.join('?' for _ in rule_hashes)})"
                )
                hit_params.extend(rule_hashes)
        if source_key:
            hit_where.append("i.source_key = ?")
            hit_params.append(source_key)
        if judge_status:
            hit_where.append("h.judge_status = ?")
            hit_params.append(judge_status)
        hit_where_sql = f"WHERE {' AND '.join(hit_where)}" if hit_where else ""
        unreviewed_where_sql = (
            f"{hit_where_sql} AND NOT EXISTS ("
            if hit_where_sql
            else "WHERE NOT EXISTS ("
        )
        with self._lock:
            counts = self._conn.execute(
                f"""
                SELECT COUNT(DISTINCT CASE WHEN f.label = 'good' THEN h.id END) AS good,
                       COUNT(DISTINCT CASE WHEN f.label = 'bad' THEN h.id END) AS bad,
                       COUNT(DISTINCT CASE WHEN f.hit_id IS NULL THEN h.id END) AS unreviewed
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
             LEFT JOIN web_admin_hit_feedback f ON f.hit_id = h.id
                  {hit_where_sql}
                """,
                tuple(hit_params),
            ).fetchone()
            rows = self._conn.execute(
                f"""
                SELECT h.id,
                       h.rule_id,
                       i.topic_id,
                       i.source_key,
                       i.title,
                       h.last_seen_at,
                       h.judge_status
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
                  {unreviewed_where_sql}
                       SELECT 1
                         FROM web_admin_hit_feedback f
                        WHERE f.hit_id = h.id
                 )
              ORDER BY h.last_seen_at DESC, h.id DESC
                 LIMIT ?
                """,
                (*hit_params, int(max(0, limit))),
            ).fetchall()
            observation_where = [
                "("
                "stage = 'unmatched_sample' "
                "OR stage = 'llm_rejected' "
                "OR semantic_status = 'rejected'"
                ")"
            ]
            observation_params: list[object] = []
            if rule_name:
                observation_where.append("rule_name = ?")
                observation_params.append(rule_name)
            if source_key:
                observation_where.append("source_key = ?")
                observation_params.append(source_key)
            observation_rows = self._conn.execute(
                f"""
                SELECT id, created_at, source_key, topic_id, title, stage,
                       disposition, rule_name, semantic_status
                  FROM watch_eval_observations
                 WHERE {' AND '.join(observation_where)}
              ORDER BY created_at DESC, id DESC
                 LIMIT ?
                """,
                (*observation_params, int(max(0, false_negative_limit))),
            ).fetchall()
        return {
            "good": int(counts["good"] or 0) if counts else 0,
            "bad": int(counts["bad"] or 0) if counts else 0,
            "unreviewed": int(counts["unreviewed"] or 0) if counts else 0,
            "unreviewed_hits": [
                {
                    "id": int(row["id"]),
                    "rule_name": rule_names.get(str(row["rule_id"]), ""),
                    "topic_id": int(row["topic_id"]),
                    "source_key": str(row["source_key"]),
                    "title": str(row["title"]),
                    "last_seen_at": str(row["last_seen_at"]),
                    "judge_status": (
                        None if row["judge_status"] is None else str(row["judge_status"])
                    ),
                }
                for row in rows
            ],
            "false_negative_candidates": [
                {
                    "id": int(row["id"]),
                    "created_at": str(row["created_at"]),
                    "source_key": str(row["source_key"]),
                    "topic_id": int(row["topic_id"]),
                    "title": str(row["title"]),
                    "stage": str(row["stage"]),
                    "disposition": str(row["disposition"]),
                    "rule_name": None if row["rule_name"] is None else str(row["rule_name"]),
                    "semantic_status": (
                        None
                        if row["semantic_status"] is None
                        else str(row["semantic_status"])
                    ),
                }
                for row in observation_rows
            ],
        }

    # ----- eval observations ------------------------------------------

    def record_eval_observation(self, observation: WatchEvalObservation) -> int:
        return self.bulk_record_eval_observations((observation,))[0]

    def bulk_record_eval_observations(
        self, observations: Iterable[WatchEvalObservation]
    ) -> List[int]:
        ids: List[int] = []
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            for obs in observations:
                url_norm = normalize_url(obs.url)
                key = _observation_key(obs)
                conn.execute(
                    """
                    INSERT INTO watch_eval_observations
                      (observation_key, created_at, source_key, topic_id, url,
                       url_normalized, title, excerpt, stage, disposition,
                       rule_name, rule_hash, content_preview, content_hash,
                       first_pass_score, second_pass_score, matched_rules, reasons,
                       semantic_status, semantic_confidence, semantic_reason)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(observation_key) DO UPDATE SET
                        created_at=excluded.created_at,
                        title=excluded.title,
                        excerpt=excluded.excerpt,
                        disposition=excluded.disposition,
                        content_preview=excluded.content_preview,
                        content_hash=excluded.content_hash,
                        first_pass_score=excluded.first_pass_score,
                        second_pass_score=excluded.second_pass_score,
                        matched_rules=excluded.matched_rules,
                        reasons=excluded.reasons,
                        semantic_status=excluded.semantic_status,
                        semantic_confidence=excluded.semantic_confidence,
                        semantic_reason=excluded.semantic_reason
                    """,
                    (
                        key,
                        now,
                        obs.source_key,
                        obs.topic_id,
                        obs.url,
                        url_norm,
                        obs.title,
                        obs.excerpt,
                        obs.stage,
                        obs.disposition,
                        obs.rule_name,
                        obs.rule_hash,
                        obs.content_preview,
                        obs.content_hash,
                        obs.first_pass_score,
                        obs.second_pass_score,
                        _json_list(obs.matched_rules),
                        _json_list(obs.reasons),
                        obs.semantic_status,
                        obs.semantic_confidence,
                        obs.semantic_reason,
                    ),
                )
                row = conn.execute(
                    "SELECT id FROM watch_eval_observations WHERE observation_key = ?",
                    (key,),
                ).fetchone()
                if row is None:
                    raise WatchStoreError("failed to resolve eval observation id")
                ids.append(int(row[0]))
        return ids

    def list_eval_observations(
        self,
        *,
        stage: Optional[str] = None,
        source_key: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        clauses: list[str] = []
        params: list = []
        if stage:
            clauses.append("stage = ?")
            params.append(stage)
        if source_key:
            clauses.append("source_key = ?")
            params.append(source_key)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        sql = (
            "SELECT * FROM watch_eval_observations"
            + where
            + " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        )
        params.extend([int(limit), int(offset)])
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_eval_observation(row) for row in rows]

    def upsert_eval_feedback(
        self,
        *,
        observation_id: int,
        user: str,
        label: str,
        note: Optional[str] = None,
    ) -> dict:
        clean_label = validate_feedback_label(label)
        clean_user = str(user or "").strip()
        if not clean_user:
            raise ValueError("user is required")
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            existing = conn.execute(
                "SELECT id FROM watch_eval_observations WHERE id = ?",
                (int(observation_id),),
            ).fetchone()
            if existing is None:
                raise ValueError(f"Eval observation {observation_id} not found")
            conn.execute(
                """
                INSERT INTO watch_eval_feedback
                  (observation_id, user, label, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(observation_id, user) DO UPDATE SET
                    label=excluded.label,
                    note=excluded.note,
                    created_at=excluded.created_at
                """,
                (int(observation_id), clean_user, clean_label, note, now),
            )
        return self.list_eval_feedback(int(observation_id), user=clean_user)[0]

    def list_eval_feedback(
        self, observation_id: int, *, user: Optional[str] = None
    ) -> list[dict]:
        sql = "SELECT * FROM watch_eval_feedback WHERE observation_id = ?"
        params: list = [int(observation_id)]
        if user:
            sql += " AND user = ?"
            params.append(user)
        sql += " ORDER BY created_at DESC"
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _row_to_eval_observation(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["matched_rules"] = list(_from_json_list(row["matched_rules"]))
        data["reasons"] = list(_from_json_list(row["reasons"]))
        return data

    def get_hit_by_dedup_key(self, dedup_key: str) -> Optional[WatchHit]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM watch_hits WHERE dedup_key = ?", (dedup_key,)
            ).fetchone()
        if row is None:
            return None
        return WatchHit(
            item_id=int(row["item_id"]),
            rule_id=row["rule_id"],
            first_seen_at=_parse_iso_required(row["first_seen_at"]),
            last_seen_at=_parse_iso_required(row["last_seen_at"]),
            status=row["status"],  # type: ignore[arg-type]
            notified_at=_parse_iso(row["notified_at"]),
            judge_status=row["judge_status"],
        )

    def list_dedup_state(
        self,
        *,
        seen_since: Optional[datetime] = None,
        limit: Optional[int] = None,
    ) -> List[Tuple[str, datetime, datetime]]:
        """Return persisted dedup windows keyed by ``dedup_key``.

        Used to rehydrate the in-memory :class:`Deduplicator` after a
        process restart so recent notifications are still suppressed
        within the cooldown window.
        """
        query = """
            SELECT dedup_key, first_seen_at, last_seen_at
              FROM watch_hits
        """
        params: list[object] = []
        if seen_since is not None:
            query += " WHERE last_seen_at >= ?"
            params.append(_iso(seen_since))
        query += " ORDER BY last_seen_at DESC, id DESC"
        if limit is not None:
            if limit <= 0:
                return []
            query += " LIMIT ?"
            params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(query, tuple(params)).fetchall()
        return [
            (
                str(row["dedup_key"]),
                _parse_iso_required(row["first_seen_at"]),
                _parse_iso_required(row["last_seen_at"]),
            )
            for row in rows
            if str(row["dedup_key"]).strip()
        ]

    # ----- status summary (P3-3) ---------------------------------------

    def summarize_status(self) -> "WatchStatusSummary":
        """Single-query snapshot for the GUI status panel.

        The watch tab polls this on a 3-second cadence (P3-3); keeping
        the SQL local and bundling the three counts under one lock
        acquisition is cheaper than three round-trips and avoids
        torn reads (e.g. a hit moving from pending → notified between
        two queries).
        """
        with self._lock:
            cur = self._conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM watch_hits)                              AS hits_total,
                    (SELECT COUNT(*) FROM watch_hits WHERE status = 'pending')     AS pending_count,
                    (SELECT COUNT(*) FROM watch_rules WHERE enabled = 1)           AS active_rules
                """
            )
            row = cur.fetchone()
            run_row = self._conn.execute(
                """
                SELECT run_at, source_key, error
                  FROM watch_runs
              ORDER BY run_at DESC
                 LIMIT 1
                """
            ).fetchone()
        last_run_at: Optional[datetime] = None
        last_source: Optional[str] = None
        last_error: Optional[str] = None
        if run_row is not None:
            last_run_at = _parse_iso_required(run_row["run_at"])
            last_source = run_row["source_key"]
            last_error = run_row["error"]
        return WatchStatusSummary(
            hits_total=int(row["hits_total"]) if row else 0,
            pending_count=int(row["pending_count"]) if row else 0,
            active_rule_count=int(row["active_rules"]) if row else 0,
            last_run_at=last_run_at,
            last_run_source=last_source,
            last_run_error=last_error,
        )

    def list_rule_summaries(
        self,
        *,
        limit: Optional[int] = 10,
    ) -> List["WatchRuleSummary"]:
        """Return per-rule hit counts for the watch tab statistics panel.

        The query is ordered by total hits, then pending hits, so the
        UI can surface noisy rules first without any extra sorting
        logic in Tk.
        """
        with self._lock:
            query = """
                SELECT name, enabled, source_expr, updated_at
                  FROM watch_rules
                 ORDER BY updated_at DESC, name ASC
            """
            if limit is not None:
                if limit <= 0:
                    return []
            rows = self._conn.execute(query).fetchall()
        summaries: List[WatchRuleSummary] = []
        for row in rows:
            stats = self._rule_hit_stats_for_hashes(
                self._rule_hashes_for_name(str(row["name"]))
            )
            summaries.append(
                WatchRuleSummary(
                    rule_name=row["name"],
                    enabled=bool(row["enabled"]),
                    source_expr=row["source_expr"],
                    hits_total=stats[0],
                    pending_count=stats[1],
                    notified_count=stats[2],
                    skipped_count=stats[3],
                    last_seen_at=stats[4],
                )
            )
        epoch = datetime.min.replace(tzinfo=timezone.utc)
        summaries.sort(
            key=lambda item: (
                -item.hits_total,
                -item.pending_count,
                -(item.last_seen_at or epoch).timestamp(),
                item.rule_name,
            )
        )
        return summaries if limit is None else summaries[: int(limit)]

    def list_recent_hit_titles(
        self,
        rule_name: str,
        *,
        limit: int = 30,
    ) -> List[str]:
        """Return recent hit titles for a named rule.

        Used by the watch tab's heuristic "suggest exclude keywords"
        helper so the UI can look at real hit titles instead of trying
        to guess from the rule text alone.
        """
        if not rule_name.strip() or limit <= 0:
            return []
        rule_hashes = self._rule_hashes_for_name(rule_name)
        if not rule_hashes:
            return []
        placeholders = ",".join("?" for _ in rule_hashes)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT i.title
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
                 WHERE h.rule_id IN ({placeholders})
              ORDER BY h.last_seen_at DESC, h.id DESC
                 LIMIT ?
                """,
                (*rule_hashes, int(limit)),
            ).fetchall()
        return [str(row["title"]) for row in rows if str(row["title"]).strip()]

    def list_recent_hits_with_details(
        self, *, limit: int = 50, offset: int = 0
    ) -> List[dict]:
        """Return recent hits with rule name, item title, score, status."""
        rule_names = self._rule_hash_name_map()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT h.id AS id,
                       h.rule_id,
                       i.topic_id,
                       i.source_key,
                       i.title,
                       h.first_seen_at,
                       h.last_seen_at,
                       h.status,
                       h.score,
                       h.judge_status
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
              ORDER BY h.last_seen_at DESC, h.id DESC
                 LIMIT ? OFFSET ?
                """,
                (int(limit), int(offset)),
            ).fetchall()
        return [
            {
                "rule_name": rule_names.get(str(row["rule_id"]), ""),
                "id": int(row["id"]),
                "topic_id": int(row["topic_id"]),
                "source_key": str(row["source_key"]),
                "title": str(row["title"]),
                "first_seen_at": str(row["first_seen_at"]),
                "last_seen_at": str(row["last_seen_at"]),
                "status": str(row["status"]),
                "score": float(row["score"]) if row["score"] is not None else 0.0,
                "judge_status": None if row["judge_status"] is None else str(row["judge_status"]),
            }
            for row in rows
        ]

    def count_hits(self) -> int:
        """Return total number of hits (for pagination)."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS cnt
                  FROM watch_hits
                """
            ).fetchone()
        return int(row["cnt"]) if row else 0


# ---------------------------------------------------------------------------
# Read models exposed to higher layers (GUI status panel, dispatcher).
# ---------------------------------------------------------------------------


from dataclasses import dataclass as _dataclass  # noqa: E402  (avoid name shadow above)


@_dataclass(frozen=True)
class WatchStatusSummary:
    """Aggregate snapshot rendered by the watch GUI status panel.

    Returned by :meth:`WatchStore.summarize_status`. Frozen so the
    polling loop can compare two summaries by equality before re-rendering
    if it ever wants to skip redundant Tk updates.
    """

    hits_total: int
    pending_count: int
    active_rule_count: int
    last_run_at: Optional[datetime]
    last_run_source: Optional[str]
    last_run_error: Optional[str]


@_dataclass(frozen=True)
class WatchRuleSummary:
    """Aggregate per-rule hit counts for the watch GUI statistics panel."""

    rule_name: str
    enabled: bool
    source_expr: str
    hits_total: int
    pending_count: int
    notified_count: int
    skipped_count: int
    last_seen_at: Optional[datetime]


@_dataclass(frozen=True)
class WatchRuleVersion:
    """Immutable snapshot row used by the rule history / rollback UI."""

    id: int
    rule_name: str
    event: str
    rule: WatchRule
    created_at: datetime


@_dataclass(frozen=True)
class WatchRuleVersionSummary:
    """Rule version snapshot augmented with hit telemetry."""

    id: int
    rule_name: str
    event: str
    rule: WatchRule
    created_at: datetime
    hits_total: int
    pending_count: int
    notified_count: int
    skipped_count: int
    last_seen_at: Optional[datetime]


__all__ = [
    "WatchRuleVersion",
    "WatchRuleSummary",
    "WatchRuleVersionSummary",
    "WatchStatusSummary",
    "WatchStore",
    "WatchStoreError",
]
