"""Tests for GUI quota accounting (P2 R4).

Covers:
- generate_reply_for_content(count_on_draft=False) does NOT increment counter
- generate_reply_for_content(count_on_draft=True) increments counter (dry_run)
- record_reply_success() increments counter and updates last_reply_time
- reset_run_counter() resets both counters
- get_stats() includes reply_attempts_this_run
"""

from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai_comment_core.ai_reply_generator import ContentValidation
from ai_comment_core.api_scraper import TopicContent, Reply
from ai_comment_core.settings import reset_settings_cache


_ENV_KEYS = (
    "AI_REPLY_MODE",
    "AI_REPLY_ENABLED",
    "AI_REPLY_VALIDATE_CONTENT",
    "AI_API_KEY",
    "AI_REPLY_TRACE_FULL",
)


@contextmanager
def _clean_env(**overrides: str) -> Iterator[None]:
    saved: dict[str, str] = {}
    for key in _ENV_KEYS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    try:
        with patch.dict(os.environ, overrides, clear=False):
            reset_settings_cache()
            yield
    finally:
        for key in _ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in saved.items():
            os.environ[key] = value
        reset_settings_cache()


def _make_topic_content() -> TopicContent:
    return TopicContent(
        topic_id=42,
        title="抽奖送福利",
        content="这是一个抽奖帖子",
        reply_count=5,
        replies=[
            Reply(user_id=i, username=f"user{i}", content=f"reply {i}", created_at="2026-01-01")
            for i in range(5)
        ],
    )


def _make_manager():
    """Create an AIReplyManager with mocked dependencies."""
    with patch("ai_comment_core.ai_reply_manager.LinuxDoAPIClient"):
        with patch("ai_comment_core.ai_reply_manager.AIReplyGenerator"):
            with patch("ai_comment_core.ai_reply_manager.ReplyPublisher"):
                from ai_comment_core.ai_reply_manager import AIReplyManager
                manager = AIReplyManager.__new__(AIReplyManager)
                manager.api_client = MagicMock()
                manager.topic_content_fetcher = MagicMock()
                manager.topic_content_fetcher.has_enough_replies.return_value = True
                manager.topic_content_fetcher.should_skip_author.return_value = False
                manager.trace_logger = MagicMock()
                manager.lottery_detector = MagicMock()
                manager.lottery_detector.is_lottery_post.return_value = True
                manager.lottery_detector.get_lottery_keywords.return_value = ["抽奖"]
                manager.lottery_detector.get_matched_keywords.return_value = ["抽奖"]
                manager.lottery_detector.get_matched_excluded_keywords.return_value = []
                manager.ai_reply_generator = MagicMock()
                manager.ai_reply_generator.validate_content = AsyncMock(
                    return_value=ContentValidation(
                        is_lottery_related=True, is_phishing=False, reason="ok"
                    )
                )
                manager.ai_reply_generator.generate_reply = AsyncMock(
                    return_value="generated reply text"
                )
                manager.reply_publisher = MagicMock()
                manager.last_generate_failure_reason = ""
                manager.last_generate_failure_detail = ""
                manager.last_review_reason = ""
                manager.last_review_detail = ""
                manager.last_reply_time = None
                manager.reply_count_this_run = 0
                manager.reply_attempts_this_run = 0
                manager.max_replies_per_run = 5
                manager.reply_interval_minutes = 0
                manager.skip_users = []
                return manager


class TestCountOnDraft:
    """Test count_on_draft parameter behavior."""

    def test_count_on_draft_true_increments_counter(self):
        """Default (count_on_draft=True): dry_run drafts count toward quota."""
        manager = _make_manager()
        topic = _make_topic_content()

        assert manager.reply_count_this_run == 0

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic, count_on_draft=True)
            )

        assert skipped is False
        assert reply == "generated reply text"
        assert manager.reply_count_this_run == 1
        assert manager.last_reply_time is not None

    def test_count_on_draft_false_does_not_increment(self):
        """GUI live mode (count_on_draft=False): counter stays at 0."""
        manager = _make_manager()
        topic = _make_topic_content()

        assert manager.reply_count_this_run == 0

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic, count_on_draft=False)
            )

        assert skipped is False
        assert reply == "generated reply text"
        assert manager.reply_count_this_run == 0
        assert manager.last_reply_time is None


class TestRecordReplySuccess:
    """Test record_reply_success() method."""

    def test_increments_counter_and_updates_time(self):
        manager = _make_manager()
        assert manager.reply_count_this_run == 0
        assert manager.last_reply_time is None

        manager.record_reply_success()

        assert manager.reply_count_this_run == 1
        assert manager.last_reply_time is not None
        assert isinstance(manager.last_reply_time, datetime)

    def test_multiple_calls_accumulate(self):
        manager = _make_manager()
        manager.record_reply_success()
        manager.record_reply_success()
        manager.record_reply_success()
        assert manager.reply_count_this_run == 3


class TestRecordReplyAttempt:
    """Test record_reply_attempt() method."""

    def test_increments_attempts(self):
        manager = _make_manager()
        assert manager.reply_attempts_this_run == 0
        manager.record_reply_attempt()
        assert manager.reply_attempts_this_run == 1


class TestResetRunCounter:
    """Test reset_run_counter() resets both counters."""

    def test_resets_both_counters(self):
        manager = _make_manager()
        manager.reply_count_this_run = 3
        manager.reply_attempts_this_run = 5

        manager.reset_run_counter()

        assert manager.reply_count_this_run == 0
        assert manager.reply_attempts_this_run == 0


class TestGetStats:
    """Test get_stats() includes new fields."""

    def test_includes_attempts_counter(self):
        manager = _make_manager()
        manager.reply_attempts_this_run = 7

        stats = manager.get_stats()

        assert "reply_attempts_this_run" in stats
        assert stats["reply_attempts_this_run"] == 7
        assert stats["run_count"] == 0
        assert stats["run_limit"] == 5


class TestLivePublishFailureDoesNotCount:
    """Integration scenario: live publish failure must not increment counter."""

    def test_failed_publish_no_increment(self):
        """Simulates GUI live flow: generate with count_on_draft=False,
        then do NOT call record_reply_success (publish failed)."""
        manager = _make_manager()
        topic = _make_topic_content()

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic, count_on_draft=False)
            )

        assert skipped is False
        assert reply is not None
        # Simulate publish failure: do NOT call record_reply_success
        assert manager.reply_count_this_run == 0

    def test_successful_publish_increments(self):
        """Simulates GUI live flow: generate with count_on_draft=False,
        then call record_reply_success (publish succeeded)."""
        manager = _make_manager()
        topic = _make_topic_content()

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic, count_on_draft=False)
            )

        assert skipped is False
        # Simulate publish success
        manager.record_reply_success()
        assert manager.reply_count_this_run == 1
