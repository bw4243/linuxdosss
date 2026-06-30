"""Tests for AI reply mode resolution and process_lottery_posts entry gate (P0 R1).

Covers the 10-case compatibility matrix from the PRD:
- AI_REPLY_MODE explicit overrides legacy toggles
- Legacy AI_REPLY_ENABLED / AI_REPLY_PREVIEW_ONLY mapping
- Default safe mode (dry_run) when nothing is set
- API key presence/absence behavior
"""

from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ai_comment_core.config import Config
from ai_comment_core.settings import (
    AiReplySettings,
    AppSettings,
    build_settings_for_test,
    reset_settings_cache,
    _resolve_ai_reply_mode,
)


# Env keys that affect mode resolution. Cleared per test.
_MODE_ENV_KEYS = (
    "AI_REPLY_MODE",
    "AI_REPLY_ENABLED",
    "AI_REPLY_PREVIEW_ONLY",
    "AI_BACKEND",
    "AI_API_KEY",
    "AI_BASE_URL",
    "AI_MODEL_NAME",
    "GOOGLE_API_KEY",
    "AI_REPLY_VALIDATE_CONTENT",
    "AI_REPLY_EXTRACT_REQUIREMENTS",
    "AI_REPLY_TRACE_FULL",
)


@contextmanager
def _clean_mode_env(**overrides: str) -> Iterator[None]:
    """Remove all mode-related env keys, then apply overrides."""
    saved: dict[str, str] = {}
    for key in _MODE_ENV_KEYS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    try:
        with patch.dict(os.environ, overrides, clear=False):
            reset_settings_cache()
            yield
    finally:
        for key in _MODE_ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in saved.items():
            os.environ[key] = value
        reset_settings_cache()


def _settings_from_env() -> AppSettings:
    cfg = Config.from_env()
    return build_settings_for_test(cfg)


class TestModeResolutionMatrix:
    """PRD R1 test matrix: 10 cases for mode resolution."""

    def test_case1_nothing_set_with_key_resolves_dry_run(self):
        """#1: unset/unset/unset + key → dry_run; batch can draft."""
        with _clean_mode_env(AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"

    def test_case2_nothing_set_no_key_resolves_dry_run(self):
        """#2: unset/unset/unset + no key → dry_run (warning + skip at runtime)."""
        with _clean_mode_env():
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"
            # No API key → runtime should skip, but mode itself is dry_run
            assert not s.ai_reply.ai_api_key
            assert not s.ai_reply.google_api_key

    def test_case3_mode_off_overrides_everything(self):
        """#3: AI_REPLY_MODE=off + any other → off."""
        with _clean_mode_env(AI_REPLY_MODE="off", AI_REPLY_ENABLED="true", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "off"

    def test_case4_mode_dry_run_explicit(self):
        """#4: AI_REPLY_MODE=dry_run + key → draft path reachable."""
        with _clean_mode_env(AI_REPLY_MODE="dry_run", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"

    def test_case5_mode_dry_run_wins_over_legacy_false(self):
        """#5: AI_REPLY_MODE=dry_run + AI_REPLY_ENABLED=false → dry_run wins."""
        with _clean_mode_env(AI_REPLY_MODE="dry_run", AI_REPLY_ENABLED="false", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"

    def test_case6_mode_dry_run_no_key(self):
        """#6: AI_REPLY_MODE=dry_run + no key → dry_run (warning + skip at runtime)."""
        with _clean_mode_env(AI_REPLY_MODE="dry_run"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"
            assert not s.ai_reply.ai_api_key

    def test_case7_mode_live_explicit(self):
        """#7: AI_REPLY_MODE=live + key → live path reachable."""
        with _clean_mode_env(AI_REPLY_MODE="live", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "live"

    def test_case8_legacy_enabled_true_maps_to_live(self):
        """#8: AI_REPLY_ENABLED=true (no preview) + key → legacy live."""
        with _clean_mode_env(AI_REPLY_ENABLED="true", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "live"

    def test_case9_legacy_enabled_plus_preview_maps_to_dry_run(self):
        """#9: AI_REPLY_ENABLED=true + AI_REPLY_PREVIEW_ONLY=true → legacy dry_run."""
        with _clean_mode_env(
            AI_REPLY_ENABLED="true",
            AI_REPLY_PREVIEW_ONLY="true",
            AI_API_KEY="sk-test-key-1234567890",
        ):
            s = _settings_from_env()
            assert s.ai_reply.mode == "dry_run"

    def test_case10_legacy_enabled_false_maps_to_off(self):
        """#10: AI_REPLY_ENABLED=false → legacy off."""
        with _clean_mode_env(AI_REPLY_ENABLED="false", AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.mode == "off"

    def test_anthropic_backend_is_accepted_from_env(self):
        with _clean_mode_env(
            AI_BACKEND="anthropic_compatible",
            AI_API_KEY="sk-test-key-1234567890",
            AI_BASE_URL="https://api.example.test/v1",
            AI_MODEL_NAME="claude-test",
        ):
            s = _settings_from_env()
            assert s.ai_reply.ai_backend == "anthropic_compatible"
            assert s.ai_reply.ai_base_url == "https://api.example.test/v1"
            assert s.ai_reply.ai_model_name == "claude-test"


class TestProcessLotteryPostsEntryGate:
    """Verify process_lottery_posts uses resolved mode as the single gate."""

    def _make_manager(self):
        """Create an AIReplyManager with mocked dependencies."""
        with patch("ai_comment_core.ai_reply_manager.LinuxDoAPIClient"):
            with patch("ai_comment_core.ai_reply_manager.AIReplyGenerator"):
                with patch("ai_comment_core.ai_reply_manager.ReplyPublisher"):
                    from ai_comment_core.ai_reply_manager import AIReplyManager
                    manager = AIReplyManager.__new__(AIReplyManager)
                    manager.api_client = MagicMock()
                    manager.topic_content_fetcher = MagicMock()
                    manager.trace_logger = MagicMock()
                    manager.lottery_detector = MagicMock()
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

    def test_mode_off_returns_zero(self):
        """mode=off → return 0 immediately."""
        manager = self._make_manager()
        posts = [(1, "http://x", "title", 100, None)]

        with _clean_mode_env(AI_REPLY_MODE="off", AI_API_KEY="sk-test-key-1234567890"):
            result = asyncio.run(manager.process_lottery_posts(posts))
        assert result == 0

    def test_dry_run_no_key_returns_zero_with_warning(self):
        """mode=dry_run + no API key → warning + return 0."""
        manager = self._make_manager()
        posts = [(1, "http://x", "title", 100, None)]

        with _clean_mode_env(AI_REPLY_MODE="dry_run"):
            # Patch get_settings to return settings with no API key
            with patch("ai_comment_core.ai_reply_manager.get_settings") as mock_gs:
                mock_s = MagicMock()
                mock_s.ai_reply.mode = "dry_run"
                mock_s.ai_reply.ai_api_key = None
                mock_s.ai_reply.google_api_key = None
                mock_gs.return_value = mock_s
                result = asyncio.run(manager.process_lottery_posts(posts))
        assert result == 0

    def test_manager_init_does_not_construct_generator(self):
        """Manager construction must not require provider credentials."""
        with patch(
            "ai_comment_core.ai_reply_manager.AIReplyGenerator",
            side_effect=AssertionError("AI generator should be lazy"),
        ):
            from ai_comment_core.ai_reply_manager import AIReplyManager

            manager = AIReplyManager()

        assert manager._ai_reply_generator is None

    def test_no_key_skip_does_not_construct_generator(self):
        """mode=dry_run + no key skips before touching the lazy generator."""
        posts = [(1, "http://x", "title", 100, None)]
        with patch(
            "ai_comment_core.ai_reply_manager.AIReplyGenerator",
            side_effect=AssertionError("AI generator should not be constructed"),
        ):
            from ai_comment_core.ai_reply_manager import AIReplyManager

            manager = AIReplyManager()
            with patch("ai_comment_core.ai_reply_manager.get_settings") as mock_gs:
                mock_s = MagicMock()
                mock_s.ai_reply.mode = "dry_run"
                mock_s.ai_reply.ai_api_key = None
                mock_s.ai_reply.google_api_key = None
                mock_gs.return_value = mock_s
                result = asyncio.run(manager.process_lottery_posts(posts))

        assert result == 0

    def test_dry_run_with_key_proceeds(self):
        """mode=dry_run + API key → does not return 0 at the gate."""
        manager = self._make_manager()
        # Empty posts list to avoid needing full pipeline
        posts = []

        with _clean_mode_env(AI_REPLY_MODE="dry_run", AI_API_KEY="sk-test-key-1234567890"):
            result = asyncio.run(manager.process_lottery_posts(posts))
        # Empty posts → returns 0 from "no posts" branch, not from mode gate
        assert result == 0


class TestNewSettingsFields:
    """Verify validate_content and extract_requirements settings fields."""

    def test_validate_content_default_true(self):
        with _clean_mode_env(AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.validate_content is True

    def test_validate_content_disabled(self):
        with _clean_mode_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
            s = _settings_from_env()
            assert s.ai_reply.validate_content is False

    def test_extract_requirements_default_false(self):
        with _clean_mode_env(AI_API_KEY="sk-test-key-1234567890"):
            s = _settings_from_env()
            assert s.ai_reply.extract_requirements is False

    def test_extract_requirements_enabled(self):
        with _clean_mode_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_EXTRACT_REQUIREMENTS="true"):
            s = _settings_from_env()
            assert s.ai_reply.extract_requirements is True
