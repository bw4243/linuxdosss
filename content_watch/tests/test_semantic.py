"""Unit tests for :mod:`content_watch.semantic`."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ai_comment_core.api_scraper import Reply, TopicContent

from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import ContentSemanticJudge


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _item() -> WatchItem:
    return WatchItem(
        topic_id=42,
        source_key="latest",
        title="GPU coupon",
        url="https://linux.do/t/x/42",
        author="alice",
        created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
    )


def _content(*, body: str, replies: list[Reply] | None = None) -> TopicContent:
    replies = replies or []
    return TopicContent(
        topic_id=42,
        title="GPU coupon",
        content=body,
        replies=replies,
        reply_count=len(replies),
    )


def _score() -> ItemScore:
    return ItemScore(
        total_score=3.0,
        matched_rules=("coupon",),
        reasons=(
            Reason(
                rule_name="coupon",
                matcher="include_keyword",
                target_field="title",
                matched_value="coupon",
                contribution=3.0,
            ),
        ),
        signal_score=3.0,
    )


class _FakeAIService:
    def __init__(self, *, response=None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def generate_json(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class TestContentSemanticJudge:
    def test_fail_open_when_ai_service_raises(self) -> None:
        judge = ContentSemanticJudge(_FakeAIService(error=RuntimeError("boom")))

        verdict = _run(
            judge.judge(
                item=_item(),
                content=_content(body="body"),
                score=_score(),
            )
        )

        assert verdict.approved is True
        assert verdict.confidence == 1.0
        assert "judge unavailable" in verdict.reason

    def test_prompt_clips_body_and_reply_samples(self) -> None:
        service = _FakeAIService(
            response={
                "is_relevant": True,
                "confidence": 0.9,
                "reason": "ok",
            }
        )
        judge = ContentSemanticJudge(
            service,
            max_body_chars=12,
            max_replies=1,
        )

        judge._request_json(  # noqa: SLF001 - intentional unit test for prompt contract
            _item(),
            _content(
                body="0123456789abcdefghijk",
                replies=[
                    Reply(
                        user_id=1,
                        username="bob",
                        content="first reply is long enough to clip",
                        created_at="2026-01-01T00:00:00Z",
                    ),
                    Reply(
                        user_id=2,
                        username="carol",
                        content="second reply should not appear",
                        created_at="2026-01-01T00:00:00Z",
                    ),
                ],
            ),
            _score(),
        )

        prompt = service.calls[0]["user_prompt"]
        assert "0123456789a…" in prompt
        assert "bob: first reply is long enough to clip" in prompt
        assert "second reply should not appear" not in prompt

    def test_invalid_confidence_and_blank_reason_are_sanitized(self) -> None:
        judge = ContentSemanticJudge(
            _FakeAIService(
                response={
                    "is_relevant": True,
                    "confidence": 9.9,
                    "reason": "",
                }
            ),
            relevance_threshold=0.5,
        )

        verdict = _run(
            judge.judge(
                item=_item(),
                content=_content(body="body"),
                score=_score(),
            )
        )

        assert verdict.approved is False
        assert verdict.confidence == 0.0
        assert verdict.reason == "no_reason_provided"
