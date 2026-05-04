"""Tests for content_watch.collectors dispatcher (P1-1)."""

from __future__ import annotations

from typing import List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.collectors import (
    Collector,
    CollectorDispatcher,
    CollectorFetchError,
    get_collector,
)
from content_watch.models import WatchItem
from content_watch.runner import WatchRunner


SOURCE = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
SOURCE_TAG = MonitorSource(
    key="tag:deals", type="tag", value="deals", interval_minutes=10
)


def _item(topic_id: int = 1, source_key: str = "latest") -> WatchItem:
    from datetime import datetime, timezone

    return WatchItem(
        topic_id=topic_id,
        source_key=source_key,
        title=f"item-{topic_id}",
        url=f"https://linux.do/t/x/{topic_id}",
        author="",
        created_at=datetime.now(tz=timezone.utc),
    )


class _FakeCollector:
    """Hand-rolled collector double — see test_api_collector for the
    precedent of preferring an explicit stub over MagicMock here."""

    KIND: str

    def __init__(
        self,
        kind: str,
        *,
        items: Optional[List[WatchItem]] = None,
        method: str = "json",
        raise_on_topics: bool = False,
        topics_results: Optional[List[Tuple[List[WatchItem], str]]] = None,
    ) -> None:
        self.KIND = kind
        self._items = items if items is not None else []
        self._method = method
        self._raise_on_topics = raise_on_topics
        # If provided, each fetch_topics() call pops the next response.
        self._topics_results = list(topics_results) if topics_results else None
        self.calls: List[MonitorSource] = []

    async def fetch_topics(
        self, source: MonitorSource
    ) -> Tuple[List[WatchItem], str]:
        self.calls.append(source)
        if self._raise_on_topics:
            raise RuntimeError(f"{self.KIND} fetch failed")
        if self._topics_results is not None:
            if not self._topics_results:
                # Saturate with last response if exhausted.
                return ([], self._method)
            return self._topics_results.pop(0)
        return list(self._items), self._method

    async def fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]:
        return None

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        return []


@pytest.fixture
def runner():
    r = WatchRunner(name="dispatcher-test")
    r.start()
    try:
        yield r
    finally:
        r.stop()


def _run(runner: WatchRunner, coro, *, timeout: float = 2.0):
    return runner.submit(coro).result(timeout=timeout)


# ---------------------------------------------------------------------------
# get_collector — selection only
# ---------------------------------------------------------------------------


class TestGetCollector:
    def test_returns_api_when_no_gui_configured(self) -> None:
        api = _FakeCollector("api")
        d = CollectorDispatcher(api)
        assert d.get_collector(SOURCE) is api

    def test_returns_api_by_default_when_gui_configured(self) -> None:
        api = _FakeCollector("api")
        gui = _FakeCollector("gui")
        d = CollectorDispatcher(api, gui)
        assert d.get_collector(SOURCE) is api

    def test_satisfies_collector_protocol(self) -> None:
        api = _FakeCollector("api")
        # runtime_checkable protocol — duck-typed check.
        assert isinstance(api, Collector)


# ---------------------------------------------------------------------------
# fetch_topics — happy paths and one-shot fallback
# ---------------------------------------------------------------------------


class TestFetchTopicsHappyPath:
    def test_api_success_returns_items_and_kind(self, runner) -> None:
        api = _FakeCollector("api", items=[_item(1)], method="json")
        gui = _FakeCollector("gui")
        d = CollectorDispatcher(api, gui)
        items, method, kind = _run(runner, d.fetch_topics(SOURCE))
        assert [it.topic_id for it in items] == [1]
        assert method == "json"
        assert kind == "api"
        assert gui.calls == []  # GUI never invoked


class TestOneShotFallback:
    def test_api_exception_falls_back_to_gui_once(self, runner) -> None:
        api = _FakeCollector("api", raise_on_topics=True)
        gui = _FakeCollector("gui", items=[_item(7)], method="browser")
        d = CollectorDispatcher(api, gui)

        items, method, kind = _run(runner, d.fetch_topics(SOURCE))

        assert [it.topic_id for it in items] == [7]
        assert method == "browser"
        assert kind == "gui"
        assert len(api.calls) == 1
        assert len(gui.calls) == 1  # one-shot — not retried back to API

    def test_api_failed_marker_falls_back_to_gui(self, runner) -> None:
        # The API collector signals total source-fetch loss with
        # method == "failed"; dispatcher should treat that the same
        # as an exception for fallback purposes.
        api = _FakeCollector("api", items=[], method="failed")
        gui = _FakeCollector("gui", items=[_item(9)], method="browser")
        d = CollectorDispatcher(api, gui)

        items, method, kind = _run(runner, d.fetch_topics(SOURCE))

        assert kind == "gui"
        assert method == "browser"
        assert [it.topic_id for it in items] == [9]

    def test_no_gui_means_exception_propagates(self, runner) -> None:
        api = _FakeCollector("api", raise_on_topics=True)
        d = CollectorDispatcher(api, None)
        with pytest.raises(RuntimeError, match="api fetch failed"):
            _run(runner, d.fetch_topics(SOURCE))

    def test_fallback_failure_carries_final_collector_kind(self, runner) -> None:
        api = _FakeCollector("api", raise_on_topics=True)
        gui = _FakeCollector("gui", raise_on_topics=True)
        d = CollectorDispatcher(api, gui)
        with pytest.raises(CollectorFetchError, match="gui fetch failed") as exc:
            _run(runner, d.fetch_topics(SOURCE))
        assert exc.value.collector_kind == "gui"

    def test_no_gui_failed_marker_returns_failed_method(self, runner) -> None:
        # Without a GUI fallback configured, a "failed" method has to
        # be surfaced to the caller so the scanner can record the
        # WatchRun with an error rather than a silent zero-fetch.
        api = _FakeCollector("api", items=[], method="failed")
        d = CollectorDispatcher(api, None)
        items, method, kind = _run(runner, d.fetch_topics(SOURCE))
        assert items == []
        assert method == "failed"
        assert kind == "api"


# ---------------------------------------------------------------------------
# Downgrade lifecycle
# ---------------------------------------------------------------------------


class _FakeClock:
    def __init__(self) -> None:
        self._t = 0.0

    def __call__(self) -> float:
        return self._t

    def advance(self, seconds: float) -> None:
        self._t += seconds


class TestDowngradeLifecycle:
    def test_consecutive_failures_trigger_downgrade(self, runner) -> None:
        clock = _FakeClock()
        api = _FakeCollector("api", raise_on_topics=True)
        gui = _FakeCollector("gui", items=[_item(1)], method="browser")
        d = CollectorDispatcher(
            api, gui, failure_threshold=3, retry_minutes=30, clock=clock
        )

        # Three failed scans on the API — the dispatcher should be in
        # downgrade state for SOURCE after the third.
        for _ in range(3):
            _run(runner, d.fetch_topics(SOURCE))

        assert d.get_collector(SOURCE) is gui

    def test_downgrade_is_per_source(self, runner) -> None:
        clock = _FakeClock()
        # API succeeds for tag source, fails for latest source.
        api = _FakeCollector("api")

        async def fetch_topics(source):  # type: ignore[no-redef]
            api.calls.append(source)
            if source.key == "latest":
                raise RuntimeError("api fail")
            return [_item(2, source_key=source.key)], "json"

        api.fetch_topics = fetch_topics  # type: ignore[assignment]
        gui = _FakeCollector("gui", items=[_item(99)], method="browser")
        d = CollectorDispatcher(
            api, gui, failure_threshold=2, retry_minutes=30, clock=clock
        )

        # Two failures on `latest` only.
        for _ in range(2):
            _run(runner, d.fetch_topics(SOURCE))

        # `latest` is downgraded; `tag:deals` is not.
        assert d.get_collector(SOURCE) is gui
        assert d.get_collector(SOURCE_TAG) is api

    def test_retry_window_clears_downgrade(self, runner) -> None:
        clock = _FakeClock()
        # API: fail twice, then succeed on retry.
        api_results = [
            (None, RuntimeError("boom")),
            (None, RuntimeError("boom")),
            ([_item(5)], "json"),
        ]

        class _ApiSeq:
            KIND = "api"

            def __init__(self) -> None:
                self.calls = 0

            async def fetch_topics(self, source):
                idx = self.calls
                self.calls += 1
                items, method = api_results[idx] if idx < len(api_results) else (
                    [_item(99)],
                    "json",
                )
                if isinstance(method, BaseException):
                    raise method
                return items, method

            async def fetch_topic_content(self, topic_id):
                return None

            async def fetch_topic_replies(self, topic_id):
                return []

        api = _ApiSeq()
        gui = _FakeCollector("gui", items=[_item(1)], method="browser")
        d = CollectorDispatcher(
            api, gui, failure_threshold=2, retry_minutes=30, clock=clock
        )

        # 1st + 2nd call: API raises, fallback to GUI used.
        _run(runner, d.fetch_topics(SOURCE))
        _run(runner, d.fetch_topics(SOURCE))
        assert d.get_collector(SOURCE) is gui

        # Advance past retry window — get_collector should hand API back.
        clock.advance(31 * 60)
        assert d.get_collector(SOURCE) is api

        # 3rd call hits API which now succeeds and resets state.
        items, _, kind = _run(runner, d.fetch_topics(SOURCE))
        assert kind == "api"
        assert [it.topic_id for it in items] == [5]
        assert d.get_collector(SOURCE) is api

    def test_success_on_api_resets_failure_count(self, runner) -> None:
        clock = _FakeClock()

        class _Toggle:
            KIND = "api"

            def __init__(self) -> None:
                self.calls = 0
                self.fail = True

            async def fetch_topics(self, source):
                self.calls += 1
                if self.fail:
                    raise RuntimeError("nope")
                return [_item(self.calls)], "json"

            async def fetch_topic_content(self, topic_id):
                return None

            async def fetch_topic_replies(self, topic_id):
                return []

        api = _Toggle()
        gui = _FakeCollector("gui", items=[_item(1)], method="browser")
        d = CollectorDispatcher(
            api, gui, failure_threshold=3, retry_minutes=30, clock=clock
        )

        # 2 failures — below threshold, no downgrade yet.
        _run(runner, d.fetch_topics(SOURCE))
        _run(runner, d.fetch_topics(SOURCE))
        assert d.get_collector(SOURCE) is api

        # Recovery — count resets so a future failure burst starts at 0.
        api.fail = False
        _run(runner, d.fetch_topics(SOURCE))
        api.fail = True
        # Two more failures — still below threshold (count was reset).
        _run(runner, d.fetch_topics(SOURCE))
        _run(runner, d.fetch_topics(SOURCE))
        assert d.get_collector(SOURCE) is api  # not yet downgraded


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_failure_threshold_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            CollectorDispatcher(_FakeCollector("api"), failure_threshold=0)

    def test_retry_minutes_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            CollectorDispatcher(_FakeCollector("api"), retry_minutes=0)


# ---------------------------------------------------------------------------
# Module-level get_collector helper
# ---------------------------------------------------------------------------


def test_module_level_get_collector_delegates_to_dispatcher() -> None:
    api = _FakeCollector("api")
    d = CollectorDispatcher(api)
    assert get_collector(d, SOURCE) is api
