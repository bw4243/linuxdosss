"""Tests for shared watch scan/push ticks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from content_watch.dedup import Deduplicator
from content_watch.models import WatchItem, WatchRule, WatchRun
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import SemanticVerdict
from ai_comment_core.settings import WatchSettings
from watch_runtime.ticks import run_scan_dry_run_tick, run_scan_tick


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
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
        judge_user_prompt_template="",
        eval_sample_limit=20,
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
        self.hit_rules: list[str] = []
        self.judge_statuses: list[tuple[int, str, float, str]] = []
        self.runs: list[WatchRun] = []
        self.recent_runs = []
        self.eval_observations = []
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
        notified_at=None,
    ):
        hit_id = self._next_hit_id
        self._next_hit_id += 1
        self.hit_statuses.append(status)
        self.hit_rules.append(verdict.rule.name)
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

    def record_eval_observation(self, observation):
        self.eval_observations.append(observation)
        return len(self.eval_observations)

    def bulk_record_eval_observations(self, observations):
        batch = tuple(observations)
        start = len(self.eval_observations) + 1
        self.eval_observations.extend(batch)
        return list(range(start, start + len(batch)))


class _Scanner:
    def __init__(self, item: WatchItem) -> None:
        self.item = item
        self.calls = 0

    async def scan(self, source, rules):
        from content_watch.scanner import ScanCandidate

        self.calls += 1
        return SimpleNamespace(
            error=None,
            fetched=(self.item,),
            candidates=(ScanCandidate(item=self.item, score_card=_score()),),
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
        self.notify_channels: list[tuple[str, ...]] = []

    def dispatch_one(
        self,
        *,
        hit_id: int,
        item: WatchItem,
        score: float,
        reasons,
        notify_channels=(),
    ):
        self.dispatched.append(hit_id)
        self.notify_channels.append(tuple(notify_channels))
        return SimpleNamespace(total_pushed=1)


class _SemanticJudge:
    def __init__(self, verdict=None, error: Exception | None = None) -> None:
        self.verdict = verdict
        self.error = error

    async def batch_judge(self, items):
        if self.error is not None:
            raise self.error
        return {items[0][0].topic_id: self.verdict}


class _TelemetryService:
    def __init__(self) -> None:
        self.updates: list[dict] = []

    def update_telemetry(self, **kwargs):
        self.updates.append(kwargs)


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


def _reset_runtime_health_state() -> None:
    from watch_runtime import ticks

    ticks._source_consecutive_failures.clear()
    health_states = getattr(ticks, "_source_health_states", None)
    if health_states is not None:
        health_states.clear()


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


def test_run_scan_tick_clears_current_source_after_tick_completes():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    service = _TelemetryService()

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, None, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: service,
        )
    )

    current_source_updates = [
        update["current_source"]
        for update in service.updates
        if "current_source" in update
    ]
    assert "latest" in current_source_updates
    assert current_source_updates[-1] is None


def test_author_allowlist_hit_bypasses_llm_and_dispatches_immediately():
    settings = _settings()
    rule = _rule()
    item = WatchItem(
        topic_id=777,
        source_key="latest",
        title="ordinary title",
        url="https://linux.do/t/777",
        author="42",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="",
    )
    store = _Store(rule)
    store.list_author_allowlist_entries = lambda enabled_only=False: [
        {
            "id": 1,
            "username": "Alice",
            "username_normalized": "alice",
            "user_id": 42,
            "enabled": True,
            "note": "",
            "created_at": "2026-06-30T00:00:00+00:00",
            "updated_at": "2026-06-30T00:00:00+00:00",
            "last_verified_at": "2026-06-30T00:00:00+00:00",
        }
    ]
    push_strategy = _PushStrategy()

    class FailingSemanticJudge:
        async def batch_judge(self, items):
            raise AssertionError("allowlist fast lane must not call LLM")

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, FailingSemanticJudge(), push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_rules[0] == "__author_allowlist__:42"
    assert store.hit_statuses[0] == "pending"
    assert push_strategy.dispatched == [1]
    assert store.runs[-1].hit_count >= 1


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


def test_dry_run_scan_uses_real_matching_without_persisting_hits_or_dispatching():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, None, push_strategy)

    summary = asyncio.run(
        run_scan_dry_run_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert summary["runs"] == [
        {
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 1,
            "hit_count": 1,
            "notify_count": 0,
            "error": None,
        }
    ]
    assert summary["hit_count"] == 1
    assert summary["notify_count"] == 0
    assert store.hit_statuses == []
    assert store.runs == []
    assert push_strategy.dispatched == []
    assert len(runtime["dedup"]) == 0


def test_dry_run_scan_returns_source_errors_as_summary():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    runtime = _runtime(item, settings, None, _PushStrategy())

    class _FailingScanner:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error="Cloudflare challenge response",
                error_category="cloudflare_challenge",
                fetched=(),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _FailingScanner()

    summary = asyncio.run(
        run_scan_dry_run_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert summary["runs"] == [
        {
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 0,
            "hit_count": 0,
            "notify_count": 0,
            "error": "Cloudflare challenge response",
        }
    ]
    assert summary["hit_count"] == 0
    assert summary["notify_count"] == 0
    assert store.runs == []


def test_run_scan_tick_skips_no_content_semantic_verdict_without_dispatching():
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    semantic = _SemanticJudge(
        SemanticVerdict(
            approved=True,
            confidence=1.0,
            reason="no content; skipped semantic judge",
        )
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, semantic, push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["skipped"]
    assert store.judge_statuses == [
        (1, "skipped_no_content", 1.0, "no content; skipped semantic judge")
    ]
    assert store.eval_observations[-1].semantic_status == "skipped_no_content"
    assert store.eval_observations[-1].disposition == "skipped"
    assert push_strategy.dispatched == []


def test_run_scan_tick_records_source_health_failure_category():
    from watch_runtime.ticks import get_watch_health_snapshot

    _reset_runtime_health_state()
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, None, push_strategy)
    runtime["consecutive_fail_threshold"] = 1

    class _FailingScanner:
        async def scan(self, source, rules):
            return SimpleNamespace(
                error="Cloudflare challenge response",
                error_category="cloudflare_challenge",
                fetched=(),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _FailingScanner()

    with pytest.raises(RuntimeError):
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=store,  # type: ignore[arg-type]
                service_provider=lambda: None,
            )
        )

    snapshot = get_watch_health_snapshot(runtime)

    assert snapshot["overall_status"] == "degraded"
    assert snapshot["sources"]["latest"]["status"] == "degraded"
    assert snapshot["sources"]["latest"]["last_error_category"] == "cloudflare_challenge"
    assert snapshot["sources"]["latest"]["consecutive_failures"] == 1


def test_run_scan_tick_alerts_on_source_degradation():
    from watch_runtime.system_alerts import SystemAlertDispatcher

    _reset_runtime_health_state()
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, None, push_strategy)
    runtime["consecutive_fail_threshold"] = 1
    delivered = []
    runtime["system_alert_dispatcher"] = SystemAlertDispatcher(
        threshold=1,
        cooldown_seconds=3600,
        deliver=delivered.append,
    )

    class _FailingScanner:
        async def scan(self, source, rules):
            return SimpleNamespace(
                error="Cloudflare challenge response",
                error_category="cloudflare_challenge",
                fetched=(),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _FailingScanner()

    with pytest.raises(RuntimeError):
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=store,  # type: ignore[arg-type]
                service_provider=lambda: None,
            )
        )

    assert len(delivered) == 1
    assert delivered[0].key == "latest"
    assert delivered[0].category == "cloudflare_challenge"


def test_run_scan_tick_alerts_on_source_recovery_after_degradation():
    from watch_runtime.system_alerts import SystemAlertDispatcher

    _reset_runtime_health_state()
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, None, push_strategy)
    runtime["consecutive_fail_threshold"] = 1
    delivered = []
    runtime["system_alert_dispatcher"] = SystemAlertDispatcher(
        threshold=1,
        cooldown_seconds=3600,
        deliver=delivered.append,
    )

    class _FailingScanner:
        async def scan(self, source, rules):
            return SimpleNamespace(
                error="Cloudflare challenge response",
                error_category="cloudflare_challenge",
                fetched=(),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _FailingScanner()
    with pytest.raises(RuntimeError):
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=store,  # type: ignore[arg-type]
                service_provider=lambda: None,
            )
        )

    runtime["scanner"] = _Scanner(item)
    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert [event.status for event in delivered] == ["degraded", "ok"]
    assert delivered[-1].detail == "source recovered"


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


def test_scan_tick_records_unmatched_eval_sample():
    from dataclasses import replace

    item = WatchItem(
        topic_id=700,
        source_key="latest",
        title="No keyword here",
        url="https://linux.do/t/x/700",
        author="alice",
        created_at=datetime(2026, 6, 7, tzinfo=timezone.utc),
    )
    settings = replace(_settings(), eval_sample_limit=1)
    rule = WatchRule(
        name="vps",
        enabled=True,
        source_expr="latest",
        include_keywords=("VPS",),
        threshold=1.0,
    )
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, semantic_judge=None, push_strategy=push_strategy)

    class _ScannerNoCandidates:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(item,),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _ScannerNoCandidates()
    store.list_rules = lambda *, enabled_only=False: [rule]  # type: ignore[assignment]

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.eval_observations
    assert store.eval_observations[0].stage == "unmatched_sample"
    assert store.eval_observations[0].topic_id == 700


def test_run_scan_tick_warns_after_consecutive_source_failures(caplog):
    import watch_runtime.ticks as ticks

    ticks._source_consecutive_failures.clear()
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    runtime = _runtime(item, settings, semantic_judge=None, push_strategy=_PushStrategy())
    runtime["consecutive_fail_threshold"] = 2

    class _FailingScanner:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error="source fetch failed (possible cookie expiry)",
                fetched=(),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _FailingScanner()

    with pytest.raises(RuntimeError):
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=store,  # type: ignore[arg-type]
                service_provider=lambda: None,
            )
        )
    with pytest.raises(RuntimeError):
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=store,  # type: ignore[arg-type]
                service_provider=lambda: None,
            )
        )

    assert ticks.get_source_health()["latest"] == 2
    assert "consecutive failures" in caplog.text
    ticks._source_consecutive_failures.clear()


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


def test_run_scan_tick_pure_llm_first_rule_dispatches_when_approved():
    from content_watch.scanner import ScanCandidate

    settings = _settings()
    llm_rule = WatchRule(
        name="llm-only",
        enabled=True,
        source_expr="latest",
        matching_mode="llm_first",
        llm_prompt="judge {count}\n{items_text}",
    )
    item = WatchItem(
        topic_id=321,
        source_key="latest",
        title="candidate without keyword scoring",
        url="https://example.com/t/321",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="short",
    )
    store = _Store(llm_rule)
    store.list_rules = lambda *, enabled_only=False: [llm_rule]  # type: ignore[assignment]
    push_strategy = _PushStrategy()

    class _ScannerCandidates:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(item,),
                candidates=(ScanCandidate(item=item, score_card=_score()),),
                collector_kind="api",
            )

    class _Collector:
        async def fetch_topic_content(self, topic_id, *, max_replies=None):  # noqa: ARG002
            return SimpleNamespace(content="body", replies=[])

    class _ApprovingJudge:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def batch_judge(self, items, *, prompt_override=None, fail_closed=False):
            self.calls.append(
                {
                    "prompt_override": prompt_override,
                    "fail_closed": fail_closed,
                    "matched_rules": tuple(items[0][2].matched_rules),
                }
            )
            return {
                items[0][0].topic_id: SemanticVerdict(
                    approved=True,
                    confidence=0.88,
                    reason="relevant",
                )
            }

    judge = _ApprovingJudge()
    runtime = _runtime(item, settings, judge, push_strategy)
    runtime["scanner"] = _ScannerCandidates()
    runtime["dispatcher"] = SimpleNamespace(get_collector=lambda _source: _Collector())

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert judge.calls == [
        {
            "prompt_override": llm_rule.llm_prompt,
            "fail_closed": True,
            "matched_rules": ("llm-only",),
        }
    ]
    assert store.hit_rules == ["llm-only"]
    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]


def test_run_scan_tick_applies_semantic_verdict_per_rule():
    from content_watch.scanner import ScanCandidate

    settings = _settings()
    rule_a = WatchRule(
        name="alpha",
        enabled=True,
        source_expr="latest",
        include_keywords=("foo",),
        threshold=1.0,
    )
    rule_b = WatchRule(
        name="beta",
        enabled=True,
        source_expr="latest",
        include_keywords=("bar",),
        threshold=1.0,
    )
    item = WatchItem(
        topic_id=222,
        source_key="latest",
        title="foo bar",
        url="https://example.com/t/222",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="short",
        matched_rules=("alpha", "beta"),
        score=4.0,
    )
    score = ItemScore(
        total_score=4.0,
        matched_rules=("alpha", "beta"),
        reasons=(
            Reason(
                rule_name="alpha",
                matcher="include_keyword",
                target_field="title",
                matched_value="foo",
                contribution=2.0,
            ),
            Reason(
                rule_name="beta",
                matcher="include_keyword",
                target_field="title",
                matched_value="bar",
                contribution=2.0,
            ),
        ),
        signal_score=4.0,
    )
    store = _Store(rule_a)
    store.list_rules = lambda *, enabled_only=False: [rule_a, rule_b]  # type: ignore[assignment]
    push_strategy = _PushStrategy()

    class _ScannerCandidates:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(item,),
                candidates=(ScanCandidate(item=item, score_card=score),),
                collector_kind="api",
            )

    class _Pipeline:
        async def enrich(self, candidates, rules, *, collector=None):  # noqa: ARG002
            return SimpleNamespace(
                hits=(
                    SimpleNamespace(
                        item=item,
                        content=SimpleNamespace(content="body", replies=[]),
                        second_pass=score,
                    ),
                ),
                failed_topic_ids=(),
            )

    class _RuleAwareJudge:
        def __init__(self) -> None:
            self.calls: list[tuple[str, ...]] = []

        async def batch_judge(self, items):
            matched_rules = tuple(items[0][2].matched_rules)
            self.calls.append(matched_rules)
            approved = matched_rules == ("alpha",)
            return {
                items[0][0].topic_id: SemanticVerdict(
                    approved=approved,
                    confidence=0.9 if approved else 0.2,
                    reason="alpha approved" if approved else "beta rejected",
                )
            }

    judge = _RuleAwareJudge()
    runtime = _runtime(item, settings, judge, push_strategy)
    runtime["scanner"] = _ScannerCandidates()
    runtime["pipeline"] = _Pipeline()

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert judge.calls == [("alpha",), ("beta",)]
    assert store.hit_rules == ["alpha", "beta"]
    assert store.hit_statuses == ["pending", "skipped"]
    assert push_strategy.dispatched == [1]


def test_run_scan_tick_passes_rule_notify_channels_to_dispatch():
    settings = _settings()
    rule = WatchRule(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("gpt",),
        notify_channels=("telegram",),
    )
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

    assert push_strategy.dispatched == [1]
    assert push_strategy.notify_channels == [("telegram",)]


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



def test_run_scan_tick_llm_first_budget_skip_invokes_audit_hook():
    """Budget-exhausted llm_first rule: no approvals, audit_hook receives record."""
    from content_watch.scanner import ScanCandidate

    settings = _settings()
    # Keyword rule for the normal path, plus a separate llm_first rule.
    kw_rule = _rule()
    llm_rule = WatchRule(
        name="llm_first_rule",
        enabled=True,
        source_expr="latest",
        matching_mode="llm_first",
        llm_prompt="judge {count}\n{items_text}",
    )
    item = _item()
    store = _Store(kw_rule)

    # Store.list_rules must surface BOTH rules so ticks can split them.
    def _list_rules(*, enabled_only: bool = False):  # noqa: ARG001
        return [kw_rule, llm_rule]

    store.list_rules = _list_rules  # type: ignore[attr-defined]

    push_strategy = _PushStrategy()

    class _BudgetExhaustedJudge:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def batch_judge(self, items, *, prompt_override=None, fail_closed=False):
            self.calls.append(
                {
                    "prompt_override": prompt_override,
                    "fail_closed": fail_closed,
                    "count": len(items),
                }
            )
            # Only respond budget-exhausted for llm_first path (fail_closed=True).
            # Keyword path (fail_closed=False) still gets approvals.
            verdicts: dict = {}
            for it, _content, _score in items:
                if fail_closed:
                    verdicts[it.topic_id] = SemanticVerdict(
                        approved=False,
                        confidence=0.0,
                        reason="budget exhausted; fail-closed",
                    )
                else:
                    verdicts[it.topic_id] = SemanticVerdict(
                        approved=True, confidence=0.9, reason="ok"
                    )
            return verdicts

    judge = _BudgetExhaustedJudge()
    runtime = _runtime(item, settings, judge, push_strategy)

    # Make scanner emit ScanCandidate objects for the llm_first path.
    class _ScannerCandidates:
        def __init__(self, it: WatchItem) -> None:
            self.it = it

        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(self.it,),
                candidates=(ScanCandidate(item=self.it, score_card=_score()),),
                collector_kind="api",
            )

    runtime["scanner"] = _ScannerCandidates(item)

    # Minimal collector with an async fetch_topic_content used by the
    # llm_first path.
    class _Collector:
        async def fetch_topic_content(self, topic_id):  # noqa: ARG002
            return SimpleNamespace(content="body", replies=[])

    runtime["dispatcher"] = SimpleNamespace(get_collector=lambda _source: _Collector())

    audit_records: list[dict] = []

    def _audit_hook(**kwargs):
        audit_records.append(kwargs)

    runtime["audit_hook"] = _audit_hook

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    # Keyword rule still processed normally (1 approved hit, 1 dispatched).
    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]

    # llm_first path called with fail_closed=True and per-rule prompt override.
    fail_closed_calls = [c for c in judge.calls if c["fail_closed"]]
    assert fail_closed_calls, "llm_first rule must call batch_judge(fail_closed=True)"
    assert fail_closed_calls[0]["prompt_override"] == llm_rule.llm_prompt

    # Budget-skip audit event recorded with expected action + target.
    assert len(audit_records) == 1
    rec = audit_records[0]
    assert rec["action"] == "llm_first_budget_skip"
    assert rec["target_kind"] == "watch_rule"
    assert rec["target_id"] == llm_rule.name
    assert rec["status_code"] == 200
    assert "llm_first_rule" in rec["payload"]


def test_run_scan_tick_llm_first_no_approvals_when_budget_skip():
    """When LLM returns budget-exhausted verdicts, no hits are persisted for llm_first."""
    from content_watch.scanner import ScanCandidate

    settings = _settings()
    # Only an llm_first rule; keyword path stays empty.
    llm_rule = WatchRule(
        name="llm_first_only",
        enabled=True,
        source_expr="latest",
        matching_mode="llm_first",
        llm_prompt="judge {count}\n{items_text}",
    )
    item = _item()
    # Item no longer matched against keyword rule.
    store = _Store(llm_rule)
    store.list_rules = lambda *, enabled_only=False: [llm_rule]  # type: ignore[assignment]

    push_strategy = _PushStrategy()

    class _AlwaysBudgetJudge:
        async def batch_judge(self, items, *, prompt_override=None, fail_closed=False):  # noqa: ARG002
            return {
                it.topic_id: SemanticVerdict(
                    approved=False,
                    confidence=0.0,
                    reason="budget exhausted; fail-closed",
                )
                for it, _c, _s in items
            }

    runtime = _runtime(item, settings, _AlwaysBudgetJudge(), push_strategy)

    class _ScannerCandidates:
        def __init__(self, it: WatchItem) -> None:
            self.it = it

        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(self.it,),
                candidates=(ScanCandidate(item=self.it, score_card=_score()),),
                collector_kind="api",
            )

    runtime["scanner"] = _ScannerCandidates(item)

    class _Collector:
        async def fetch_topic_content(self, topic_id):  # noqa: ARG002
            return SimpleNamespace(content="body", replies=[])

    runtime["dispatcher"] = SimpleNamespace(get_collector=lambda _source: _Collector())

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    # No hits persisted, no dispatches — fail-closed.
    assert store.hit_statuses == []
    assert push_strategy.dispatched == []


def test_experiment_plan_skips_rules_from_other_sources():
    from watch_runtime.ticks import _build_experiment_plan

    settings = _settings()
    item = _item()
    rule = WatchRule(
        name="security-tag",
        enabled=True,
        source_expr="tag:security",
        include_keywords=("gpt",),
    )
    exp = SimpleNamespace(
        id=1,
        traffic_split=1.0,
        variant_a_payload=(
            '{"name":"security-tag","enabled":true,'
            '"source_expr":"latest","include_keywords":["gpt"]}'
        ),
        variant_b_payload=(
            '{"name":"security-tag","enabled":true,'
            '"source_expr":"latest","include_keywords":["gpt"]}'
        ),
    )

    class _ExperimentService:
        def __init__(self) -> None:
            self.exposures: list[tuple] = []

        def pick_variant(self, exp_id, traffic_split, topic_id, source_key, *, seed=0):
            return "a"

        def record_exposure(self, exp_id, variant, topic_id, source_key):
            self.exposures.append((exp_id, variant, topic_id, source_key))

    exp_service = _ExperimentService()

    effective_rules, experiment_jobs, experiment_assignment = _build_experiment_plan(
        exp_service=exp_service,
        exp_map={rule.name: [exp]},
        seed=0,
        source=SimpleNamespace(key="latest"),
        fetched_items=[item],
        watch_settings=settings,
        keyword_rules=[rule],
    )

    assert effective_rules == []
    assert experiment_jobs == []
    assert experiment_assignment == {}
    assert exp_service.exposures == []


def test_experiment_plan_skips_variant_from_other_sources():
    from watch_runtime.ticks import _build_experiment_plan

    settings = _settings()
    item = _item()
    rule = WatchRule(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("gpt",),
    )
    exp = SimpleNamespace(
        id=1,
        traffic_split=1.0,
        variant_a_payload=(
            '{"name":"r1","enabled":true,'
            '"source_expr":"tag:security","include_keywords":["gpt"]}'
        ),
        variant_b_payload=(
            '{"name":"r1","enabled":true,'
            '"source_expr":"latest","include_keywords":["gpt"]}'
        ),
    )

    class _ExperimentService:
        def __init__(self) -> None:
            self.exposures: list[tuple] = []

        def pick_variant(self, exp_id, traffic_split, topic_id, source_key, *, seed=0):
            return "a"

        def record_exposure(self, exp_id, variant, topic_id, source_key):
            self.exposures.append((exp_id, variant, topic_id, source_key))

    exp_service = _ExperimentService()

    effective_rules, experiment_jobs, experiment_assignment = _build_experiment_plan(
        exp_service=exp_service,
        exp_map={rule.name: [exp]},
        seed=0,
        source=SimpleNamespace(key="latest"),
        fetched_items=[item],
        watch_settings=settings,
        keyword_rules=[rule],
    )

    assert effective_rules == []
    assert experiment_jobs == []
    assert experiment_assignment == {}
    assert exp_service.exposures == []


def test_llm_first_skips_candidates_from_other_sources():
    from content_watch.scanner import ScanCandidate
    from watch_runtime.ticks import _process_llm_first_rules

    settings = _settings()
    item = _item()
    candidate = ScanCandidate(item=item, score_card=_score())
    rule = WatchRule(
        name="llm-first-tag",
        enabled=True,
        source_expr="tag:security",
        matching_mode="llm_first",
        llm_prompt="judge {count}\n{items_text}",
    )

    class _Collector:
        def __init__(self) -> None:
            self.calls: list[int] = []

        async def fetch_topic_content(self, topic_id):
            self.calls.append(topic_id)
            return SimpleNamespace(content="body", replies=[])

    class _Judge:
        def __init__(self) -> None:
            self.calls: list[int] = []

        async def batch_judge(self, items, *, prompt_override=None, fail_closed=False):
            self.calls.append(len(items))
            return {
                judged_item.topic_id: SemanticVerdict(
                    approved=True,
                    confidence=1.0,
                    reason="approved",
                )
                for judged_item, _content, _score_card in items
            }

    collector = _Collector()
    judge = _Judge()
    dedup_hit_pairs: list = []
    sem_verdicts: dict = {}

    asyncio.run(
        _process_llm_first_rules(
            llm_first_rules=[rule],
            candidates=[candidate],
            collector=collector,
            runtime={
                "watch_settings": settings,
                "dedup": Deduplicator(settings),
            },
            sem_judge=judge,
            dedup_hit_pairs=dedup_hit_pairs,
            sem_verdicts=sem_verdicts,
            store=object(),
        )
    )

    assert collector.calls == []
    assert judge.calls == []
    assert dedup_hit_pairs == []
    assert sem_verdicts == {}
