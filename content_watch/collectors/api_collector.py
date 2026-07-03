"""API collector — primary-path topic fetcher for the watch loop (P0-6).

Wraps :class:`ai_comment_core.api_scraper.LinuxDoAPIClient` and exposes
an entirely-async surface to the watch loop. The translation work is:

- ``LinuxDoAPIClient.fetch_source_topics`` is synchronous and uses
  ``requests``; calling it from a coroutine would block the event
  loop. We dispatch it via ``loop.run_in_executor(None, ...)`` so the
  watch loop stays responsive and the runner's other coroutines
  (rule engine, scheduler, notifier) keep ticking.
- The 6-tuple shape returned by the client is mapped to the
  :class:`content_watch.models.WatchItem` dataclass. ``matched_rules``
  and ``score`` start empty here; the rule engine populates them in
  P1-3.
- Per-row failures are logged and skipped — one malformed topic in a
  list of 30 should not abort the whole scan.

This module deliberately has no scheduling, dedup, or rule-engine
logic. It is the primary collector; orchestration lands in the
dispatcher (P1-1) and the scanner (P1-2).
"""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
from typing import List, Optional, Tuple

from ai_comment_core.api_scraper import LinuxDoAPIClient, Reply, TopicContent
from ai_comment_core.fetch_failures import format_fetch_failure
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.collectors import CollectorFetchError
from content_watch.models import WatchItem

logger = logging.getLogger(__name__)

_API_CLIENT_EXECUTOR = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="watch-api-client",
)

# 6-tuple shape returned by LinuxDoAPIClient.fetch_source_topics:
# (topic_id, url, title, author_user_id, created_at, site)
_SourceTopicTuple = Tuple[int, str, str, Optional[int], Optional[str], str]


def _parse_created_at(raw: Optional[str]) -> datetime:
    """Best-effort ISO-8601 parser. Returns the parsed value or ``now``.

    Discourse returns timestamps in ``2024-01-01T00:00:00.000Z`` or
    ``2024-01-01T00:00:00Z`` shape; ``datetime.fromisoformat`` (3.7+)
    handles the no-Z form, and we strip a trailing ``Z`` so it accepts
    UTC. Falling back to ``now`` rather than raising keeps a single
    bad row from killing the whole scan.
    """
    if not raw:
        return datetime.now(tz=timezone.utc)
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        logger.debug("ApiCollector: unparseable created_at %r — using now", raw)
        return datetime.now(tz=timezone.utc)


class ApiCollector:
    """Async-shaped wrapper over :class:`LinuxDoAPIClient`.

    The constructor takes the client by injection so tests can pass a
    stub. Every method is a coroutine — call sites schedule them on
    the watch loop via :meth:`content_watch.runner.WatchRunner.submit`
    and never use ``asyncio.run`` directly (Plans.md sprint
    constraint).
    """

    KIND: str = "api"

    def __init__(self, client: LinuxDoAPIClient) -> None:
        self._client = client

    async def fetch_topics(
        self,
        source: MonitorSource,
    ) -> Tuple[List[WatchItem], str]:
        """Fetch the topic list for one source.

        Returns ``(items, fetch_method)`` where ``fetch_method`` is
        the ``json`` / ``html`` / ``failed`` marker carried over from
        the underlying client; the scanner (P1-2) uses it to decide
        whether to record a successful run or surface a downgrade
        signal.
        """
        topics_6tuple, fetch_method = await self._run_blocking_client_call(
            self._client.fetch_source_topics,
            source,
        )
        if fetch_method == "failed" and not topics_6tuple:
            failure = getattr(self._client, "last_fetch_failure", lambda: None)()
            if failure is not None:
                raise CollectorFetchError(
                    format_fetch_failure(source.key, failure),
                    collector_kind=self.KIND,
                    cause=RuntimeError(failure.detail),
                    category=failure.category,
                )
            raise CollectorFetchError(
                f"source fetch failed for '{source.key}' [unknown] no topics returned",
                collector_kind=self.KIND,
                cause=RuntimeError("no topics returned"),
                category="unknown",
            )

        items: List[WatchItem] = []
        for row in topics_6tuple:
            try:
                items.append(self._row_to_item(row, source.key))
            except (ValueError, TypeError) as exc:
                logger.warning(
                    "ApiCollector: skipped malformed topic row %r from source %r: %s",
                    row,
                    source.key,
                    exc,
                )
        return items, fetch_method

    async def fetch_topic_content(
        self,
        topic_id: int,
        *,
        max_replies: int | None = None,
    ) -> Optional[TopicContent]:
        """Pass-through to ``LinuxDoAPIClient.fetch_topic_content``.

        Used by the second-pass pipeline (P1-4) when a candidate item
        survives the cheap title/author filter and we need full body
        + replies for rule scoring.
        """
        return await self._run_async_client_call(
            self._client.fetch_topic_content,
            topic_id,
            max_replies=max_replies,
        )

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        """Pass-through to ``LinuxDoAPIClient.fetch_topic_replies``."""
        return await self._run_async_client_call(
            self._client.fetch_topic_replies,
            topic_id,
        )

    # ----- internals ----------------------------------------------------

    async def _run_blocking_client_call(self, func, *args, **kwargs):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            _API_CLIENT_EXECUTOR,
            partial(func, *args, **kwargs),
        )

    async def _run_async_client_call(self, func, *args, **kwargs):
        def _runner():
            return asyncio.run(func(*args, **kwargs))

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(_API_CLIENT_EXECUTOR, _runner)

    @staticmethod
    def _row_to_item(row: _SourceTopicTuple, source_key: str) -> WatchItem:
        topic_id, url, title, author_uid, created_at, _site = row
        return WatchItem(
            topic_id=int(topic_id),
            source_key=source_key,
            title=str(title or "").strip() or "<empty>",
            url=str(url),
            # Discourse exposes user_id but not username on the list
            # endpoint; carry the id as a string as the first-pass author
            # identity. On the second pass TopicContent enriches this with
            # main_author_username / main_author_id.
            author=str(author_uid) if author_uid is not None else "",
            created_at=_parse_created_at(created_at),
            excerpt="",
            matched_rules=(),
            score=0.0,
        )


__all__ = ["ApiCollector"]
