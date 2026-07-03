"""Tests for content_watch.collectors.api_collector (P0-6).

The collector is a thin async wrapper, so the tests mostly assert:

- 6-tuple → WatchItem translation is faithful
- malformed rows are skipped without taking down the whole batch
- sync ``fetch_source_topics`` is dispatched off the event loop
  (no blocking the watch runner's thread)
- async pass-through methods forward their args/return value correctly
- ``created_at`` parsing handles the Z-suffix Discourse shape

All coroutines are dispatched via :class:`WatchRunner.submit` rather
than ``asyncio.run`` — Plans.md sprint constraint pins this and the
test suite should model real usage.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.collectors import CollectorFetchError
from content_watch.collectors.api_collector import ApiCollector
from content_watch.models import WatchItem
from content_watch.runner import WatchRunner


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


SOURCE = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)


class _FakeClient:
    """Stand-in for LinuxDoAPIClient.

    Keeping a hand-rolled stub instead of ``MagicMock(spec=...)`` makes
    the ``fetch_source_topics`` thread-affinity assertion explicit:
    the fake records which thread invoked it so we can compare against
    the runner's loop thread.
    """

    def __init__(
        self,
        topics: Optional[List[tuple]] = None,
        method: str = "json",
        content: Optional[TopicContent] = None,
        replies: Optional[List[Reply]] = None,
    ) -> None:
        self.topics_response = topics if topics is not None else []
        self.method = method
        self.content_response = content
        self.replies_response = replies if replies is not None else []
        self.calls_to_fetch_source_topics: List[MonitorSource] = []
        self.thread_ids_for_sync_calls: List[int] = []
        self.calls_to_fetch_topic_content: List[int] = []
        self.thread_ids_for_content_calls: List[int] = []
        self.fetch_topic_content_caps: List[int | None] = []
        self.calls_to_fetch_topic_replies: List[int] = []
        self.thread_ids_for_reply_calls: List[int] = []

    # sync — must be dispatched via run_in_executor
    def fetch_source_topics(
        self, source: MonitorSource
    ) -> Tuple[List[tuple], str]:
        self.calls_to_fetch_source_topics.append(source)
        self.thread_ids_for_sync_calls.append(threading.get_ident())
        return list(self.topics_response), self.method

    # async pass-throughs
    async def fetch_topic_content(
        self, topic_id: int, *, max_replies: int | None = None
    ) -> Optional[TopicContent]:
        self.calls_to_fetch_topic_content.append(topic_id)
        self.thread_ids_for_content_calls.append(threading.get_ident())
        self.fetch_topic_content_caps.append(max_replies)
        return self.content_response

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        self.calls_to_fetch_topic_replies.append(topic_id)
        self.thread_ids_for_reply_calls.append(threading.get_ident())
        return list(self.replies_response)


@pytest.fixture
def runner():
    r = WatchRunner(name="api-collector-test")
    r.start()
    try:
        yield r
    finally:
        r.stop()


def _run(runner: WatchRunner, coro, *, timeout: float = 2.0):
    return runner.submit(coro).result(timeout=timeout)


# ---------------------------------------------------------------------------
# fetch_topics
# ---------------------------------------------------------------------------


class TestFetchTopics:
    def test_six_tuple_rows_are_converted_to_watch_items(self, runner) -> None:
        rows = [
            (
                12345,
                "https://linux.do/t/example/12345",
                "VPS deal",
                42,
                "2026-05-03T10:00:00Z",
                "linux.do",
            ),
            (
                67890,
                "https://linux.do/t/another/67890",
                "Another topic",
                None,
                None,
                "linux.do",
            ),
        ]
        client = _FakeClient(topics=rows, method="json")
        collector = ApiCollector(client)

        items, method = _run(runner, collector.fetch_topics(SOURCE))

        assert method == "json"
        assert len(items) == 2
        assert all(isinstance(item, WatchItem) for item in items)

        first, second = items
        assert first.topic_id == 12345
        assert first.title == "VPS deal"
        assert first.url.endswith("/12345")
        assert first.author == "42"
        assert first.created_at == datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc)
        assert first.matched_rules == ()
        assert first.score == 0.0
        assert first.source_key == "latest"

        # missing author/created_at must not blow up — defaults take over
        assert second.author == ""
        assert second.created_at.tzinfo is timezone.utc  # fell back to now

    def test_empty_response_returns_empty_list(self, runner) -> None:
        client = _FakeClient(topics=[], method="json")
        collector = ApiCollector(client)
        items, method = _run(runner, collector.fetch_topics(SOURCE))
        assert items == []
        assert method == "json"

    def test_failed_method_empty_response_raises_collector_error(self, runner) -> None:
        client = _FakeClient(topics=[], method="failed")
        collector = ApiCollector(client)
        with pytest.raises(CollectorFetchError) as exc_info:
            _run(runner, collector.fetch_topics(SOURCE))
        assert exc_info.value.category == "unknown"
        assert "no topics returned" in str(exc_info.value)

    def test_malformed_row_is_skipped_others_pass(self, runner, caplog) -> None:
        rows = [
            (12345, "https://linux.do/t/x/12345", "Good", 1, "2026-05-03T00:00:00Z", "linux.do"),
            # title is empty after strip — would be replaced with placeholder
            (12346, "https://linux.do/t/y/12346", "   ", 2, None, "linux.do"),
            # negative topic_id violates WatchItem invariant
            (-1, "https://linux.do/t/bad/0", "Bad", 3, None, "linux.do"),
            (12347, "https://linux.do/t/z/12347", "Also good", 4, None, "linux.do"),
        ]
        client = _FakeClient(topics=rows)
        collector = ApiCollector(client)

        items, _ = _run(runner, collector.fetch_topics(SOURCE))
        topic_ids = [item.topic_id for item in items]

        # Negative topic_id row dropped; whitespace-title row kept (
        # placeholder applied); the other two rows pass through.
        assert -1 not in topic_ids
        assert {12345, 12346, 12347} == set(topic_ids)
        # Whitespace title was substituted with the empty-title placeholder.
        whitespace_item = next(item for item in items if item.topic_id == 12346)
        assert whitespace_item.title == "<empty>"

    def test_sync_client_call_runs_off_loop_thread(self, runner) -> None:
        """``fetch_source_topics`` must be dispatched via run_in_executor;
        if it ran on the watch loop's own thread it would block every
        other coroutine submitted to the runner."""
        client = _FakeClient(topics=[], method="json")
        collector = ApiCollector(client)
        _run(runner, collector.fetch_topics(SOURCE))

        loop_thread_id = runner._thread.ident  # type: ignore[union-attr]
        assert client.thread_ids_for_sync_calls, "sync call did not happen"
        assert all(
            tid != loop_thread_id for tid in client.thread_ids_for_sync_calls
        ), "sync fetch_source_topics ran on the watch loop thread"


# ---------------------------------------------------------------------------
# Pass-through methods
# ---------------------------------------------------------------------------


class TestPassThroughs:
    def test_fetch_topic_content_forwards_to_client(self, runner) -> None:
        expected = TopicContent(
            topic_id=12345, title="t", content="c", replies=[], reply_count=0
        )
        client = _FakeClient(content=expected)
        collector = ApiCollector(client)

        result = _run(runner, collector.fetch_topic_content(12345))

        assert result is expected
        assert client.calls_to_fetch_topic_content == [12345]
        assert client.fetch_topic_content_caps == [None]

    def test_fetch_topic_content_forwards_reply_cap_to_client(self, runner) -> None:
        expected = TopicContent(
            topic_id=12345, title="t", content="c", replies=[], reply_count=0
        )
        client = _FakeClient(content=expected)
        collector = ApiCollector(client)

        result = _run(runner, collector.fetch_topic_content(12345, max_replies=3))

        assert result is expected
        assert client.calls_to_fetch_topic_content == [12345]
        assert client.fetch_topic_content_caps == [3]

    def test_fetch_topic_content_returns_none_passthrough(self, runner) -> None:
        client = _FakeClient(content=None)
        collector = ApiCollector(client)
        assert _run(runner, collector.fetch_topic_content(99)) is None

    def test_fetch_topic_content_runs_off_loop_thread(self, runner) -> None:
        expected = TopicContent(
            topic_id=12345, title="t", content="c", replies=[], reply_count=0
        )
        client = _FakeClient(content=expected)
        collector = ApiCollector(client)

        result = _run(runner, collector.fetch_topic_content(12345))

        loop_thread_id = runner._thread.ident  # type: ignore[union-attr]
        assert result is expected
        assert client.thread_ids_for_content_calls, "content fetch did not happen"
        assert all(
            tid != loop_thread_id for tid in client.thread_ids_for_content_calls
        ), "fetch_topic_content ran on the watch loop thread"

    def test_fetch_topic_replies_forwards_to_client(self, runner) -> None:
        expected = [
            Reply(user_id=1, username="alice", content="hi", created_at="2026-01-01T00:00:00Z"),
            Reply(user_id=2, username="bob", content="hey", created_at="2026-01-02T00:00:00Z"),
        ]
        client = _FakeClient(replies=expected)
        collector = ApiCollector(client)

        result = _run(runner, collector.fetch_topic_replies(12345))

        assert result == expected
        assert client.calls_to_fetch_topic_replies == [12345]


# ---------------------------------------------------------------------------
# created_at parsing
# ---------------------------------------------------------------------------


class TestCreatedAtParsing:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("2026-05-03T10:00:00Z", datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc)),
            ("2026-05-03T10:00:00.000Z", datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc)),
            ("2026-05-03T10:00:00+00:00", datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc)),
        ],
    )
    def test_iso8601_with_various_timezone_forms(
        self, runner, raw, expected
    ) -> None:
        rows = [(1, "https://linux.do/t/x/1", "ok", 1, raw, "linux.do")]
        client = _FakeClient(topics=rows)
        collector = ApiCollector(client)
        items, _ = _run(runner, collector.fetch_topics(SOURCE))
        assert items[0].created_at == expected

    def test_unparseable_falls_back_to_utc_now(self, runner) -> None:
        before = datetime.now(tz=timezone.utc)
        rows = [(1, "https://linux.do/t/x/1", "ok", 1, "not-a-date", "linux.do")]
        client = _FakeClient(topics=rows)
        collector = ApiCollector(client)
        items, _ = _run(runner, collector.fetch_topics(SOURCE))
        after = datetime.now(tz=timezone.utc)
        assert before <= items[0].created_at <= after


# ---------------------------------------------------------------------------
# KIND marker
# ---------------------------------------------------------------------------


def test_collector_kind_matches_watch_run_literal() -> None:
    """The collector's KIND must match the WatchRun.collector Literal so
    a WatchRun built from the collector kind is well-typed."""
    assert ApiCollector.KIND == "api"
