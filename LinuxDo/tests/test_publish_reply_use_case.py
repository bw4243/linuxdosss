"""Tests for PublishReplyUseCase (C2).

The use case wraps an injected ``publish_fn`` that returns a PublishResult-like
object. Covers:

- published (happy path)
- empty_draft — short-circuit without calling publish_fn
- publish_failed — publisher returns success=False
- publish_exception — publisher raises
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional
from unittest.mock import AsyncMock

import pytest

from linuxdo.use_cases import PublishReplyUseCase, UseCaseResult


@dataclass
class FakePublishResult:
    success: bool
    post_id: Optional[int] = None
    error_message: Optional[str] = None


def _run(coro):
    return asyncio.run(coro)


class TestPublishReplyUseCase:
    def test_published_happy_path(self):
        publish_fn = AsyncMock(return_value=FakePublishResult(success=True, post_id=999))
        use_case = PublishReplyUseCase(publish_fn=publish_fn)

        result = _run(use_case.execute(topic_id=42, reply_content="hello"))

        assert result == UseCaseResult(outcome="published", reason="", draft="hello")
        publish_fn.assert_awaited_once_with(42, "hello")

    @pytest.mark.parametrize("empty", ["", "   ", "\n\n\t"])
    def test_empty_draft_short_circuits(self, empty):
        publish_fn = AsyncMock(return_value=FakePublishResult(success=True))
        use_case = PublishReplyUseCase(publish_fn=publish_fn)

        result = _run(use_case.execute(topic_id=42, reply_content=empty))

        assert result.outcome == "failed"
        assert result.reason == "empty_draft"
        publish_fn.assert_not_called()

    def test_publish_failed_returns_failed_with_error_message(self):
        publish_fn = AsyncMock(
            return_value=FakePublishResult(success=False, error_message="429 rate limited")
        )
        use_case = PublishReplyUseCase(publish_fn=publish_fn)

        result = _run(use_case.execute(topic_id=42, reply_content="hello"))

        assert result.outcome == "failed"
        assert result.reason == "publish_failed"
        assert result.error == "429 rate limited"

    def test_publish_exception_is_captured(self):
        publish_fn = AsyncMock(side_effect=RuntimeError("network down"))
        use_case = PublishReplyUseCase(publish_fn=publish_fn)

        result = _run(use_case.execute(topic_id=42, reply_content="hello"))

        assert result.outcome == "failed"
        assert result.reason == "publish_exception"
        assert "RuntimeError" in (result.error or "")
        assert "network down" in (result.error or "")

    def test_draft_is_echoed_on_success(self):
        publish_fn = AsyncMock(return_value=FakePublishResult(success=True))
        use_case = PublishReplyUseCase(publish_fn=publish_fn)

        result = _run(use_case.execute(topic_id=1, reply_content="body"))

        assert result.draft == "body"
