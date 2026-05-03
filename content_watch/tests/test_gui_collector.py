"""Tests for content_watch.collectors.gui_collector (P0-7).

Mirrors the api_collector test layout: stub Bot, dispatch through
WatchRunner, assert translation + lock acquisition + write-surface
quietness.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.browser_lock import BrowserLock
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.collectors.gui_collector import GuiCollector
from content_watch.models import WatchItem
from content_watch.runner import WatchRunner


# Shared latest-source fixture for tests that don't care about the
# routing translation specifically.
LATEST = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)


class _StubBot:
    """Stub matching the ReadOnlyBot Protocol; records every call.

    Records the calling thread id so the test suite can assert sync
    Bot calls land in the executor (not on the watch loop thread).
    """

    def __init__(
        self,
        *,
        topics: Optional[List[dict]] = None,
        topic_content: Optional[Tuple[TopicContent, int]] = None,
    ) -> None:
        self._topics = topics if topics is not None else []
        self._topic_content = topic_content
        self.read_calls: List[Tuple[str, tuple]] = []
        self.write_calls: List[Tuple[str, tuple]] = []
        self.thread_ids: List[int] = []

    def get_topics(self, cat: Any) -> List[Any]:
        self.read_calls.append(("get_topics", (cat,)))
        self.thread_ids.append(threading.get_ident())
        return list(self._topics)

    def _collect_current_topic_content(
        self, topic: Any
    ) -> Optional[Tuple[TopicContent, int]]:
        self.read_calls.append(("_collect_current_topic_content", (topic,)))
        self.thread_ids.append(threading.get_ident())
        return self._topic_content

    def _fetch_topic_payload_via_browser_session(
        self, topic_id: int
    ) -> Optional[Any]:
        self.read_calls.append(
            ("_fetch_topic_payload_via_browser_session", (topic_id,))
        )
        self.thread_ids.append(threading.get_ident())
        return None

    # Write surface — must stay untouched.
    def do_like(self, *a: Any, **k: Any) -> None:
        self.write_calls.append(("do_like", a))

    def browse_topic(self, *a: Any, **k: Any) -> bool:
        self.write_calls.append(("browse_topic", a))
        return False

    def start(self, *a: Any, **k: Any) -> bool:
        self.write_calls.append(("start", a))
        return True

    def stop(self, *a: Any, **k: Any) -> None:
        self.write_calls.append(("stop", a))

    def _run_ai_coro(self, *a: Any, **k: Any) -> Any:
        self.write_calls.append(("_run_ai_coro", a))
        return None


@pytest.fixture
def runner():
    r = WatchRunner(name="gui-collector-test")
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
    def test_returns_browser_method_marker(self, runner) -> None:
        bot = _StubBot(topics=[])
        collector = GuiCollector(bot, browser_lock=None)
        items, method = _run(runner, collector.fetch_topics(LATEST))
        assert items == []
        assert method == "browser"

    def test_topic_dict_is_translated_to_watch_item(self, runner) -> None:
        # Discourse Date.parse milliseconds -> 2026-05-03 10:00:00 UTC
        ts_ms = int(datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc).timestamp() * 1000)
        bot = _StubBot(
            topics=[
                {
                    "id": "12345",  # GUI returns string from getAttribute
                    "title": "VPS deal",
                    "url": "/t/example/12345",
                    "last_activity_ts": ts_ms,
                }
            ]
        )
        collector = GuiCollector(
            bot, base_url="https://linux.do", browser_lock=None
        )

        items, _ = _run(runner, collector.fetch_topics(LATEST))

        assert len(items) == 1
        item = items[0]
        assert isinstance(item, WatchItem)
        assert item.topic_id == 12345
        assert item.title == "VPS deal"
        assert item.url == "https://linux.do/t/example/12345"
        assert item.created_at == datetime(2026, 5, 3, 10, 0, tzinfo=timezone.utc)
        assert item.author == ""
        assert item.matched_rules == ()
        assert item.score == 0.0
        assert item.source_key == "latest"
        assert bot.write_calls == []

    def test_malformed_rows_are_skipped(self, runner) -> None:
        bot = _StubBot(
            topics=[
                {"id": "1", "title": "ok", "url": "/t/x/1"},
                {"id": "abc", "title": "bad-id", "url": "/t/x/2"},
                {"id": "0", "title": "zero-id", "url": "/t/x/3"},
                {"id": "4", "title": "ok2", "url": "/t/x/4"},
            ]
        )
        collector = GuiCollector(bot, browser_lock=None)
        items, _ = _run(runner, collector.fetch_topics(LATEST))
        assert {item.topic_id for item in items} == {1, 4}

    def test_already_absolute_url_passes_through(self, runner) -> None:
        bot = _StubBot(
            topics=[
                {
                    "id": "1",
                    "title": "ok",
                    "url": "https://linux.do/t/example/1",
                }
            ]
        )
        collector = GuiCollector(bot, base_url="https://linux.do", browser_lock=None)
        items, _ = _run(runner, collector.fetch_topics(LATEST))
        assert items[0].url == "https://linux.do/t/example/1"

    def test_missing_timestamp_falls_back_to_now(self, runner) -> None:
        before = datetime.now(tz=timezone.utc)
        bot = _StubBot(topics=[{"id": "1", "title": "ok", "url": "/t/x/1"}])
        collector = GuiCollector(bot, browser_lock=None)
        items, _ = _run(runner, collector.fetch_topics(LATEST))
        after = datetime.now(tz=timezone.utc)
        assert before <= items[0].created_at <= after

    def test_sync_helper_runs_off_loop_thread(self, runner) -> None:
        bot = _StubBot(topics=[])
        collector = GuiCollector(bot, browser_lock=None)
        _run(runner, collector.fetch_topics(LATEST))
        loop_thread_id = runner._thread.ident  # type: ignore[union-attr]
        assert bot.thread_ids
        assert all(tid != loop_thread_id for tid in bot.thread_ids), (
            "Bot helper ran on the watch loop thread"
        )


# ---------------------------------------------------------------------------
# Source -> cat translation
# ---------------------------------------------------------------------------


class TestSourceToCat:
    def _record_cat(self, runner) -> List[dict]:
        bot = _StubBot(topics=[])
        collector = GuiCollector(bot, browser_lock=None)
        return bot, collector

    @pytest.mark.parametrize(
        "source, expected_path",
        [
            (
                MonitorSource(key="latest", type="latest", value=None, interval_minutes=10),
                "/latest",
            ),
            (
                MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=10),
                "/tag/deals",
            ),
            (
                MonitorSource(key="category:5", type="category", value="5", interval_minutes=10),
                "/c/5",
            ),
            (
                MonitorSource(
                    key="custom",
                    type="url",
                    value="/custom-path",
                    interval_minutes=10,
                ),
                "/custom-path",
            ),
        ],
    )
    def test_routes_to_expected_url(self, runner, source, expected_path) -> None:
        bot = _StubBot(topics=[])
        collector = GuiCollector(bot, browser_lock=None)
        _run(runner, collector.fetch_topics(source))
        # First (and only) get_topics call carries the cat dict.
        call_name, args = bot.read_calls[0]
        assert call_name == "get_topics"
        cat = args[0]
        assert cat["u"] == expected_path


# ---------------------------------------------------------------------------
# fetch_topic_content / fetch_topic_replies
# ---------------------------------------------------------------------------


class TestTopicContent:
    def test_fetch_topic_content_returns_content(self, runner) -> None:
        replies = [
            Reply(user_id=2, username="bob", content="hey", created_at="2026-01-02"),
        ]
        content = TopicContent(
            topic_id=12345,
            title="VPS deal",
            content="cheap VPS",
            replies=replies,
            reply_count=1,
        )
        bot = _StubBot(topic_content=(content, 42))
        collector = GuiCollector(bot, browser_lock=None)

        result = _run(runner, collector.fetch_topic_content(12345))

        assert result is content
        # The collector should pass {"id": 12345, "url": "/t/12345"} as
        # the topic stub so Bot._extract_topic_id doesn't have to guess.
        assert bot.read_calls[0][0] == "_collect_current_topic_content"
        topic_arg = bot.read_calls[0][1][0]
        assert topic_arg["id"] == 12345
        assert "12345" in topic_arg["url"]

    def test_fetch_topic_content_returns_none_when_helper_returns_none(
        self, runner
    ) -> None:
        bot = _StubBot(topic_content=None)
        collector = GuiCollector(bot, browser_lock=None)
        assert _run(runner, collector.fetch_topic_content(99)) is None

    def test_fetch_topic_replies_returns_only_replies(self, runner) -> None:
        replies = [
            Reply(user_id=2, username="bob", content="hi", created_at="2026-01-02"),
            Reply(user_id=3, username="carol", content="hi2", created_at="2026-01-03"),
        ]
        content = TopicContent(
            topic_id=1, title="t", content="c", replies=replies, reply_count=2
        )
        bot = _StubBot(topic_content=(content, 11))
        collector = GuiCollector(bot, browser_lock=None)

        result = _run(runner, collector.fetch_topic_replies(1))

        assert result == replies

    def test_fetch_topic_replies_empty_when_helper_returns_none(self, runner) -> None:
        bot = _StubBot(topic_content=None)
        collector = GuiCollector(bot, browser_lock=None)
        assert _run(runner, collector.fetch_topic_replies(1)) == []


# ---------------------------------------------------------------------------
# BrowserLock acquisition
# ---------------------------------------------------------------------------


class TestBrowserLockAcquired:
    def test_lock_is_acquired_during_fetch(self, runner) -> None:
        """Bot helper must run while the BrowserLock is held; the test
        captures the lock owner inside ``get_topics`` to prove it."""
        lock = BrowserLock(name="test")
        bot = _StubBot(topics=[])
        collector = GuiCollector(
            bot,
            browser_lock=lock,
            lock_owner="watch-test",
        )
        captured = {}

        original_get_topics = bot.get_topics

        def spy_get_topics(cat):
            captured["owner_during_call"] = lock.owner
            captured["is_held_during_call"] = lock.is_held()
            return original_get_topics(cat)

        bot.get_topics = spy_get_topics  # type: ignore[assignment]

        _run(runner, collector.fetch_topics(LATEST))

        assert captured["is_held_during_call"] is True
        assert captured["owner_during_call"] == "watch-test"
        # Lock must be released once the call returns.
        assert lock.is_held() is False

    def test_lock_released_even_on_helper_exception(self, runner) -> None:
        lock = BrowserLock(name="test")
        bot = _StubBot(topics=[])
        collector = GuiCollector(bot, browser_lock=lock)

        def boom(_cat):
            raise RuntimeError("simulated browser failure")

        bot.get_topics = boom  # type: ignore[assignment]

        with pytest.raises(RuntimeError, match="simulated"):
            _run(runner, collector.fetch_topics(LATEST))

        assert lock.is_held() is False


# ---------------------------------------------------------------------------
# KIND marker symmetry with WatchRun.collector
# ---------------------------------------------------------------------------


def test_kind_matches_watch_run_literal() -> None:
    assert GuiCollector.KIND == "gui"
