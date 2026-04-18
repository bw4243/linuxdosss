"""Tests for GenerateReplyDraftUseCase (B2b).

The use case is intentionally a pure function of its injected gate and
draft-generator collaborators — no tkinter / DrissionPage / AIReplyManager
imports, no state mutation. These tests fake both collaborators and cover:

- drafted (happy path)
- 5 gate-skipped reasons: not_lottery / max_replies_reached / rate_limited /
  author_filtered / content_filtered
- generate_failed (gate passes, draft generator returns empty)
"""

from __future__ import annotations

import asyncio
from typing import Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from linuxdo.api_scraper import Reply, TopicContent
from linuxdo.use_cases import GenerateReplyDraftUseCase, UseCaseResult


def _topic(title: str = "抽奖送米家空气炸锅") -> TopicContent:
    replies = [
        Reply(user_id=100 + i, username=f"user{i}", content=f"reply {i}", created_at="")
        for i in range(2)
    ]
    return TopicContent(
        topic_id=42, title=title, content="body", replies=replies, reply_count=len(replies)
    )


def _run(coro):
    return asyncio.run(coro)


def _make_use_case(
    *,
    gate: Optional[UseCaseResult] = None,
    draft: Optional[str] = "hello",
) -> tuple[GenerateReplyDraftUseCase, MagicMock, AsyncMock]:
    evaluate_gate = MagicMock(return_value=gate)
    generate_draft = AsyncMock(return_value=draft)
    use_case = GenerateReplyDraftUseCase(
        evaluate_gate=evaluate_gate,
        generate_draft=generate_draft,
    )
    return use_case, evaluate_gate, generate_draft


class TestGenerateReplyDraftUseCase:
    def test_drafted_happy_path(self):
        use_case, evaluate_gate, generate_draft = _make_use_case(draft="hello world")
        result = _run(use_case.execute(_topic(), main_author_id=None))

        assert result == UseCaseResult(outcome="drafted", reason="", draft="hello world")
        evaluate_gate.assert_called_once()
        generate_draft.assert_awaited_once()

    @pytest.mark.parametrize(
        "reason",
        [
            "not_lottery",
            "max_replies_reached",
            "rate_limited",
            "author_filtered",
            "content_filtered",
        ],
    )
    def test_gate_skipped_short_circuits_before_generate(self, reason: str):
        blocked = UseCaseResult(outcome="skipped", reason=reason)
        use_case, _, generate_draft = _make_use_case(gate=blocked)

        result = _run(use_case.execute(_topic()))

        assert result is blocked
        assert result.outcome == "skipped"
        assert result.reason == reason
        assert result.draft is None
        generate_draft.assert_not_called()

    def test_generate_failed_returns_failed_outcome(self):
        use_case, _, generate_draft = _make_use_case(draft=None)
        result = _run(use_case.execute(_topic()))

        assert result == UseCaseResult(outcome="failed", reason="generate_failed")
        generate_draft.assert_awaited_once()

    def test_generate_empty_string_is_failed(self):
        use_case, _, _ = _make_use_case(draft="")
        result = _run(use_case.execute(_topic()))
        assert result.outcome == "failed"
        assert result.reason == "generate_failed"

    def test_main_author_id_is_forwarded_to_gate(self):
        use_case, evaluate_gate, _ = _make_use_case()
        topic = _topic()
        _run(use_case.execute(topic, main_author_id=12345))
        evaluate_gate.assert_called_once_with(topic, 12345)

    def test_use_case_does_not_mutate_caller_state(self):
        """Pure function contract: no counter / timestamp updates belong here.
        The caller (AIReplyManager.generate_reply_for_content) owns those.
        """
        use_case, _, _ = _make_use_case(draft="ok")
        result = _run(use_case.execute(_topic()))
        assert not hasattr(use_case, "reply_count_this_run")
        assert not hasattr(use_case, "last_reply_time")
        assert result.outcome == "drafted"
