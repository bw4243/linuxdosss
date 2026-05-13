"""Tests for content validation enforcement before draft/publish (P1 R3).

Covers:
- Validation passes → generation continues
- Phishing detected → skipped
- Not lottery related → skipped
- Timeout → skipped
- Exception → skipped
- AI_REPLY_VALIDATE_CONTENT=false → validation helper not called
- Shared helper is tested directly + one caller smoke test
"""

from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from typing import Iterator, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai_comment_core.ai_reply_generator import ContentValidation
from ai_comment_core.api_scraper import TopicContent, Reply
from ai_comment_core.settings import reset_settings_cache


# Env keys to control for these tests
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


def _make_topic_content(topic_id: int = 42, title: str = "抽奖送福利") -> TopicContent:
    """Create a minimal TopicContent for testing."""
    return TopicContent(
        topic_id=topic_id,
        title=title,
        content="这是一个抽奖帖子的内容",
        reply_count=5,
        replies=[
            Reply(user_id=i, username=f"user{i}", content=f"reply {i}", created_at="2026-01-01")
            for i in range(5)
        ],
    )


def _make_manager():
    """Create an AIReplyManager with mocked dependencies for unit testing."""
    with patch("ai_comment_core.ai_reply_manager.LinuxDoAPIClient"):
        with patch("ai_comment_core.ai_reply_manager.AIReplyGenerator") as MockGen:
            with patch("ai_comment_core.ai_reply_manager.ReplyPublisher"):
                from ai_comment_core.ai_reply_manager import AIReplyManager
                manager = AIReplyManager.__new__(AIReplyManager)
                manager.api_client = MagicMock()
                manager.topic_content_fetcher = MagicMock()
                manager.trace_logger = MagicMock()
                manager.lottery_detector = MagicMock()
                manager.lottery_detector.is_lottery_post.return_value = True
                manager.lottery_detector.get_lottery_keywords.return_value = ["抽奖"]
                manager.lottery_detector.get_matched_keywords.return_value = ["抽奖"]
                manager.lottery_detector.get_matched_excluded_keywords.return_value = []
                manager.ai_reply_generator = MagicMock()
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


class TestValidateContentSafetyHelper:
    """Direct tests for _validate_content_safety shared helper."""

    def test_validation_passes_returns_none(self):
        """When validation passes (is_lottery=True, not phishing), returns None."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=True,
                is_phishing=False,
                reason="Looks like a real lottery post",
            )
        )

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result is None

    def test_phishing_detected_returns_gate_reason(self):
        """Phishing → returns 'validation_phishing'."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=True,
                is_phishing=True,
                reason="Contains suspicious external links",
            )
        )

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result == "validation_phishing"

    def test_not_lottery_returns_gate_reason(self):
        """Not lottery related → returns 'validation_not_lottery'."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=False,
                is_phishing=False,
                reason="This is a technical discussion",
            )
        )

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result == "validation_not_lottery"
        manager.trace_logger.log_review.assert_called()
        trace_payload = manager.trace_logger.log_review.call_args.args[0]
        assert trace_payload["gate_reason"] == "validation_not_lottery"
        assert trace_payload["outcome"] == "skipped"

    def test_timeout_returns_gate_reason(self):
        """Timeout → returns 'validation_timeout'."""
        manager = _make_manager()
        topic = _make_topic_content()

        async def _slow_validate(*args, **kwargs):
            await asyncio.sleep(100)
            return ContentValidation(is_lottery_related=True, is_phishing=False, reason="")

        manager.ai_reply_generator.validate_content = _slow_validate

        # Use a very short timeout by patching settings
        with patch("ai_comment_core.ai_reply_manager.get_settings") as mock_settings:
            mock_s = MagicMock()
            mock_s.ai_reply.validate_content = True
            mock_s.ai_reply.ai_timeout_seconds = 0.01  # 10ms timeout
            mock_s.ai_reply.ai_api_key = "sk-test-key-1234567890"
            mock_s.ai_reply.google_api_key = None
            mock_settings.return_value = mock_s
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result == "validation_timeout"

    def test_exception_returns_gate_reason(self):
        """Exception → returns 'validation_error'."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            side_effect=RuntimeError("AI provider down")
        )

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result == "validation_error"

    def test_validation_disabled_returns_none(self):
        """AI_REPLY_VALIDATE_CONTENT=false → always returns None (bypass)."""
        manager = _make_manager()
        topic = _make_topic_content()

        # Even if validate_content would return phishing, it should not be called
        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=False,
                is_phishing=True,
                reason="Should not matter",
            )
        )

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            result = asyncio.run(manager._validate_content_safety(topic))
        assert result is None
        # validate_content should NOT have been called
        manager.ai_reply_generator.validate_content.assert_not_called()


class TestGenerateReplyForContentWithValidation:
    """Smoke test: generate_reply_for_content integrates validation."""

    def test_validation_blocks_before_generation(self):
        """If validation returns phishing, generation is never attempted."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=True,
                is_phishing=True,
                reason="phishing detected",
            )
        )
        manager.ai_reply_generator.generate_reply = AsyncMock(return_value="fake reply")

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic)
            )

        assert skipped is True
        assert reason == "validation_phishing"
        assert reply is None
        # generate_reply should NOT have been called
        manager.ai_reply_generator.generate_reply.assert_not_called()

    def test_local_gate_blocks_before_validation(self):
        """Cheap local gates should run before AI-backed validation."""
        manager = _make_manager()
        topic = _make_topic_content(title="普通技术讨论")
        manager.lottery_detector.is_lottery_post.return_value = False
        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=True,
                is_phishing=False,
                reason="Should not be called",
            )
        )
        manager.ai_reply_generator.generate_reply = AsyncMock(return_value="fake reply")

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic)
            )

        assert skipped is True
        assert reason == "not_lottery"
        assert reply is None
        manager.ai_reply_generator.validate_content.assert_not_called()
        manager.ai_reply_generator.generate_reply.assert_not_called()

    def test_malformed_validation_result_skips(self):
        """Malformed provider responses should fail closed."""
        manager = _make_manager()
        topic = _make_topic_content()
        manager.ai_reply_generator.validate_content = AsyncMock(return_value={"unexpected": True})
        manager.ai_reply_generator.generate_reply = AsyncMock(return_value="fake reply")

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic)
            )

        assert skipped is True
        assert reason == "validation_error"
        assert reply is None
        manager.ai_reply_generator.generate_reply.assert_not_called()

    def test_validation_passes_allows_generation(self):
        """If validation passes, generation proceeds normally."""
        manager = _make_manager()
        topic = _make_topic_content()

        manager.ai_reply_generator.validate_content = AsyncMock(
            return_value=ContentValidation(
                is_lottery_related=True,
                is_phishing=False,
                reason="ok",
            )
        )
        manager.ai_reply_generator.generate_reply = AsyncMock(return_value="generated reply")
        # Make the gate pass
        manager.topic_content_fetcher.has_enough_replies.return_value = True
        manager.topic_content_fetcher.should_skip_author.return_value = False

        with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
            skipped, reason, reply = asyncio.run(
                manager.generate_reply_for_content(topic)
            )

        assert skipped is False
        assert reply == "generated reply"
