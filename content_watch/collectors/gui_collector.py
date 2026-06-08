"""GUI fallback collector — driven via the read-only helpers (P0-7).

Symmetric counterpart to :class:`content_watch.collectors.api_collector.ApiCollector`:
the dispatcher (P1-1) uses the API path by default and falls back to
this collector when the API path stays unavailable (Plans.md §7:
three consecutive failures, retry the API every 30 minutes).

The shape of the work is the same as the API path:

- ``fetch_topics(source) -> Tuple[List[WatchItem], str]``
- ``fetch_topic_content(topic_id) -> Optional[TopicContent]``
- ``fetch_topic_replies(topic_id) -> List[Reply]``

What changes is how the data is fetched. The GUI side already has a
selenium browser session that can read Discourse JSON via
``bot._fetch_topic_payload_via_browser_session`` and DOM via
``bot.get_topics`` / ``bot._collect_current_topic_content``. We do
NOT touch the Bot directly — every read goes through the helpers in
``content_watch.gui_helpers`` so the watch boundary stays auditable
(see P0-5).

Concurrency:

- Bot's selenium driver is single-session; multiple flows on it would
  corrupt navigation state. We acquire ``BrowserLock`` (P0-4) before
  each helper call so the worker thread (running brush/like/AI) and
  the watch thread serialize on it.
- Bot helpers are synchronous. We dispatch them via
  ``loop.run_in_executor`` so the watch event loop stays responsive
  even while a helper waits on the browser.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.browser_lock import BrowserLock
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.gui_helpers import (
    GuiTopicContent,
    ReadOnlyBot,
    read_topic_content,
    read_topics,
)
from content_watch.models import WatchItem

logger = logging.getLogger(__name__)


class GuiCollector:
    """Fallback collector backed by the GUI selenium session.

    Args:
        bot: anything implementing :class:`ReadOnlyBot`. In production
            this is the live ``Bot`` from ``linux_do_gui.py``; tests
            pass a stub.
        base_url: base URL used to absolutize relative topic URLs the
            GUI returns (e.g. ``/t/foo/12345`` → full URL).
        browser_lock: shared :class:`BrowserLock`, typically
            ``Bot._browser_lock``. Pass ``None`` only in tests that
            don't care about concurrency — production should always
            wire the real lock.
        lock_owner: label written into the lock's owner field; helps
            stale-warning logs say *who* is holding the browser.
        lock_timeout: seconds to wait for the lock before raising.
            120s default matches the GUI worker round duration so a
            fully busy worker does not preemptively starve watch.
    """

    KIND: str = "gui"

    def __init__(
        self,
        bot: ReadOnlyBot,
        *,
        base_url: str = "https://linux.do",
        browser_lock: Optional[BrowserLock] = None,
        lock_owner: str = "watch-gui-collector",
        lock_timeout: float = 120.0,
    ) -> None:
        self._bot = bot
        self._base_url = base_url.rstrip("/")
        self._browser_lock = browser_lock
        self._lock_owner = lock_owner
        self._lock_timeout = lock_timeout

    # ----- public surface -----------------------------------------------

    async def fetch_topics(
        self,
        source: MonitorSource,
    ) -> Tuple[List[WatchItem], str]:
        """Fetch the topic list for one source via the GUI session.

        Returns ``(items, "browser")`` — the second slot keeps the
        method shape symmetric with the API collector for the
        dispatcher / WatchRun bookkeeping. There's no JSON-vs-HTML
        distinction here; everything is browser-driven.
        """
        cat = self._source_to_cat(source)
        loop = asyncio.get_running_loop()
        topics_raw = await loop.run_in_executor(
            None, self._read_topics_locked, cat
        )

        items: List[WatchItem] = []
        for topic in topics_raw:
            try:
                items.append(self._row_to_item(topic, source.key))
            except (ValueError, TypeError) as exc:
                logger.warning(
                    "GuiCollector: skipped malformed topic row %r from source %r: %s",
                    topic,
                    source.key,
                    exc,
                )
        return items, "browser"

    async def fetch_topic_content(
        self,
        topic_id: int,
        *,
        max_replies: int | None = None,
    ) -> Optional[TopicContent]:
        """Fetch full topic body + replies from the GUI session."""
        _ = max_replies
        loop = asyncio.get_running_loop()
        gui_payload = await loop.run_in_executor(
            None, self._read_topic_content_locked, topic_id
        )
        return gui_payload.content if gui_payload is not None else None

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        """Fetch only the reply list. Re-uses the same Bot call as
        ``fetch_topic_content`` since the GUI helper returns both in
        one shot — call sites that need replies in isolation pay the
        same browser cost as a full content fetch, but the data flow
        avoids a duplicate navigation."""
        loop = asyncio.get_running_loop()
        gui_payload = await loop.run_in_executor(
            None, self._read_topic_content_locked, topic_id
        )
        if gui_payload is None:
            return []
        return list(gui_payload.content.replies)

    # ----- internals ----------------------------------------------------

    def _read_topics_locked(self, cat: dict) -> List[Any]:
        with self._lock_ctx():
            return read_topics(self._bot, cat)

    def _read_topic_content_locked(self, topic_id: int) -> Optional[GuiTopicContent]:
        # GUI helpers expect the topic dict shape Bot.get_topics returns.
        # For a direct id lookup we provide the minimum the underlying
        # ``_extract_topic_id`` is known to accept (Bot tries 'id', then
        # parses 'url'); both are populated here defensively.
        topic_stub = {"id": topic_id, "url": f"/t/{topic_id}"}
        with self._lock_ctx():
            return read_topic_content(self._bot, topic_stub)

    def _lock_ctx(self):
        if self._browser_lock is None:
            return nullcontext()
        return self._browser_lock.acquired_by(
            self._lock_owner, timeout=self._lock_timeout
        )

    @staticmethod
    def _source_to_cat(source: MonitorSource) -> dict:
        """Map a watch ``MonitorSource`` to the ``{n, u}`` dict the
        GUI's ``Bot.get_topics`` expects.

        ``MonitorSource.type`` is one of ``latest`` / ``tag`` /
        ``category`` / ``url``; the existing GUI navigation code only
        cares about the ``u`` field (URL/path), with ``n`` used for
        log lines, so we keep the mapping mechanical and let
        ``Bot.get_topics`` handle the navigation idiosyncrasies.
        """
        kind = source.type
        if kind == "latest":
            return {"n": "Latest", "u": "/latest"}
        if kind == "tag":
            slug = source.value or ""
            return {"n": source.key, "u": f"/tag/{slug}"}
        if kind == "category":
            cat_id = source.value or ""
            return {"n": source.key, "u": f"/c/{cat_id}"}
        if kind == "url":
            return {"n": source.key, "u": source.value or "/latest"}
        # unknown source.type — defensively fall back to /latest so a
        # misconfigured source doesn't crash the collector.
        logger.warning("GuiCollector: unknown source type %r, falling back to /latest", kind)
        return {"n": source.key or "Latest", "u": "/latest"}

    def _row_to_item(self, topic: dict, source_key: str) -> WatchItem:
        # Bot.get_topics puts the topic id under 'id'; older GUI builds
        # used 'topic_id' which we tolerate too.
        raw_id = topic.get("id") or topic.get("topic_id")
        try:
            topic_id = int(raw_id) if raw_id is not None else 0
        except (TypeError, ValueError) as exc:
            raise ValueError(f"non-integer topic id {raw_id!r}") from exc
        if topic_id <= 0:
            raise ValueError(f"missing/non-positive topic id: {topic!r}")

        title = str(topic.get("title") or "").strip() or "<empty>"

        url = str(topic.get("url") or "")
        if url.startswith("/"):
            url = self._base_url + url
        if not url:
            url = f"{self._base_url}/t/{topic_id}"

        ts_ms_raw = topic.get("last_activity_ts") or topic.get("created_ts") or 0
        try:
            ts_ms = int(ts_ms_raw)
        except (TypeError, ValueError):
            ts_ms = 0
        if ts_ms > 0:
            created_at = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        else:
            created_at = datetime.now(tz=timezone.utc)

        return WatchItem(
            topic_id=topic_id,
            source_key=source_key,
            title=title,
            url=url,
            # Bot.get_topics' DOM scrape doesn't surface author identity;
            # the second-pass TopicContent fetch fills
            # main_author_id/main_author_username for blacklist matching.
            author="",
            created_at=created_at,
            excerpt="",
            matched_rules=(),
            score=0.0,
        )


__all__ = ["GuiCollector"]
