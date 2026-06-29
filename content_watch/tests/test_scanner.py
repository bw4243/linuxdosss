"""Tests for content_watch.scanner (P1-2)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.config import Config
from ai_comment_core.monitor_source_parser import MonitorSource
from ai_comment_core.settings import build_settings_for_test

from content_watch.collectors import CollectorDispatcher, CollectorFetchError
from content_watch.models import WatchItem, WatchRule
from content_watch.scanner import Scanner


SOURCE = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
SOURCE_TAG = MonitorSource(
    key="tag:deals", type="tag", value="deals", interval_minutes=10
)
NOW = datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def weights():
    cfg = Config.from_env()
    return build_settings_for_test(cfg).watch


def _item(
    *,
    topic_id: int,
    title: str,
    author: str = "alice",
    created_at: Optional[datetime] = None,
) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author=author,
        created_at=created_at or NOW,
    )


class _FakeCollector:
    KIND = "api"

    def __init__(
        self,
        items: List[WatchItem],
        *,
        method: str = "json",
        raise_exc: Optional[BaseException] = None,
    ) -> None:
        self._items = items
        self._method = method
        self._raise_exc = raise_exc

    async def fetch_topics(
        self, source: MonitorSource
    ) -> Tuple[List[WatchItem], str]:
        if self._raise_exc is not None:
            raise self._raise_exc
        return list(self._items), self._method

    async def fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]:
        return None

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        return []


def _dispatcher(items, *, method="json", raise_exc=None) -> CollectorDispatcher:
    return CollectorDispatcher(
        _FakeCollector(items, method=method, raise_exc=raise_exc), None
    )


def _run(coro):
    """Drive a coroutine to completion synchronously for one-shot tests.

    The runner-based fixtures used in test_collectors_dispatcher.py are
    overkill here: the scanner under test does not depend on thread
    affinity, so a tiny ``asyncio.new_event_loop().run_until_complete``
    wrapper keeps these tests fast and self-contained.
    """
    import asyncio

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Hit / miss / blocked
# ---------------------------------------------------------------------------


class TestScanFiltering:
    def test_hit_promotes_item_to_candidate(self, weights) -> None:
        items = [_item(topic_id=1, title="Cheap VPS in HK")]
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        assert result.error is None
        assert result.collector_kind == "api"
        assert result.method == "json"
        assert len(result.candidates) == 1
        cand = result.candidates[0]
        assert cand.item.topic_id == 1
        assert "vps" in cand.score_card.matched_rules

    def test_no_match_leaves_zero_candidates(self, weights) -> None:
        items = [_item(topic_id=2, title="Random discussion")]
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        assert result.candidates == ()
        assert result.blocked_count == 0
        assert len(result.fetched) == 1

    def test_signal_only_title_keeps_candidate_for_second_pass(self, weights) -> None:
        items = [_item(topic_id=21, title="GPT 5.6出来了吗？")]
        rule = WatchRule(
            name="gpt",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt",),
            threshold=10.0,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        assert len(result.candidates) == 1
        cand = result.candidates[0]
        assert cand.score_card.matched_rules == ()
        assert cand.score_card.signal_score == pytest.approx(weights.score_title_weight)

    def test_author_blacklist_blocks_item(self, weights) -> None:
        items = [_item(topic_id=3, title="VPS deal", author="spammer")]
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            author_blacklist=("spammer",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        # Author blacklist blocks even the title-keyword positive,
        # so the item is counted as blocked, not as a candidate.
        assert result.candidates == ()
        assert result.blocked_count == 1

    def test_source_expr_mismatch_does_not_promote(self, weights) -> None:
        items = [_item(topic_id=4, title="VPS deal")]
        rule = WatchRule(
            name="tag-only",
            enabled=True,
            source_expr="tag:deals",
            include_keywords=("vps",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        assert result.candidates == ()
        assert result.blocked_count == 0

    def test_multi_source_expr_matches_when_source_in_set(self, weights) -> None:
        items = [
            WatchItem(
                topic_id=5,
                source_key=SOURCE_TAG.key,
                title="VPS deal",
                url="https://linux.do/tag/deals/5",
                author="alice",
                created_at=NOW,
            )
        ]
        rule = WatchRule(
            name="multi",
            enabled=True,
            source_expr="latest,tag:deals",
            include_keywords=("vps",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE_TAG, [rule], now=NOW))

        assert len(result.candidates) == 1
        assert result.candidates[0].item.topic_id == 5


class TestScanEdgeCases:
    def test_empty_collector_response_is_not_error(self, weights) -> None:
        dispatcher = _dispatcher([], method="json")
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [], now=NOW))
        assert result.error is None
        assert result.fetched == ()
        assert result.candidates == ()

    def test_failed_method_empty_response_surfaces_as_error_field(self, weights) -> None:
        dispatcher = _dispatcher([], method="failed")
        scanner = Scanner(dispatcher, weights)

        result = _run(scanner.scan(SOURCE, [], now=NOW))

        assert result.method == "failed"
        assert result.error is not None
        assert "possible cookie expiry" in result.error
        assert result.fetched == ()
        assert result.candidates == ()

    def test_dispatcher_exception_surfaces_as_error_field(self, weights) -> None:
        dispatcher = _dispatcher(
            [], raise_exc=RuntimeError("network gone")
        )
        scanner = Scanner(dispatcher, weights)
        # Empty rules is still a valid scan when the dispatcher fails:
        # the error path doesn't depend on rules.
        result = _run(scanner.scan(SOURCE, [], now=NOW))

        assert result.error == "network gone"
        assert result.method == "failed"
        assert result.fetched == ()

    def test_scanner_preserves_fetch_error_category(self, weights) -> None:
        dispatcher = _dispatcher(
            [],
            raise_exc=CollectorFetchError(
                "Cloudflare challenge response",
                collector_kind="api",
                cause=RuntimeError("blocked"),
                category="cloudflare_challenge",
            ),
        )
        scanner = Scanner(dispatcher, weights)

        result = _run(scanner.scan(SOURCE, [], now=NOW))

        assert result.error == "Cloudflare challenge response"
        assert result.error_category == "cloudflare_challenge"
        assert result.collector_kind == "api"

    def test_downgraded_gui_failure_records_gui_collector_kind(self, weights) -> None:
        api = _FakeCollector([], raise_exc=RuntimeError("api down"))
        gui = _FakeCollector([], raise_exc=RuntimeError("gui down"))
        gui.KIND = "gui"
        dispatcher = CollectorDispatcher(api, gui, failure_threshold=1, retry_minutes=30)
        scanner = Scanner(dispatcher, weights)

        # First scan: API fails, dispatcher falls back to GUI which also fails.
        result = _run(scanner.scan(SOURCE, [], now=NOW))

        assert result.error == "gui down"
        assert result.method == "failed"
        assert result.collector_kind == "gui"
        assert result.fetched == ()

    def test_old_items_dropped_by_time_prefilter(self, weights) -> None:
        items = [
            _item(topic_id=10, title="VPS old", created_at=NOW - timedelta(days=10)),
            _item(topic_id=11, title="VPS new", created_at=NOW - timedelta(hours=1)),
        ]
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights, max_age_days=2.0)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))

        ids = [c.item.topic_id for c in result.candidates]
        assert ids == [11]
        assert result.too_old_count == 1

    def test_disabled_rule_does_not_promote(self, weights) -> None:
        items = [_item(topic_id=20, title="VPS deal")]
        rule = WatchRule(
            name="vps",
            enabled=False,  # disabled — must not produce candidates
            source_expr="latest",
            include_keywords=("vps",),
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights)
        result = _run(scanner.scan(SOURCE, [rule], now=NOW))
        assert result.candidates == ()

    def test_naive_now_is_coerced_to_utc(self, weights) -> None:
        # Cutoff math against tz-aware created_at would silently fail
        # if a naive ``now`` were passed straight through.
        items = [
            _item(topic_id=30, title="VPS new", created_at=NOW - timedelta(hours=1))
        ]
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
        )
        dispatcher = _dispatcher(items)
        scanner = Scanner(dispatcher, weights, max_age_days=2.0)
        naive_now = datetime(2026, 5, 3, 12, 0)
        # Should not raise / silently drop the item.
        result = _run(scanner.scan(SOURCE, [rule], now=naive_now))
        assert len(result.candidates) == 1
