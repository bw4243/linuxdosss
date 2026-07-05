"""Facade for AI-reply decision/draft persistence.

GUI and ``AIReplyManager`` should use this module instead of reaching
into ``storage.py``'s SQLite-specific module functions directly. The
facade currently delegates to those functions; future work can swap in
``storage_factory.create_storage()`` without touching callers.

Key invariant owned here: ``mark_draft_published`` writes BOTH the
C2 decision column and the legacy status column in one call — so
``get_ai_reply_stats`` and the draft tab never disagree about whether
a reply went out. Splitting these writes across call sites is what
caused the D0b incident.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple

from .config import cfg
from .storage import (
    fetch_drafted_posts as _fetch_drafted_posts,
    fetch_review_drafts as _fetch_review_drafts,
    get_ai_reply_metrics_since as _get_ai_reply_metrics_since,
    has_pending_review_draft as _has_pending_review_draft,
    save_gui_review_draft as _save_gui_review_draft,
    update_ai_reply_decision as _update_ai_reply_decision,
    update_ai_reply_status as _update_ai_reply_status,
)


# (post_id, topic_id, title, draft_text, decided_at_epoch)
DraftRow = Tuple[int, Optional[int], str, str, Optional[int]]


class ReviewDraftRow(NamedTuple):
    post_id: int
    topic_id: Optional[int]
    url: str
    source_category: str
    title: str
    draft: str
    decided_at: Optional[int]


def list_drafts(limit: int = 50) -> List[DraftRow]:
    """Return drafts pending human review, newest first."""
    return _fetch_drafted_posts(limit=limit)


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


def set_drafted(post_id: int, draft: str) -> bool:
    """Mark a generated reply as awaiting human review (``decision='drafted'``).

    Used by C2 regenerate. Does NOT touch ``ai_reply_status`` — the
    legacy column only moves on a publish/failure terminal event, and
    a re-generated draft is neither.
    """
    return _update_ai_reply_decision(post_id, "drafted", draft=draft)


def mark_draft_published(post_id: int, draft: str) -> bool:
    """Record a successful publish.

    Writes both columns atomically from the caller's perspective:
      * ``ai_reply_decision='published'`` + ``ai_reply_draft=<text>`` (C2 axis)
      * ``ai_reply_status='replied'`` + ``ai_reply_content=<text>``
        + ``ai_reply_at=now`` (legacy axis used by ``get_ai_reply_stats``
        and admin dashboards)

    Returns True only when both writes succeeded; either side failing
    leaves the row in an inconsistent state that the caller should log.
    """
    ok_decision = _update_ai_reply_decision(post_id, "published", draft=draft)
    ok_status = _update_ai_reply_status(post_id, "replied", draft)
    return ok_decision and ok_status


def discard_draft(post_id: int) -> bool:
    """Drop a draft from the review queue without publishing.

    ``decision='skipped'`` + ``draft=None`` so the row stops appearing
    in ``list_drafts`` without deleting the post record.
    """
    return _update_ai_reply_decision(post_id, "skipped", draft=None)


def get_metrics_since(since_epoch: int) -> dict:
    """Aggregate AI reply counts since ``since_epoch`` (UTC seconds).

    D1a entry point for ``scripts/ai_reply_metrics.py``. Returns a dict
    with ``decisions`` and ``statuses`` sub-dicts — see
    ``storage.get_ai_reply_metrics_since`` for the exact shape. Exposed
    on the facade so dry-run tooling stays on the D0e boundary.
    """
    return _get_ai_reply_metrics_since(since_epoch)


class SchemaProbeResult(NamedTuple):
    """Result of :func:`verify_schema` — fail-fast preflight for CLI scripts.

    ``ok`` is True only when the DB file exists, ``posts`` is present,
    and every requested column exists. On failure, ``error`` is a
    human-readable message (safe to print to stderr) and ``missing``
    names the missing object(s): the DB path, the table, or the columns.
    """

    ok: bool
    db_path: str
    error: Optional[str]
    missing: Tuple[str, ...]


def verify_schema(
    required_columns: Sequence[str],
    *,
    db_path: Optional[str] = None,
) -> SchemaProbeResult:
    """Read-only schema probe for D1 evaluation scripts.

    Runs three checks in order and returns on the first failure:

    1. ``db_path`` (or ``cfg.db_path``) points at an existing regular file.
    2. Table ``posts`` exists.
    3. Every column in ``required_columns`` is present in ``posts``.

    Opens the file via ``file:<path>?mode=ro`` so the probe NEVER creates
    the DB — which the shared ConnectionPool would. That's the whole
    point of this preflight: a missing DB must surface as an error
    instead of silently becoming an "empty" (runs=0) success.
    """
    resolved_path = db_path if db_path is not None else cfg.db_path
    path_obj = Path(resolved_path)
    if not path_obj.exists():
        return SchemaProbeResult(
            ok=False,
            db_path=resolved_path,
            error=f"database file not found: {resolved_path}",
            missing=(resolved_path,),
        )
    if not path_obj.is_file():
        return SchemaProbeResult(
            ok=False,
            db_path=resolved_path,
            error=f"database path is not a regular file: {resolved_path}",
            missing=(resolved_path,),
        )

    uri = f"file:{resolved_path}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        return SchemaProbeResult(
            ok=False,
            db_path=resolved_path,
            error=f"cannot open database (read-only) at {resolved_path}: {exc}",
            missing=(),
        )
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name='posts'"
        )
        if cur.fetchone() is None:
            return SchemaProbeResult(
                ok=False,
                db_path=resolved_path,
                error=(
                    f"required table 'posts' not found in {resolved_path} "
                    "(run `python -m linuxdo.cli migrate`)"
                ),
                missing=("posts",),
            )
        cur.execute("PRAGMA table_info(posts)")
        present = {row[1] for row in cur.fetchall()}
        missing_cols = tuple(c for c in required_columns if c not in present)
        if missing_cols:
            return SchemaProbeResult(
                ok=False,
                db_path=resolved_path,
                error=(
                    f"required column(s) missing in posts at {resolved_path}: "
                    f"{', '.join(missing_cols)} "
                    "(run `python -m linuxdo.cli migrate`)"
                ),
                missing=missing_cols,
            )
    except sqlite3.Error as exc:
        return SchemaProbeResult(
            ok=False,
            db_path=resolved_path,
            error=f"schema probe failed at {resolved_path}: {exc}",
            missing=(),
        )
    finally:
        conn.close()
    return SchemaProbeResult(
        ok=True, db_path=resolved_path, error=None, missing=()
    )
