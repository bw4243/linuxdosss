import pytest

from ai_comment_core.monitor_source_parser import MonitorSource
from browser_worker.models import WorkerResponse
from content_watch.collectors.browser_worker_collector import BrowserWorkerCollector


class _Client:
    async def call(self, request):
        return WorkerResponse(
            request.id,
            True,
            {"method": "browser_json", "topics": [[42, "https://linux.do/t/test/42", "A valid topic", 7, "2026-07-11T00:00:00Z", "linux.do"]]},
        )


@pytest.mark.asyncio
async def test_worker_collector_maps_normalized_rows_to_watch_items():
    collector = BrowserWorkerCollector(_Client())
    items, method = await collector.fetch_topics(MonitorSource("latest", "latest", None, 5))

    assert method == "browser_json"
    assert items[0].topic_id == 42
    assert items[0].source_key == "latest"
