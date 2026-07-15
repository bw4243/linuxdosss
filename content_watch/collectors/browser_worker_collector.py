"""Watch collector backed by the isolated browser Worker."""

from __future__ import annotations

import uuid
from typing import Any

from ai_comment_core.monitor_source_parser import MonitorSource, build_candidate_urls
from ai_comment_core.api_scraper import Reply, TopicContent
from browser_worker.models import WorkerRequest

from . import CollectorFetchError
from .api_collector import ApiCollector


class BrowserWorkerCollector:
    """Fetch normalized source rows without importing browser libraries."""

    KIND = "browser_worker"

    def __init__(self, client: Any, *, base_url: str = "https://linux.do") -> None:
        self._client = client
        self._base_url = base_url

    async def fetch_topics(self, source: MonitorSource):
        candidate = next(
            (item for item in build_candidate_urls(source, self._base_url) if item.endpoint_type == "json"),
            None,
        )
        if candidate is None:
            raise CollectorFetchError(
                f"source {source.key!r} has no JSON endpoint",
                collector_kind=self.KIND,
                cause=RuntimeError("no JSON endpoint"),
                category="invalid_request",
            )
        response = await self._client.call(
            WorkerRequest(
                id=str(uuid.uuid4()),
                method="fetch_source",
                # Cold persistent profiles can need a full CF warmup before
                # the first page-context fetch succeeds.  Keep this aligned
                # with the Worker-first health probe rather than timing out
                # before recovery has a chance to complete.
                deadline_ms=45_000,
                payload={"url": candidate.url},
            )
        )
        if not response.ok:
            error = response.error
            raise CollectorFetchError(
                error.detail if error else "browser worker failed",
                collector_kind=self.KIND,
                cause=RuntimeError(error.detail if error else "browser worker failed"),
                category=error.category.value if error else "worker_unavailable",
            )
        result = response.result or {}
        rows = result.get("topics", [])
        items = [ApiCollector._row_to_item(tuple(row), source.key) for row in rows if isinstance(row, list) and len(row) == 6]
        return items, str(result.get("method", "browser_json"))

    async def fetch_topic_content(self, topic_id: int, *, max_replies: int | None = None) -> TopicContent | None:
        response = await self._client.call(
            WorkerRequest(
                id=str(uuid.uuid4()), method="fetch_topic", deadline_ms=45_000,
                payload={"topic_id": topic_id, "max_replies": max_replies or 0},
            )
        )
        if not response.ok:
            return None
        result = response.result or {}
        replies = [
            Reply(
                user_id=int(item.get("user_id") or 0),
                username=str(item.get("username") or ""),
                content=str(item.get("content") or ""),
                created_at=str(item.get("created_at") or ""),
            )
            for item in result.get("replies", []) if isinstance(item, dict)
        ]
        return TopicContent(
            topic_id=int(result.get("topic_id") or topic_id),
            title=str(result.get("title") or ""),
            content=str(result.get("content") or ""),
            content_html=str(result.get("content_html") or ""),
            replies=replies,
            reply_count=int(result.get("reply_count") or len(replies)),
            main_author_id=int(result.get("main_author_id") or 0),
            main_author_username=str(result.get("main_author_username") or ""),
        )

    async def fetch_topic_replies(self, topic_id: int):
        content = await self.fetch_topic_content(topic_id)
        return content.replies if content is not None else []
