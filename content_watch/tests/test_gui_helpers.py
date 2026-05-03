"""Tests for content_watch.gui_helpers (P0-5).

The DoD is "watch collector only depends on these helpers, not on Bot
write methods directly". The headline guard test is therefore a stub
Bot whose write surface (do_like / browse_topic / start / stop /
ai_reply_run) is recorded — any helper invocation that touches one of
these would flip a flag and fail the test.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent

from content_watch.gui_helpers import (
    GuiTopicContent,
    read_topic_content,
    read_topic_payload,
    read_topics,
)


# Method names that constitute Bot's write surface as far as the watch
# helpers are concerned. Any call lands in ``write_calls``; the suite
# asserts the list stays empty after each helper invocation.
WRITE_METHODS = (
    "do_like",
    "browse_topic",
    "start",
    "stop",
    "close",
    "_run_ai_coro",
    "_handle_ai_reply",
)


class _StubBot:
    """Minimal stub matching the ReadOnlyBot Protocol.

    Records read calls (so the tests can assert forwarding) and write
    calls (so the tests can assert the helpers never touched them).
    """

    def __init__(
        self,
        *,
        topics_response: Optional[List[Any]] = None,
        topic_content_response: Optional[Tuple[TopicContent, int]] = None,
        payload_response: Optional[Any] = None,
    ) -> None:
        self._topics = topics_response if topics_response is not None else []
        self._topic_content = topic_content_response
        self._payload = payload_response
        self.read_calls: List[Tuple[str, tuple]] = []
        self.write_calls: List[Tuple[str, tuple]] = []

    # Read surface (matches the Protocol)

    def get_topics(self, cat: Any) -> List[Any]:
        self.read_calls.append(("get_topics", (cat,)))
        return list(self._topics)

    def _collect_current_topic_content(
        self, topic: Any
    ) -> Optional[Tuple[TopicContent, int]]:
        self.read_calls.append(("_collect_current_topic_content", (topic,)))
        return self._topic_content

    def _fetch_topic_payload_via_browser_session(
        self, topic_id: int
    ) -> Optional[Any]:
        self.read_calls.append(
            ("_fetch_topic_payload_via_browser_session", (topic_id,))
        )
        return self._payload

    # Write surface — the helpers must never touch these.
    # ``__getattr__`` fallback would also work, but spelling the names
    # explicitly means a typo in WRITE_METHODS doesn't silently turn
    # an assertion into a no-op.

    def do_like(self, *args: Any, **kwargs: Any) -> None:
        self.write_calls.append(("do_like", args))

    def browse_topic(self, *args: Any, **kwargs: Any) -> bool:
        self.write_calls.append(("browse_topic", args))
        return False

    def start(self, *args: Any, **kwargs: Any) -> bool:
        self.write_calls.append(("start", args))
        return True

    def stop(self, *args: Any, **kwargs: Any) -> None:
        self.write_calls.append(("stop", args))

    def close(self, *args: Any, **kwargs: Any) -> None:
        self.write_calls.append(("close", args))

    def _run_ai_coro(self, *args: Any, **kwargs: Any) -> Any:
        self.write_calls.append(("_run_ai_coro", args))
        return None

    def _handle_ai_reply(self, *args: Any, **kwargs: Any) -> None:
        self.write_calls.append(("_handle_ai_reply", args))


# ---------------------------------------------------------------------------
# read_topics
# ---------------------------------------------------------------------------


class TestReadTopics:
    def test_forwards_to_bot_get_topics(self) -> None:
        cat = {"n": "Welfare", "u": "/c/welfare/36"}
        bot = _StubBot(topics_response=[{"id": 1, "title": "VPS"}, {"id": 2, "title": "GPU"}])

        result = read_topics(bot, cat)

        assert result == [{"id": 1, "title": "VPS"}, {"id": 2, "title": "GPU"}]
        assert bot.read_calls == [("get_topics", (cat,))]
        assert bot.write_calls == []

    def test_returns_independent_list(self) -> None:
        bot = _StubBot(topics_response=[{"id": 1}])
        result = read_topics(bot, {})
        # Mutating the returned list must not echo back into the Bot.
        result.append({"id": 999})
        again = read_topics(bot, {})
        assert again == [{"id": 1}]


# ---------------------------------------------------------------------------
# read_topic_content
# ---------------------------------------------------------------------------


class TestReadTopicContent:
    def test_wraps_tuple_into_named_record(self) -> None:
        replies = [Reply(user_id=2, username="bob", content="hey", created_at="2026-01-02")]
        content = TopicContent(
            topic_id=12345,
            title="VPS deal",
            content="cheap VPS",
            replies=replies,
            reply_count=1,
        )
        bot = _StubBot(topic_content_response=(content, 42))

        result = read_topic_content(bot, {"id": 12345})

        assert isinstance(result, GuiTopicContent)
        assert result.content is content
        assert result.main_author_id == 42
        assert bot.read_calls == [("_collect_current_topic_content", ({"id": 12345},))]
        assert bot.write_calls == []

    def test_returns_none_when_bot_returns_none(self) -> None:
        bot = _StubBot(topic_content_response=None)
        assert read_topic_content(bot, {"id": 1}) is None
        assert bot.write_calls == []


# ---------------------------------------------------------------------------
# read_topic_payload
# ---------------------------------------------------------------------------


class TestReadTopicPayload:
    def test_forwards_topic_id(self) -> None:
        payload = {"ok": True, "posts": [{"post_number": 1, "content": "first"}]}
        bot = _StubBot(payload_response=payload)

        result = read_topic_payload(bot, 12345)

        assert result is payload
        assert bot.read_calls == [
            ("_fetch_topic_payload_via_browser_session", (12345,))
        ]
        assert bot.write_calls == []

    def test_returns_none_passthrough(self) -> None:
        bot = _StubBot(payload_response=None)
        assert read_topic_payload(bot, 99) is None
        assert bot.write_calls == []


# ---------------------------------------------------------------------------
# Headline DoD test: write surface stays untouched
# ---------------------------------------------------------------------------


class TestNoWritesAcrossAllHelpers:
    """Run every helper, then assert no write method ever fired.

    The whole point of P0-5 is that the watch fallback collector
    (P0-7) never triggers brush / like / AI reply via the Bot. If a
    future refactor accidentally has a helper call ``bot.do_like``
    this test fails before that change can be merged.
    """

    def test_write_surface_never_called(self) -> None:
        replies = [Reply(user_id=2, username="bob", content="hey", created_at="2026-01-02")]
        content = TopicContent(
            topic_id=1, title="t", content="c", replies=replies, reply_count=1
        )
        bot = _StubBot(
            topics_response=[{"id": 1}],
            topic_content_response=(content, 11),
            payload_response={"ok": True, "posts": []},
        )

        read_topics(bot, {})
        read_topic_content(bot, {"id": 1})
        read_topic_payload(bot, 1)

        assert bot.write_calls == [], (
            f"Helpers touched bot write surface: {bot.write_calls}"
        )
        # Sanity check that the read surface WAS exercised — otherwise
        # the all-empty assertion would also pass for a no-op.
        assert len(bot.read_calls) == 3
