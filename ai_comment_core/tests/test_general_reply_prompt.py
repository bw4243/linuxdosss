from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from ai_comment_core import config as config_module
from ai_comment_core import ai_reply_generator as generator_module
from ai_comment_core.ai_reply_generator import AIReplyGenerator, ReplyStyleAnalysis
from ai_comment_core.api_scraper import Reply, TopicContent


def _generator() -> AIReplyGenerator:
    gen = AIReplyGenerator.__new__(AIReplyGenerator)
    gen.context_selector = type("Selector", (), {"select": lambda self, topic: topic})()
    gen.lottery_expressions = ["冲冲冲", "拉低中奖率"]
    gen.forbidden_patterns = []
    gen.allowed_domains = ["linux.do"]
    gen.last_failure_reason = ""
    gen.last_failure_detail = ""
    return gen


def _topic() -> TopicContent:
    return TopicContent(
        topic_id=7,
        title="Python 打包问题讨论",
        content="讨论如何处理依赖冲突。",
        reply_count=2,
        replies=[
            Reply(user_id=1, username="u1", content="这个可以先看锁文件。", created_at="2026-01-01"),
            Reply(user_id=2, username="u2", content="我一般会分环境验证。", created_at="2026-01-01"),
        ],
    )


def _style() -> ReplyStyleAnalysis:
    return ReplyStyleAnalysis(
        avg_length=18,
        median_length=18,
        tone="neutral",
        common_patterns=[],
        has_emojis=False,
        has_mentions=False,
        language_style="casual",
    )


def test_default_ai_reply_prompt_is_general_not_lottery():
    template = config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE
    assert "普通用户" in template
    assert "抽奖/送福利帖子" not in template
    assert "通用" in template or "当前帖子" in template


def test_general_prompt_contains_topic_context_and_avoids_freebie_language():
    gen = _generator()
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE,
        ai_reply_max_reply_length=200,
        ai_reply_min_reply_length=5,
    )
    with patch.object(generator_module, "cfg", test_cfg):
        prompt = gen._build_reply_prompt(_topic(), _style(), reply_policy="general")

    assert "Python 打包问题讨论" in prompt
    assert "依赖冲突" in prompt
    assert "抽奖/送福利帖子" not in prompt
    assert "避免" in prompt


def test_general_output_validation_does_not_require_lottery_relevance():
    gen = _generator()
    test_cfg = SimpleNamespace(ai_reply_min_reply_length=5, ai_reply_max_reply_length=200)
    with patch.object(generator_module, "cfg", test_cfg):
        result = gen._validate_and_filter_reply(
            "这个可以先从依赖锁定和复现环境排查。",
            topic_id=7,
            reply_policy="general",
        )

    assert result == "这个可以先从依赖锁定和复现环境排查。"
    assert gen.last_failure_reason == ""


def test_lottery_output_validation_keeps_lottery_relevance_guard():
    gen = _generator()
    test_cfg = SimpleNamespace(ai_reply_min_reply_length=5, ai_reply_max_reply_length=200)
    with patch.object(generator_module, "cfg", test_cfg):
        result = gen._validate_and_filter_reply(
            "这个可以先从依赖锁定和复现环境排查。",
            topic_id=7,
            reply_policy="lottery",
        )

    assert result is None
    assert gen.last_failure_reason == "reply_not_lottery_relevant"
