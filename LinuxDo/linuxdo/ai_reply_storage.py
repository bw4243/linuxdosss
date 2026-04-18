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

from typing import List, Optional, Tuple

from .storage import (
    fetch_drafted_posts as _fetch_drafted_posts,
    get_ai_reply_metrics_since as _get_ai_reply_metrics_since,
    update_ai_reply_decision as _update_ai_reply_decision,
    update_ai_reply_status as _update_ai_reply_status,
)


# (post_id, topic_id, title, draft_text, decided_at_epoch)
DraftRow = Tuple[int, Optional[int], str, str, Optional[int]]


def list_drafts(limit: int = 50) -> List[DraftRow]:
    """Return drafts pending human review, newest first."""
    return _fetch_drafted_posts(limit=limit)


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
