from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

from ai_comment_core.ai_reply_generator import ContentValidation
from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.settings import reset_settings_cache


@contextmanager
def _clean_env(**overrides: str) -> Iterator[None]:
    saved = {key: os.environ[key] for key in overrides if key in os.environ}
    for key in ("AI_API_KEY", "AI_REPLY_VALIDATE_CONTENT"):
        os.environ.pop(key, None)
    try:
        with patch.dict(os.environ, overrides, clear=False):
            reset_settings_cache()
            yield
    finally:
        for key in ("AI_API_KEY", "AI_REPLY_VALIDATE_CONTENT"):
            os.environ.pop(key, None)
        os.environ.update(saved)
        reset_settings_cache()


def _topic(title: str = "普通技术讨论", *, reply_total: int = 5) -> TopicContent:
    return TopicContent(
        topic_id=123,
        title=title,
        content="这里讨论一个实际问题的处理方式。",
        reply_count=reply_total,
        replies=[
            Reply(user_id=i, username=f"user{i}", content=f"有用回复 {i}", created_at="2026-01-01")
            for i in range(reply_total)
        ],
    )


def _manager(*, lottery_match: bool, validation: ContentValidation | None = None):
    from ai_comment_core.ai_reply_manager import AIReplyManager

    manager = AIReplyManager.__new__(AIReplyManager)
    manager.topic_content_fetcher = MagicMock()
    manager.topic_content_fetcher.has_enough_replies.return_value = True
    manager.topic_content_fetcher.should_skip_author.return_value = False
    manager.lottery_detector = MagicMock()
    manager.lottery_detector.is_lottery_post.return_value = lottery_match
    manager.lottery_detector.get_lottery_keywords.return_value = ["抽奖", "福利"]
    manager.ai_reply_generator = MagicMock()
    manager.ai_reply_generator.validate_content = AsyncMock(
        return_value=validation
        or ContentValidation(is_lottery_related=False, is_phishing=False, reason="ordinary")
    )
    manager.ai_reply_generator.generate_reply = AsyncMock(return_value="这点确实值得讨论。")
    manager.trace_logger = MagicMock()
    manager.reply_count_this_run = 0
    manager.reply_attempts_this_run = 0
    manager.max_replies_per_run = 5
    manager.reply_interval_minutes = 0
    manager.last_reply_time = None
    manager.last_generate_failure_reason = ""
    manager.last_generate_failure_detail = ""
    manager.last_review_reason = ""
    manager.last_review_detail = ""
    manager.skip_users = []
    return manager


def test_general_policy_allows_non_lottery_topic_even_when_validation_not_lottery():
    manager = _manager(lottery_match=False)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="general",
            )
        )

    assert skipped is False
    assert reason == ""
    assert draft == "这点确实值得讨论。"
    manager.ai_reply_generator.generate_reply.assert_awaited_once()


def test_general_policy_allows_topics_with_few_or_no_existing_replies():
    manager = _manager(lottery_match=False)
    manager.topic_content_fetcher.has_enough_replies.return_value = False

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通新帖讨论", reply_total=0),
                reply_policy="general",
            )
        )

    assert skipped is False
    assert reason == ""
    assert draft == "这点确实值得讨论。"
    manager.ai_reply_generator.generate_reply.assert_awaited_once()


def test_lottery_policy_keeps_min_existing_replies_gate():
    manager = _manager(lottery_match=True)
    manager.topic_content_fetcher.has_enough_replies.return_value = False

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("抽奖送福利", reply_total=0),
                reply_policy="lottery",
            )
        )

    assert skipped is True
    assert reason == "content_filtered"
    assert draft is None
    assert manager.last_review_reason == "insufficient_replies"
    manager.ai_reply_generator.generate_reply.assert_not_awaited()


def test_general_policy_skips_lottery_topic_before_generation():
    manager = _manager(lottery_match=True)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("抽奖送福利"),
                reply_policy="general",
            )
        )

    assert skipped is True
    assert reason == "excluded_lottery_topic"
    assert draft is None
    manager.ai_reply_generator.generate_reply.assert_not_awaited()


def test_lottery_policy_keeps_existing_not_lottery_gate():
    manager = _manager(lottery_match=False)

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="false"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="lottery",
            )
        )

    assert skipped is True
    assert reason == "not_lottery"
    assert draft is None
    manager.ai_reply_generator.generate_reply.assert_not_awaited()


def test_general_policy_still_blocks_phishing_validation():
    manager = _manager(
        lottery_match=False,
        validation=ContentValidation(is_lottery_related=False, is_phishing=True, reason="phishing"),
    )

    with _clean_env(AI_API_KEY="sk-test-key-1234567890", AI_REPLY_VALIDATE_CONTENT="true"):
        skipped, reason, draft = asyncio.run(
            manager.generate_reply_for_content(
                _topic("普通技术讨论"),
                reply_policy="general",
            )
        )

    assert skipped is True
    assert reason == "validation_phishing"
    assert draft is None
