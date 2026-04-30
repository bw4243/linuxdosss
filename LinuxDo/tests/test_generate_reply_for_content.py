"""Tests for AIReplyManager.generate_reply_for_content() — the public facade
introduced for the GUI to call without touching private members.

These tests bypass AIReplyManager.__init__ (which would load Gemini/cfg/etc.)
by using object.__new__ and injecting mock collaborators. That keeps the
tests fast, hermetic, and focused on the facade's branching logic.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from linuxdo.ai_reply_manager import AIReplyManager
from linuxdo.api_scraper import Reply, TopicContent


def _make_manager(
    *,
    is_lottery: bool = True,
    can_reply: bool = True,
    should_reply: bool = True,
    skip_author: bool = False,
    reply_count: int = 0,
    max_replies: int = 5,
    generated_reply: str | None = "hello",
) -> AIReplyManager:
    """Build an AIReplyManager with only the attributes generate_reply_for_content touches."""
    mgr: AIReplyManager = object.__new__(AIReplyManager)

    mgr.lottery_detector = MagicMock()
    mgr.lottery_detector.is_lottery_post.return_value = is_lottery

    mgr.topic_content_fetcher = MagicMock()
    mgr.topic_content_fetcher.should_skip_author.return_value = skip_author

    mgr.reply_count_this_run = reply_count
    mgr.max_replies_per_run = max_replies
    mgr.reply_interval_minutes = 5
    mgr.last_reply_time = None if can_reply else datetime.now()
    mgr.last_generate_failure_reason = ""
    mgr.last_generate_failure_detail = ""

    # Use MagicMock for sync private calls so we don't have to recreate real deps.
    mgr._should_reply_to_post = MagicMock(return_value=should_reply)  # type: ignore[method-assign]
    mgr._generate_reply = AsyncMock(return_value=generated_reply)  # type: ignore[method-assign]
    return mgr


def _topic(title: str = "抽奖送米家空气炸锅", reply_count: int = 3) -> TopicContent:
    replies = [
        Reply(user_id=100 + i, username=f"user{i}", content=f"reply {i}", created_at="")
        for i in range(reply_count)
    ]
    return TopicContent(
        topic_id=42, title=title, content="body", replies=replies, reply_count=len(replies)
    )


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


class TestGenerateReplyForContent:
    def test_success_updates_counter_and_timestamp(self):
        mgr = _make_manager(reply_count=0)
        before = datetime.now()
        skipped, reason, text = _run(mgr.generate_reply_for_content(_topic()))
        assert skipped is False
        assert reason == ""
        assert text == "hello"
        assert mgr.reply_count_this_run == 1
        assert mgr.last_reply_time is not None and mgr.last_reply_time >= before

    def test_not_lottery_short_circuits_before_generate(self):
        mgr = _make_manager(is_lottery=False)
        skipped, reason, text = _run(mgr.generate_reply_for_content(_topic(title="日常水贴")))
        assert (skipped, reason, text) == (True, "not_lottery", None)
        mgr._generate_reply.assert_not_called()
        assert mgr.reply_count_this_run == 0

    def test_max_replies_reached(self):
        mgr = _make_manager(reply_count=5, max_replies=5)
        skipped, reason, _ = _run(mgr.generate_reply_for_content(_topic()))
        assert (skipped, reason) == (True, "max_replies_reached")
        mgr._generate_reply.assert_not_called()

    def test_rate_limited(self):
        mgr = _make_manager(can_reply=False)
        skipped, reason, _ = _run(mgr.generate_reply_for_content(_topic()))
        assert (skipped, reason) == (True, "rate_limited")
        mgr._generate_reply.assert_not_called()

    def test_zero_interval_disables_rate_limit(self):
        mgr = _make_manager(can_reply=False)
        mgr.reply_interval_minutes = 0
        skipped, reason, text = _run(mgr.generate_reply_for_content(_topic()))
        assert skipped is False
        assert reason == ""
        assert text == "hello"
        assert mgr.reply_count_this_run == 1

    def test_author_filtered(self):
        mgr = _make_manager(skip_author=True)
        skipped, reason, _ = _run(
            mgr.generate_reply_for_content(_topic(), main_author_id=99999)
        )
        assert (skipped, reason) == (True, "author_filtered")
        mgr._generate_reply.assert_not_called()

    def test_content_filtered(self):
        mgr = _make_manager(should_reply=False)
        skipped, reason, _ = _run(mgr.generate_reply_for_content(_topic()))
        assert (skipped, reason) == (True, "content_filtered")
        mgr._generate_reply.assert_not_called()

    def test_generate_failed_returns_reason_and_no_accounting(self):
        mgr = _make_manager(generated_reply=None)
        skipped, reason, text = _run(mgr.generate_reply_for_content(_topic()))
        assert (skipped, reason, text) == (True, "generate_failed", None)
        assert mgr.reply_count_this_run == 0
        assert mgr.last_reply_time is None

    def test_generate_failed_surfaces_detailed_reason_when_available(self):
        mgr = _make_manager(generated_reply=None)
        mgr.last_generate_failure_reason = "reply_too_short"
        skipped, reason, text = _run(mgr.generate_reply_for_content(_topic()))
        assert (skipped, reason, text) == (True, "reply_too_short", None)
        assert mgr.reply_count_this_run == 0
        assert mgr.last_reply_time is None

    def test_main_author_id_zero_skips_author_check(self):
        """main_author_id=0 (unknown) should NOT be treated as filtered even if
        should_skip_author would return True for other IDs."""
        mgr = _make_manager(skip_author=True)
        skipped, _, text = _run(mgr.generate_reply_for_content(_topic(), main_author_id=0))
        # Falsy author_id bypasses the filter
        assert skipped is False
        assert text == "hello"
