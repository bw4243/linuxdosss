"""Tests for AIReplyGenerator (AIService-injected, post-genai refactor).

The legacy ``@patch('linuxdo.ai_reply_generator.genai')`` shape was
abandoned when the generator switched to the ``AIService`` abstraction in
``linuxdo/ai/``. These tests inject a mock ``AIService`` directly via the
constructor and patch only the lightweight attributes of ``cfg`` that the
generator actually reads.

``_make_generator`` is a context manager so ``cfg`` stays patched for the
full body of each test — the generator reads several config attributes
lazily (during ``generate_reply`` / ``_validate_and_filter_reply``), not
just at construction time.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from typing import Any, Iterator
from unittest.mock import MagicMock, patch

import pytest

from linuxdo.ai_reply_generator import (
    AIReplyGenerator,
    ConfigurationError,
    ReplyGenerationError,
)
from linuxdo.api_scraper import Reply, TopicContent


# --- Shared helpers -----------------------------------------------------


def _make_ai_service(*, text: str = "感谢楼主分享，参与一下！", json_payload: Any = None) -> MagicMock:
    """Build a Mock that quacks like ``linuxdo.ai.service.AIService``."""
    service = MagicMock(name="AIService")
    service.backend = MagicMock(name="AIBackend")
    service.backend.name = "mock_backend"
    service.generate_text = MagicMock(return_value=text)
    service.generate_json = MagicMock(return_value=(json_payload if json_payload is not None else {}))
    return service


def _default_cfg_overrides() -> dict[str, Any]:
    """Sane defaults for cfg attributes the generator touches."""
    return {
        "ai_api_key": "test_api_key",
        "google_api_key": "test_api_key",
        "ai_base_url": None,
        "google_ai_endpoint": None,
        "ai_backend": "openai_compatible",
        "ai_response_mime": None,
        "ai_model_fallbacks": (),
        "ai_model_name": "gemini-1.5-flash",
        "ai_temperature": 0.1,
        "ai_timeout_seconds": 30.0,
        "ai_reply_min_existing_replies": 1,
        "ai_reply_context_replies": 2,
        "ai_reply_min_reply_length": 5,
        "ai_reply_max_reply_length": 200,
        "ai_reply_keywords": "抽奖,赠送",
        "ai_reply_exclude_keywords": "",
        "ai_reply_skip_users": "",
        "ai_reply_skip_user_id_min": 0,
        "ai_reply_skip_user_id_max": 0,
        "ai_reply_max_per_run": 5,
        "ai_reply_interval_minutes": 0,
        "ai_reply_sample_size": 10,
        "ai_reply_prompt_template": (
            "标题={title}\n正文={content}\n风格={style_analysis}\n"
            "示例={replies_examples}\n上限={max_length}"
        ),
        "base_url": "https://linux.do",
    }


@contextmanager
def _patched_cfg(**overrides: Any) -> Iterator[MagicMock]:
    """Patch ``cfg`` references used by the generator and the AI factory."""
    merged = _default_cfg_overrides() | overrides
    with patch("linuxdo.ai_reply_generator.cfg") as mock_cfg, patch(
        "linuxdo.ai.factory.cfg", new=mock_cfg
    ):
        for key, value in merged.items():
            setattr(mock_cfg, key, value)
        yield mock_cfg


@contextmanager
def _make_generator(
    *,
    ai_service: MagicMock | None = None,
    cfg_overrides: dict[str, Any] | None = None,
) -> Iterator[tuple[AIReplyGenerator, MagicMock]]:
    """Yield (generator, ai_service) with cfg patched for the whole block."""
    service = ai_service if ai_service is not None else _make_ai_service()
    with _patched_cfg(**(cfg_overrides or {})):
        generator = AIReplyGenerator(ai_service=service)
        yield generator, service


def _topic(
    *,
    title: str = "【抽奖活动】免费送书籍",
    content: str = "这是一个抽奖活动，免费送出技术书籍给大家。",
    replies: list[Reply] | None = None,
) -> TopicContent:
    if replies is None:
        replies = [
            Reply(user_id=1, username="user1", content="感谢分享，支持一下", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="不错的活动，参与支持", created_at="2024-01-01"),
            Reply(user_id=3, username="user3", content="谢谢楼主，试试运气", created_at="2024-01-01"),
        ]
    return TopicContent(
        topic_id=12345,
        title=title,
        content=content,
        replies=replies,
        reply_count=len(replies),
    )


# --- Style analysis (no AI service touched) -----------------------------


class TestReplyStyleAnalysis:
    """Style analysis is pure-Python; no AI calls needed."""

    def test_analyze_empty_replies(self):
        with _make_generator() as (gen, _):
            analysis = gen._analyze_reply_style([])
        assert analysis.avg_length == 20
        assert analysis.median_length == 15
        assert analysis.common_patterns == []
        assert analysis.tone == "casual"
        assert analysis.has_emojis is False
        assert analysis.has_mentions is False
        assert analysis.language_style == "chinese"

    def test_analyze_basic_replies(self):
        replies = [
            Reply(user_id=1, username="u1", content="感谢分享，支持一下", created_at=""),
            Reply(user_id=2, username="u2", content="不错的活动，参与支持", created_at=""),
            Reply(user_id=3, username="u3", content="谢谢楼主，试试运气", created_at=""),
        ]
        with _make_generator() as (gen, _):
            analysis = gen._analyze_reply_style(replies)
        assert analysis.avg_length > 0
        assert analysis.median_length > 0
        assert "感谢表达" in analysis.common_patterns
        assert "支持表达" in analysis.common_patterns
        assert "参与表达" in analysis.common_patterns
        assert analysis.tone == "casual"
        assert analysis.language_style == "chinese"

    def test_analyze_enthusiastic_replies(self):
        replies = [
            Reply(user_id=1, username="u1", content="哈哈哈！！！太好了", created_at=""),
            Reply(user_id=2, username="u2", content="支持！！赞一个", created_at=""),
        ]
        with _make_generator() as (gen, _):
            assert gen._analyze_reply_style(replies).tone == "enthusiastic"

    def test_analyze_formal_replies(self):
        replies = [
            Reply(user_id=1, username="u1", content="请问这个活动如何参与", created_at=""),
            Reply(user_id=2, username="u2", content="感谢您的分享", created_at=""),
        ]
        with _make_generator() as (gen, _):
            assert gen._analyze_reply_style(replies).tone == "formal"

    def test_analyze_replies_with_emojis(self):
        replies = [
            Reply(user_id=1, username="u1", content="支持一下 😊", created_at=""),
            Reply(user_id=2, username="u2", content="不错 👍", created_at=""),
        ]
        with _make_generator() as (gen, _):
            assert gen._analyze_reply_style(replies).has_emojis is True

    def test_analyze_replies_with_mentions(self):
        replies = [
            Reply(user_id=1, username="u1", content="@楼主 感谢分享", created_at=""),
            Reply(user_id=2, username="u2", content="支持 @admin", created_at=""),
        ]
        with _make_generator() as (gen, _):
            assert gen._analyze_reply_style(replies).has_mentions is True


# --- Construction / model wiring ---------------------------------------


class TestAIReplyGenerator:
    """End-to-end behaviour with an injected mock ``AIService``."""

    def test_initialization_without_api_key_raises_configuration_error(self):
        """Missing API key surfaces as ConfigurationError, regardless of legacy alias."""
        with _patched_cfg(ai_api_key=None, google_api_key=None):
            with pytest.raises(ConfigurationError, match="AI API key not configured"):
                AIReplyGenerator()

    def test_initialization_uses_injected_ai_service(self):
        """When ai_service is injected, the factory must NOT be called."""
        with patch("linuxdo.ai_reply_generator.build_ai_service_from_config") as factory:
            with _make_generator() as (gen, service):
                assert gen.ai_service is service
                assert gen.model is service.backend
            factory.assert_not_called()

    def test_initialization_falls_back_to_factory(self):
        """Without injection the generator builds via ``build_ai_service_from_config``."""
        fake_service = _make_ai_service()
        with _patched_cfg():
            with patch(
                "linuxdo.ai_reply_generator.build_ai_service_from_config",
                return_value=fake_service,
            ) as factory:
                generator = AIReplyGenerator()
            assert generator.ai_service is fake_service
            factory.assert_called_once_with()

    def test_generate_reply_no_existing_replies(self):
        """Empty reply list short-circuits without invoking the AI service."""
        with _make_generator() as (gen, service):
            topic = _topic(replies=[])
            result = asyncio.run(gen.generate_reply(topic))
        assert result is None
        service.generate_text.assert_not_called()

    def test_generate_reply_insufficient_replies(self):
        """Below ``ai_reply_min_existing_replies`` the generator skips."""
        with _make_generator(cfg_overrides={"ai_reply_min_existing_replies": 3}) as (gen, service):
            replies = [Reply(user_id=1, username="u1", content="支持一下", created_at="")]
            result = asyncio.run(gen.generate_reply(_topic(replies=replies)))
        assert result is None
        service.generate_text.assert_not_called()

    def test_generate_reply_success_returns_validated_text(self):
        """Happy path: AI text comes back, validation passes, value is returned."""
        service = _make_ai_service(text="感谢楼主分享，支持一下！")
        with _make_generator(ai_service=service) as (gen, _):
            result = asyncio.run(gen.generate_reply(_topic()))
        assert result == "感谢楼主分享，支持一下！"
        assert service.generate_text.call_count == 1

    def test_generate_reply_ai_failure_propagates(self):
        """``AIService.generate_text`` exceptions must surface as ReplyGenerationError."""
        service = _make_ai_service()
        service.generate_text.side_effect = RuntimeError("AI API error")
        with _make_generator(ai_service=service) as (gen, _):
            with pytest.raises(ReplyGenerationError):
                asyncio.run(gen.generate_reply(_topic()))

    def test_build_reply_prompt_contains_topic_and_examples(self):
        replies = [
            Reply(user_id=1, username="u1", content="感谢分享", created_at=""),
            Reply(user_id=2, username="u2", content="支持一下", created_at=""),
        ]
        topic = _topic(replies=replies)
        with _make_generator() as (gen, _):
            style = gen._analyze_reply_style(replies)
            prompt = gen._build_reply_prompt(topic, style)
        assert topic.title in prompt
        assert "这是一个抽奖活动" in prompt
        assert "感谢分享" in prompt
        assert "支持一下" in prompt
        assert "200" in prompt  # max_length placeholder

    def test_build_reply_prompt_supports_editable_template(self):
        custom_template = (
            "标题={title}\n"
            "正文={content}\n"
            "风格={style_analysis}\n"
            "要求={requirements_text}\n"
            "示例={replies_examples}\n"
            "区间={target_length_min}-{target_length_max}\n"
            "下限={min_length}\n"
            "上限={max_length}"
        )
        replies = [
            Reply(user_id=1, username="user1", content="感谢楼主，想拿来学习提效", created_at=""),
            Reply(user_id=2, username="user2", content="支持一下，刚好能用在项目里", created_at=""),
        ]
        topic = _topic(replies=replies)
        requirements = type(
            "Req",
            (),
            {"has_requirements": True, "requirements_text": "说一下用途", "key_points": ["真实用途"]},
        )()
        with _make_generator(
            cfg_overrides={
                "ai_reply_min_reply_length": 20,
                "ai_reply_prompt_template": custom_template,
            }
        ) as (gen, _):
            style = gen._analyze_reply_style(replies)
            prompt = gen._build_reply_prompt(topic, style, requirements)
        assert "标题=【抽奖活动】免费送书籍" in prompt
        assert "要求=说一下用途" in prompt
        assert "示例=1. user1:" in prompt
        assert "下限=20" in prompt
        assert "上限=200" in prompt


# --- Reply content validation ------------------------------------------


class TestReplyValidation:
    """``_validate_and_filter_reply`` is pure logic — no AI calls."""

    def test_validate_empty_content(self):
        with _make_generator() as (gen, _):
            assert gen._validate_and_filter_reply("") is None
            assert gen._validate_and_filter_reply("   ") is None

    def test_validate_too_short_content(self):
        with _make_generator(cfg_overrides={"ai_reply_min_reply_length": 5}) as (gen, _):
            assert gen._validate_and_filter_reply("好") is None
            assert gen._validate_and_filter_reply("支持") is None

    def test_validate_too_short_content_respects_forum_min_length(self):
        with _make_generator(cfg_overrides={"ai_reply_min_reply_length": 20}) as (gen, _):
            assert gen._validate_and_filter_reply("感谢楼主分享，支持一下！") is None
            assert gen.last_failure_reason == "reply_too_short"
            valid = "感谢楼主分享福利，正好想拿来学习和做项目测试。"
            assert gen._validate_and_filter_reply(valid) == valid

    def test_validate_too_long_content_truncates(self):
        with _make_generator(cfg_overrides={"ai_reply_max_reply_length": 50}) as (gen, _):
            long_content = "感谢楼主分享这个抽奖活动，正好想拿来学习和做项目测试。" * 5
            result = gen._validate_and_filter_reply(long_content)
        assert result is not None
        assert len(result) <= 50

    def test_validate_forbidden_patterns(self):
        with _make_generator() as (gen, _):
            for content in [
                "我是一个AI助手，感谢分享",
                "作为AI，我觉得这个活动不错",
                "这是人工智能生成的回复",
                "机器人自动回复：支持一下",
            ]:
                assert gen._validate_and_filter_reply(content) is None

    def test_validate_valid_content(self):
        with _make_generator() as (gen, _):
            for content in [
                "感谢楼主分享，支持一下！",
                "不错的活动，参与支持",
                "谢谢分享，试试运气",
                "好活动，来参与一下",
            ]:
                assert gen._validate_and_filter_reply(content) == content

    def test_is_too_generic(self):
        with _make_generator() as (gen, _):
            assert gen._is_too_generic("好") is True
            assert gen._is_too_generic("支持") is True
            assert gen._is_too_generic("谢谢") is True
            assert gen._is_too_generic("哈哈哈哈哈哈") is True
            assert gen._is_too_generic("感谢楼主分享") is False
            assert gen._is_too_generic("不错的活动") is False

    def test_is_lottery_relevant(self):
        with _make_generator() as (gen, _):
            for content in [
                "参与抽奖活动",
                "感谢分享，支持一下",
                "试试运气",
                "好活动",
                "谢谢楼主",
                "不错的抽奖活动",
                "抽个红包回回血，希望能中一次",
                "最近正缺额度跑项目，希望能中个 token",
                "恭喜飞升，也祝佬友发财来沾点喜气",
            ]:
                assert gen._is_lottery_relevant(content) is True
            for content in [
                "今天天气不错",
                "这个技术问题怎么解决",
                "推荐一个好用的工具",
            ]:
                assert gen._is_lottery_relevant(content) is False


if __name__ == "__main__":
    pytest.main([__file__])
