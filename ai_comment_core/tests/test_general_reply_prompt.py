from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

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


def _topic_without_replies() -> TopicContent:
    return TopicContent(
        topic_id=8,
        title="新帖问题讨论",
        content="刚遇到一个问题，想听听大家的处理经验。",
        reply_count=0,
        replies=[],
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


def test_default_ai_reply_prompt_hardens_min_length_instruction():
    template = config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE

    assert "输出前自检" in template
    assert "少于 {min_length}" in template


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


def test_general_prompt_ignores_legacy_lottery_template_override():
    gen = _generator()
    legacy_template = (
        "你在 linux.do 回复一个抽奖/送福利帖。\n"
        "标题：{title}\n正文：{content}\n风格：{style_analysis}\n"
        "示例：{replies_examples}\n上限：{max_length}"
    )
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=legacy_template,
        ai_reply_max_reply_length=200,
        ai_reply_min_reply_length=5,
    )
    with patch.object(generator_module, "cfg", test_cfg):
        prompt = gen._build_reply_prompt(_topic(), _style(), reply_policy="general")

    assert "回复一个抽奖/送福利帖" not in prompt
    assert "当前帖子自然回复" in prompt


def test_generation_trace_uses_policy_specific_prompt_template():
    gen = _generator()
    gen.trace_logger = Mock()
    gen.model = SimpleNamespace(name="test")
    legacy_template = (
        "你在 linux.do 回复一个抽奖/送福利帖。\n"
        "标题：{title}\n正文：{content}\n风格：{style_analysis}\n"
        "示例：{replies_examples}\n上限：{max_length}"
    )
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=legacy_template,
        ai_reply_context_replies=2,
        ai_reply_max_reply_length=200,
        ai_reply_min_reply_length=20,
        ai_model_name="test-model",
        ai_temperature=0.1,
    )

    with patch.object(generator_module, "cfg", test_cfg):
        gen._write_generation_trace(
            topic_content=_topic(),
            outcome="failed",
            reply_policy="general",
        )

    payload = gen.trace_logger.log_generation.call_args.args[0]
    assert "回复一个抽奖/送福利帖" not in payload["prompt_template"]
    assert "当前帖子自然回复" in payload["prompt_template"]


def test_lottery_prompt_keeps_operator_template_override():
    gen = _generator()
    legacy_template = (
        "你在 linux.do 回复一个抽奖/送福利帖。\n"
        "标题：{title}\n正文：{content}\n风格：{style_analysis}\n"
        "示例：{replies_examples}\n上限：{max_length}"
    )
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=legacy_template,
        ai_reply_max_reply_length=200,
        ai_reply_min_reply_length=5,
    )
    with patch.object(generator_module, "cfg", test_cfg):
        prompt = gen._build_reply_prompt(_topic(), _style(), reply_policy="lottery")

    assert "回复一个抽奖/送福利帖" in prompt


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


def test_general_generation_allows_topic_without_existing_replies():
    gen = _generator()
    gen._generate_with_ai = AsyncMock(return_value="这个思路可以，先看具体报错再定位。")
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE,
        ai_reply_min_existing_replies=5,
        ai_reply_context_replies=2,
        ai_reply_min_reply_length=5,
        ai_reply_max_reply_length=200,
    )

    with patch.object(generator_module, "cfg", test_cfg):
        result = asyncio.run(
            gen.generate_reply(_topic_without_replies(), reply_policy="general")
        )

    assert result == "这个思路可以，先看具体报错再定位。"
    gen._generate_with_ai.assert_awaited_once()
    assert gen.last_failure_reason == ""


def test_general_generation_repairs_short_reply_once():
    gen = _generator()
    gen._generate_with_ai = AsyncMock(
        side_effect=[
            "同求资料。",
            "这个资料最好补充具体年份和考试方向，方便大家判断。",
        ]
    )
    test_cfg = SimpleNamespace(
        ai_reply_prompt_template=config_module.DEFAULT_AI_REPLY_PROMPT_TEMPLATE,
        ai_reply_min_existing_replies=5,
        ai_reply_context_replies=2,
        ai_reply_min_reply_length=20,
        ai_reply_max_reply_length=200,
    )

    with patch.object(generator_module, "cfg", test_cfg):
        result = asyncio.run(
            gen.generate_reply(_topic_without_replies(), reply_policy="general")
        )

    assert result == "这个资料最好补充具体年份和考试方向，方便大家判断。"
    assert gen._generate_with_ai.await_count == 2
    repair_prompt = gen._generate_with_ai.await_args_list[1].args[0]
    assert "上一条回复太短" in repair_prompt
    assert "不少于 20" in repair_prompt
    assert gen.last_failure_reason == ""
