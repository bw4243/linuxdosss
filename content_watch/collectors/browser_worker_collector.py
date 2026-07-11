"""Watch collector backed by the isolated browser Worker."""

from __future__ import annotations

import uuid
from typing import Any

from ai_comment_core.monitor_source_parser import MonitorSource, build_candidate_urls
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
                deadline_ms=15_000,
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
