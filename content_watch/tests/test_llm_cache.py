"""Tests for LLM cache and budget/marginal integration."""

from __future__ import annotations

import asyncio
import sqlite3
import tempfile
from datetime import datetime, timezone

from content_watch.llm_cache import LLMCache
from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import ContentSemanticJudge, SemanticVerdict


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _create_db() -> str:
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    path = f.name
    f.close()
    conn = sqlite3.connect(path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS web_admin_llm_cache (
            key TEXT PRIMARY KEY,
            response_json TEXT NOT NULL,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()
    return path


def _item(tid: int = 1) -> WatchItem:
    return WatchItem(
        topic_id=tid,
        source_key="latest",
        title=f"Topic {tid}",
        url=f"https://linux.do/t/x/{tid}",
        author="alice",
        created_at=datetime(2026, 5, 11, tzinfo=timezone.utc),
    )


def _score(total: float = 3.0) -> ItemScore:
    return ItemScore(
        total_score=total,
        matched_rules=("r1",),
        reasons=(
            Reason(
                rule_name="r1",
                matcher="include_keyword",
                target_field="title",
                matched_value="gpt",
                contribution=total,
            ),
        ),
        signal_score=total,
    )


class _FakeBackend:
    name = "fake"
    default_model_name = "fake-model"


class _FakeAIResult:
    def __init__(self):
        self.provider = "fake"
        self.model = "fake-model"
        self.prompt_tokens = 10
        self.completion_tokens = 5
        self.total_tokens = 15


class _FakeAIService:
    def __init__(self, response=None):
        self.response = response
        self.calls = 0
        self.backend = _FakeBackend()

    def request_json(self, **kwargs):
        self.calls += 1
        return self.response, _FakeAIResult()


class TestLLMCache:
    def test_put_and_get(self):
        db = _create_db()
        cache = LLMCache(db, ttl_hours=1.0)
        cache.put("m", "sys", "usr", {"a": 1}, 10, 5)
        result = cache.get("m", "sys", "usr")
        assert result is not None
        assert result["response"] == {"a": 1}
        assert result["prompt_tokens"] == 10
        assert result["completion_tokens"] == 5

    def test_get_miss(self):
        db = _create_db()
        cache = LLMCache(db, ttl_hours=1.0)
        assert cache.get("m", "sys", "usr") is None

    def test_expired_entry_returns_none(self):
        db = _create_db()
        cache = LLMCache(db, ttl_hours=0.0)  # 0 TTL = expires immediately
        cache.put("m", "sys", "usr", {"a": 1}, 10, 5)
        # With 0 TTL, expires_at == created_at, so it's already expired
        assert cache.get("m", "sys", "usr") is None

    def test_key_is_deterministic(self):
        assert LLMCache._key("a", "b", "c") == LLMCache._key("a", "b", "c")
        assert LLMCache._key("a", "b", "c") != LLMCache._key("a", "b", "d")


class TestCacheIntegration:
    def test_cache_hit_skips_llm_call(self):
        db = _create_db()
        cache = LLMCache(db, ttl_hours=24.0)
        response = [{"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "cached"}]
        service = _FakeAIService(response=response)
        judge = ContentSemanticJudge(service, cache=cache, relevance_threshold=0.7)

        from ai_comment_core.api_scraper import TopicContent
        content = TopicContent(topic_id=1, title="T", content="body", replies=[], reply_count=0)
        items = [(_item(1), content, _score())]

        # First call: LLM is called, result cached
        results = _run(judge.batch_judge(items))
        assert service.calls == 1
        assert results[1].approved is True

        # Second call: cache hit, no LLM call
        results = _run(judge.batch_judge(items))
        assert service.calls == 1  # still 1
        assert results[1].approved is True

    def test_no_cache_calls_llm_every_time(self):
        response = [{"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"}]
        service = _FakeAIService(response=response)
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        from ai_comment_core.api_scraper import TopicContent
        content = TopicContent(topic_id=1, title="T", content="body", replies=[], reply_count=0)
        items = [(_item(1), content, _score())]

        _run(judge.batch_judge(items))
        _run(judge.batch_judge(items))
        assert service.calls == 2


class TestBudgetCheck:
    def test_budget_exhausted_approves_all(self):
        service = _FakeAIService(response=[])
        judge = ContentSemanticJudge(
            service, budget_checker=lambda: True, relevance_threshold=0.7
        )

        from ai_comment_core.api_scraper import TopicContent
        content = TopicContent(topic_id=1, title="T", content="body", replies=[], reply_count=0)
        items = [(_item(1), content, _score())]

        results = _run(judge.batch_judge(items))
        assert results[1].approved is True
        assert "budget exhausted" in results[1].reason
        assert service.calls == 0

    def test_budget_not_exhausted_calls_llm(self):
        response = [{"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"}]
        service = _FakeAIService(response=response)
        judge = ContentSemanticJudge(
            service, budget_checker=lambda: False, relevance_threshold=0.7
        )

        from ai_comment_core.api_scraper import TopicContent
        content = TopicContent(topic_id=1, title="T", content="body", replies=[], reply_count=0)
        items = [(_item(1), content, _score())]

        results = _run(judge.batch_judge(items))
        assert service.calls == 1
        assert results[1].approved is True

    def test_budget_checker_error_is_fail_open(self):
        def bad_checker():
            raise RuntimeError("db error")

        response = [{"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"}]
        service = _FakeAIService(response=response)
        judge = ContentSemanticJudge(
            service, budget_checker=bad_checker, relevance_threshold=0.7
        )

        from ai_comment_core.api_scraper import TopicContent
        content = TopicContent(topic_id=1, title="T", content="body", replies=[], reply_count=0)
        items = [(_item(1), content, _score())]

        results = _run(judge.batch_judge(items))
        assert service.calls == 1  # proceeds despite checker error
