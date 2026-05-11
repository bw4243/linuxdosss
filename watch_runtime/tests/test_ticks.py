"""Tests for shared watch scan/push ticks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from content_watch.dedup import Deduplicator
from content_watch.models import WatchItem, WatchRule, WatchRun
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import SemanticVerdict
from ai_comment_core.settings import WatchSettings
from watch_runtime.ticks import run_scan_tick


def _settings() -> WatchSettings:
    return WatchSettings(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=24.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=1.0,
        generic_keywords=(),
        generic_keyword_floor=2.0,
        llm_batch_size=10,
    )


def _rule() -> WatchRule:
    return WatchRule(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("gpt",),
    )


def _item() -> WatchItem:
    return WatchItem(
        topic_id=123,
        source_key="latest",
        title="gpt release",
        url="https://example.com/t/123",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="short",
        matched_rules=("r1",),
        score=3.0,
    )


def _score() -> ItemScore:
    return ItemScore(
        total_score=3.0,
        matched_rules=("r1",),
        reasons=(
            Reason(
                rule_name="r1",
                matcher="include_keyword",
                target_field="title",
                matched_value="gpt",
                contribution=3.0,
            ),
        ),
        signal_score=3.0,
    )


class _Store:
    def __init__(self, rule: WatchRule) -> None:
        self.rule = rule
        self.hit_statuses: list[str] = []
        self.judge_statuses: list[tuple[int, str, float, str]] = []
        self.runs: list[WatchRun] = []
        self.recent_runs = []
        self._next_hit_id = 1
        self.fail_judge_status_write = False

    def list_rules(self, *, enabled_only: bool = False):
        return [self.rule]

    def upsert_item(self, item: WatchItem) -> int:
        return 1

    def record_hit(
        self,
        verdict,
        *,
        item_id: int,
        score: float,
        reasons,
        status: str = "pending",
    ):
        hit_id = self._next_hit_id
        self._next_hit_id += 1
        self.hit_statuses.append(status)
        return hit_id

    def set_hit_judge_status(
        self,
        hit_id: int,
        *,
        status: str,
        confidence: float,
        reason: str,
    ):
        if self.fail_judge_status_write:
            raise RuntimeError("db locked")
        self.judge_statuses.append((hit_id, status, confidence, reason))

    def record_run(self, run: WatchRun) -> None:
        self.runs.append(run)

    def summarize_status(self):
        return SimpleNamespace(hits_total=len(self.hit_statuses), pending_count=0)

    def list_recent_runs(self, *, source_key: str | None = None, limit: int = 100):
        return self.recent_runs[:limit]


class _Scanner:
    def __init__(self, item: WatchItem) -> None:
        self.item = item
        self.calls = 0

    async def scan(self, source, rules):
        self.calls += 1
        return SimpleNamespace(
            error=None,
            fetched=(self.item,),
            candidates=(self.item,),
            collector_kind="api",
        )


class _Pipeline:
    def __init__(self, item: WatchItem) -> None:
        self.item = item

    async def enrich(self, candidates, rules, *, collector=None):
        return SimpleNamespace(
            hits=(
                SimpleNamespace(
                    item=self.item,
                    content=SimpleNamespace(content="body", replies=[]),
                    second_pass=_score(),
                ),
            ),
            failed_topic_ids=(),
        )


class _Dispatcher:
    def get_collector(self, source):
        return object()


class _PushStrategy:
    def __init__(self) -> None:
        self.dispatched: list[int] = []

    def dispatch_one(
        self,
        *,
        hit_id: int,
        item: WatchItem,
        score: float,
        reasons,
    ):
        self.dispatched.append(hit_id)
        return SimpleNamespace(total_pushed=1)


class _SemanticJudge:
    def __init__(self, verdict=None, error: Exception | None = None) -> None:
        self.verdict = verdict
        self.error = error

    async def batch_judge(self, items):
        if self.error is not None:
            raise self.error
        return {items[0][0].topic_id: self.verdict}


def _runtime(item: WatchItem, settings: WatchSettings, semantic_judge, push_strategy):
    scanner = _Scanner(item)
    return {
        "parse_sources": lambda raw: [SimpleNamespace(key="latest")],
        "sources_raw": "latest",
        "scanner": scanner,
        "dispatcher": _Dispatcher(),
        "pipeline": _Pipeline(item),
        "dedup": Deduplicator(settings),
        "watch_settings": settings,
        "semantic_judge": semantic_judge,
        "push_strategy": push_strategy,
        "watch_run_cls": WatchRun,
    }


def test_run_scan_tick_persists_rejected_judge_status():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=False, confidence=0.21, reason="not relevant")
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["skipped"]
    assert store.judge_statuses == [(1, "rejected", 0.21, "not relevant")]
    assert push_strategy.dispatched == []


def test_run_scan_tick_persists_approved_judge_status_and_dispatches():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=True, confidence=0.92, reason="relevant")
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert store.judge_statuses == [(1, "approved", 0.92, "relevant")]
    assert push_strategy.dispatched == [1]


def test_run_scan_tick_persists_fail_open_verdict_status():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(
            approved=True,
            confidence=1.0,
            reason="not in batch response; fail-open",
        )
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert store.judge_statuses == [
        (1, "fail_open_unknown", 1.0, "not in batch response; fail-open")
    ]
    assert push_strategy.dispatched == [1]


def test_run_scan_tick_semantic_exception_is_fail_open():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(error=RuntimeError("llm down"))

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert store.judge_statuses == []
    assert push_strategy.dispatched == [1]


def test_run_scan_tick_skips_source_when_explicit_interval_not_due():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    store.recent_runs = [
        WatchRun(
            run_at=datetime.now(tz=timezone.utc),
            source_key="latest",
            collector="api",
            fetched_count=1,
            hit_count=1,
            notify_count=0,
        )
    ]
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, None, push_strategy)
    runtime["source_intervals"] = {"latest": 60}
    scanner = runtime["scanner"]

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert scanner.calls == 0
    assert store.hit_statuses == []


def test_run_scan_tick_judge_status_write_failure_is_fail_open():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    store.fail_judge_status_write = True
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=True, confidence=0.9, reason="relevant")
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert store.judge_statuses == []
    assert push_strategy.dispatched == [1]


def test_marginal_only_auto_approves_high_score():
    """Items above threshold + band are auto-approved without LLM."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=False, confidence=0.9, reason="should not be called")
    )

    runtime = _runtime(item, settings, semantic, push_strategy)
    runtime["marginal_only"] = True
    runtime["marginal_band"] = 1.0
    runtime["relevance_threshold"] = 1.0  # score=3.0 > 1.0+1.0 → auto-approve

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    # Auto-approved by marginal filter (approved=True), so hit is "pending" and dispatched
    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]


def test_marginal_only_auto_rejects_low_score():
    """Items below threshold - band are auto-rejected without LLM."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=True, confidence=0.9, reason="should not be called")
    )

    runtime = _runtime(item, settings, semantic, push_strategy)
    runtime["marginal_only"] = True
    runtime["marginal_band"] = 0.5
    runtime["relevance_threshold"] = 10.0  # score=3.0 < 10.0-0.5 → auto-reject

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    # Auto-rejected by marginal filter
    assert store.hit_statuses == ["skipped"]
    assert push_strategy.dispatched == []


def test_marginal_only_sends_marginal_to_llm():
    """Items within the band are sent to LLM."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(approved=True, confidence=0.9, reason="relevant")
    )

    runtime = _runtime(item, settings, semantic, push_strategy)
    runtime["marginal_only"] = True
    runtime["marginal_band"] = 2.0
    runtime["relevance_threshold"] = 3.0  # score=3.0 is within [1.0, 5.0]

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]
