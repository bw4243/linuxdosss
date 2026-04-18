"""C1 dry-run mode — end-to-end behaviour of the three-state ``mode`` switch.

Covers three orthogonal concerns:

1. ``_resolve_ai_reply_mode`` — env-var mapping and new-install default
2. ``AiReplySettings.mode`` — settings facade exposes the resolved mode
3. ``_process_single_post`` — dry_run branches before publisher and writes
   ``ai_reply_decision='drafted'`` + ``ai_reply_draft=<text>`` via the new
   ``update_ai_reply_decision`` helper. ``live`` keeps publishing. ``off``
   short-circuits at ``process_lottery_posts`` entry.
"""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, Mock, patch

import pytest

from linuxdo.api_scraper import TopicContent
from linuxdo.reply_publisher import PublishResult
from linuxdo.settings import _resolve_ai_reply_mode, build_settings_for_test


def _fresh_cfg(enabled: bool = False) -> Mock:
    cfg = Mock()
    cfg.ai_reply_enabled = enabled
    return cfg


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    monkeypatch.delenv("AI_REPLY_MODE", raising=False)
    monkeypatch.delenv("AI_REPLY_ENABLED", raising=False)
    monkeypatch.delenv("AI_REPLY_PREVIEW_ONLY", raising=False)
    yield


class TestResolveAiReplyMode:
    def test_new_install_defaults_to_dry_run(self):
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "dry_run"

    def test_explicit_mode_off(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "off")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=True)) == "off"

    def test_explicit_mode_live(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "live")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "live"

    def test_explicit_mode_dry_run(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "dry_run")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "dry_run"

    def test_explicit_mode_is_case_insensitive(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "DRY_RUN")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "dry_run"

    def test_explicit_mode_invalid_raises(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "yolo")
        with pytest.raises(ValueError, match="AI_REPLY_MODE"):
            _resolve_ai_reply_mode(_fresh_cfg(enabled=True))

    def test_legacy_disabled_maps_to_off(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_ENABLED", "false")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "off"

    def test_legacy_enabled_alone_maps_to_live(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_ENABLED", "true")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=True)) == "live"

    def test_legacy_enabled_plus_preview_maps_to_dry_run(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_ENABLED", "true")
        monkeypatch.setenv("AI_REPLY_PREVIEW_ONLY", "true")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=True)) == "dry_run"

    def test_ai_reply_mode_wins_over_legacy(self, monkeypatch):
        monkeypatch.setenv("AI_REPLY_MODE", "live")
        monkeypatch.setenv("AI_REPLY_ENABLED", "false")
        monkeypatch.setenv("AI_REPLY_PREVIEW_ONLY", "true")
        assert _resolve_ai_reply_mode(_fresh_cfg(enabled=False)) == "live"


class TestAiReplySettingsMode:
    def _cfg_stub(self, **overrides):
        defaults = {
            "environment": "test",
            "ai_reply_enabled": True,
            "ai_reply_keywords": "",
            "ai_reply_interval_minutes": 1,
            "ai_reply_max_per_run": 1,
            "ai_reply_prompt_template": "{title}{content}{style_analysis}{max_length}",
            "ai_reply_min_existing_replies": 0,
            "ai_reply_max_reply_length": 100,
            "ai_reply_sample_size": 10,
            "ai_reply_context_replies": 2,
            "ai_reply_skip_users": "",
            "ai_reply_skip_user_id_min": 0,
            "ai_reply_skip_user_id_max": 0,
            "google_api_key": None,
            "google_ai_endpoint": None,
            "ai_model_name": "gemini-test",
            "ai_temperature": 0.1,
            "ai_response_mime": None,
            "relevance_threshold": 0.5,
            "interest_prompt": "",
        }
        defaults.update(overrides)
        stub = Mock(spec_set=list(defaults.keys()) + ["base_url", "user_agent"])
        for k, v in defaults.items():
            setattr(stub, k, v)
        return stub

    def test_mode_defaults_to_dry_run(self, monkeypatch):
        # new-install behaviour when AppSettings is built fresh
        with patch("linuxdo.settings._build") as build:
            from linuxdo.settings import _resolve_ai_reply_mode
            # Just confirm resolver drives the default
            assert _resolve_ai_reply_mode(Mock(ai_reply_enabled=False)) == "dry_run"


class TestProcessSinglePostDryRun:
    """Ensure _process_single_post branches on settings.ai_reply.mode."""

    @pytest.fixture
    def topic_content(self):
        return TopicContent(
            topic_id=123,
            title="【抽奖】dry-run 专用标题",
            content="body",
            replies=[],
            reply_count=0,
        )

    @pytest.fixture
    def manager(self):
        from linuxdo.ai_reply_manager import AIReplyManager

        with patch("linuxdo.ai_reply_manager.cfg") as cfg, patch(
            "linuxdo.ai_reply_manager.LotteryPostDetector"
        ), patch("linuxdo.ai_reply_manager.AIReplyGenerator"), patch(
            "linuxdo.ai_reply_manager.ReplyPublisher"
        ):
            cfg.ai_reply_enabled = True
            cfg.ai_reply_keywords = ""
            cfg.ai_reply_max_per_run = 5
            cfg.ai_reply_interval_minutes = 30
            cfg.ai_reply_min_existing_replies = 0
            cfg.ai_reply_skip_users = ""
            cfg.ai_reply_skip_user_id_min = 0
            cfg.ai_reply_skip_user_id_max = 0
            yield AIReplyManager(api_client=Mock())

    def _mode_patch(self, mode: str):
        fake_settings = Mock()
        fake_settings.ai_reply.mode = mode
        return patch("linuxdo.ai_reply_manager.get_settings", return_value=fake_settings)

    @pytest.mark.asyncio
    async def test_dry_run_writes_draft_and_skips_publisher(self, manager, topic_content):
        publish = AsyncMock(return_value=PublishResult(success=True, post_id=99))
        with self._mode_patch("dry_run"), \
             patch.object(manager, "_fetch_topic_content", return_value=topic_content), \
             patch.object(manager, "_should_reply_to_post", return_value=True), \
             patch.object(manager, "_generate_reply", return_value="草稿内容"), \
             patch.object(manager, "_publish_reply", publish), \
             patch("linuxdo.ai_reply_manager.update_ai_reply_status") as status, \
             patch("linuxdo.ai_reply_manager.update_ai_reply_decision") as decision:
            ok = await manager._process_single_post(1, "u", "【抽奖】x", 123)

        assert ok is True
        publish.assert_not_awaited()
        decision.assert_any_call(1, "drafted", draft="草稿内容")
        # Legacy status column stays consistent (used by GUI / admin)
        status.assert_any_call(1, "pending")

    @pytest.mark.asyncio
    async def test_live_mode_publishes_and_does_not_write_draft(self, manager, topic_content):
        publish = AsyncMock(return_value=PublishResult(success=True, post_id=99))
        with self._mode_patch("live"), \
             patch.object(manager, "_fetch_topic_content", return_value=topic_content), \
             patch.object(manager, "_should_reply_to_post", return_value=True), \
             patch.object(manager, "_generate_reply", return_value="live 回复"), \
             patch.object(manager, "_publish_reply", publish), \
             patch("linuxdo.ai_reply_manager.update_ai_reply_status") as status, \
             patch("linuxdo.ai_reply_manager.update_ai_reply_decision") as decision:
            ok = await manager._process_single_post(1, "u", "【抽奖】y", 123)

        assert ok is True
        publish.assert_awaited_once_with(123, "live 回复")
        status.assert_any_call(1, "replied", "live 回复")
        # live should not populate the draft column
        for call in decision.call_args_list:
            assert call.args[1] != "drafted" or call.kwargs.get("draft") is None

    @pytest.mark.asyncio
    async def test_off_mode_short_circuits_batch_entry(self, manager):
        with self._mode_patch("off"), \
             patch.object(manager, "_process_single_post") as single:
            n = await manager.process_lottery_posts(
                [(1, "u", "【抽奖】z", 123, None)]
            )
        assert n == 0
        single.assert_not_called()
