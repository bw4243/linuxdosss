"""Tests for experiment integration in watch scan ticks (B1)."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

from content_watch.dedup import Deduplicator
from content_watch.models import WatchItem, WatchRule, WatchRun
from content_watch.rules import ItemScore, Reason
from content_watch.rules import score_item
from content_watch.scanner import ScanCandidate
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


def _item(topic_id: int = 123, title: str = "gpt release") -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://example.com/t/{topic_id}",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="short",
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
        self.judge_statuses: list = []
        self.runs: list[WatchRun] = []
        self._next_hit_id = 1

    def list_rules(self, *, enabled_only: bool = False):
        return [self.rule]

    def upsert_item(self, item: WatchItem) -> int:
        return 1

    def record_hit(self, verdict, *, item_id, score, reasons, status="pending"):
        hit_id = self._next_hit_id
        self._next_hit_id += 1
        self.hit_statuses.append(status)
        return hit_id

    def set_hit_judge_status(self, hit_id, *, status, confidence, reason):
        self.judge_statuses.append((hit_id, status, confidence, reason))

    def record_run(self, run: WatchRun) -> None:
        self.runs.append(run)

    def summarize_status(self):
        return SimpleNamespace(hits_total=len(self.hit_statuses), pending_count=0)

    def list_recent_runs(self, *, source_key=None, limit=100):
        return []


class _Scanner:
    def __init__(self, items, settings: WatchSettings) -> None:
        if isinstance(items, WatchItem):
            items = (items,)
        self.items = tuple(items)
        self.settings = settings

    async def scan(self, source, rules):
        candidates = []
        for item in self.items:
            first_pass = score_item(rules, item, self.settings)
            if first_pass.blocked_by is not None or first_pass.signal_score <= 0:
                continue
            candidates.append(ScanCandidate(item=item, score_card=first_pass))
        return SimpleNamespace(
            error=None,
            fetched=self.items,
            candidates=tuple(candidates),
            collector_kind="api",
        )


class _Pipeline:
    def __init__(self, settings: WatchSettings) -> None:
        self.settings = settings

    async def enrich(self, candidates, rules, *, collector=None):
        hits = []
        skipped = 0
        for candidate in candidates:
            item = candidate.item if hasattr(candidate, "item") else candidate
            second_pass = score_item(rules, item, self.settings)
            if second_pass.blocked_by is not None or not second_pass.matched_rules:
                skipped += 1
                continue
            enriched_item = replace(
                item,
                matched_rules=second_pass.matched_rules,
                score=second_pass.total_score,
            )
            hits.append(
                SimpleNamespace(
                    item=enriched_item,
                    content=SimpleNamespace(content="body", replies=[]),
                    second_pass=second_pass,
                )
            )
        return SimpleNamespace(
            hits=tuple(hits),
            failed_topic_ids=(),
            skipped_no_match=skipped,
        )


class _Dispatcher:
    def get_collector(self, source):
        return object()


class _PushStrategy:
    def __init__(self):
        self.dispatched: list[int] = []

    def dispatch_one(self, *, hit_id, item, score, reasons, notify_channels=()):
        self.dispatched.append(hit_id)
        return SimpleNamespace(total_pushed=1)


class _FakeExperimentService:
    """Fake experiment service for testing tick integration."""

    def __init__(
        self,
        *,
        variant_by_topic: dict[int, str] | None = None,
        variant_a_payload: str | None = None,
        variant_b_payload: str | None = None,
    ):
        self.exposures: list[tuple] = []
        self.hit_variants: list[tuple] = []
        self.variant_by_topic = variant_by_topic or {}
        self._running = {"r1": [SimpleNamespace(
            id=1,
            traffic_split=0.5,
            rule_name="r1",
            variant_a_payload=variant_a_payload or _variant_payload(("gpt",)),
            variant_b_payload=variant_b_payload or _variant_payload(("gpt",)),
        )]}

    def snapshot_running_rules(self):
        return self._running

    def pick_variant(self, exp_id, traffic_split, topic_id, source_key, *, seed=0):
        if topic_id in self.variant_by_topic:
            return self.variant_by_topic[topic_id]
        from web_admin.services.experiments import ExperimentService
        return ExperimentService.pick_variant(exp_id, traffic_split, topic_id, source_key, seed=seed)

    def record_exposure(self, exp_id, variant, topic_id, source_key):
        self.exposures.append((exp_id, variant, topic_id, source_key))

    def record_hit_variant(self, hit_id, exp_id, variant):
        self.hit_variants.append((hit_id, exp_id, variant))


def _variant_payload(include_keywords: tuple[str, ...], threshold: float = 1.0) -> str:
    return json.dumps({
        "name": "r1",
        "enabled": True,
        "source_expr": "latest",
        "include_keywords": list(include_keywords),
        "threshold": threshold,
        "weight": 1.0,
    })


def _runtime(items, settings, push_strategy, exp_service=None):
    runtime = {
        "parse_sources": lambda raw: [SimpleNamespace(key="latest")],
        "sources_raw": "latest",
        "scanner": _Scanner(items, settings),
        "dispatcher": _Dispatcher(),
        "pipeline": _Pipeline(settings),
        "dedup": Deduplicator(settings),
        "watch_settings": settings,
        "semantic_judge": None,
        "push_strategy": push_strategy,
        "watch_run_cls": WatchRun,
    }
    if exp_service is not None:
        runtime["experiment_service"] = lambda: exp_service
        runtime["experiment_split_seed"] = 0
    return runtime


def test_flag_off_no_experiment_tracking():
    """When experiment_service is not in runtime, no experiment logic runs."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=None),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]


def test_flag_on_records_exposure_and_hit_variant():
    """When experiment is running, exposure and hit variant are recorded."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()
    exp_service = _FakeExperimentService()

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=exp_service),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]
    # Experiment tracking should have recorded
    assert len(exp_service.exposures) == 1
    assert exp_service.exposures[0][0] == 1  # exp_id
    assert exp_service.exposures[0][2] == 123  # topic_id
    assert len(exp_service.hit_variants) == 1
    assert exp_service.hit_variants[0][0] == 1  # hit_id
    assert exp_service.hit_variants[0][1] == 1  # exp_id


def test_experiment_variant_payload_controls_scoring_before_hit():
    """The assigned variant rule, not the live rule, decides whether a hit is produced."""
    settings = _settings()
    rule = _rule()
    item = _item(topic_id=201, title="gpt release")
    store = _Store(rule)
    push_strategy = _PushStrategy()
    exp_service = _FakeExperimentService(
        variant_by_topic={201: "b"},
        variant_a_payload=_variant_payload(("gpt",)),
        variant_b_payload=_variant_payload(("ai",)),
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=exp_service),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert exp_service.exposures == [(1, "b", 201, "latest")]
    assert store.hit_statuses == []
    assert push_strategy.dispatched == []
    assert exp_service.hit_variants == []


def test_experiment_variant_can_create_candidate_missed_by_live_rule():
    """Variant first-pass scoring is based on fetched topics, not live-rule candidates only."""
    settings = _settings()
    rule = _rule()  # live rule only matches "gpt"
    item = _item(topic_id=202, title="ai release")
    store = _Store(rule)
    push_strategy = _PushStrategy()
    exp_service = _FakeExperimentService(
        variant_by_topic={202: "b"},
        variant_a_payload=_variant_payload(("gpt",)),
        variant_b_payload=_variant_payload(("ai",)),
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=exp_service),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert exp_service.exposures == [(1, "b", 202, "latest")]
    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]
    assert exp_service.hit_variants == [(1, 1, "b")]


def test_experiment_records_exposure_for_non_candidate_topic():
    """Topics assigned to a variant are exposed even when the variant rule has no signal."""
    settings = _settings()
    rule = _rule()
    item = _item(topic_id=203, title="totally unrelated")
    store = _Store(rule)
    push_strategy = _PushStrategy()
    exp_service = _FakeExperimentService(
        variant_by_topic={203: "a"},
        variant_a_payload=_variant_payload(("gpt",)),
        variant_b_payload=_variant_payload(("ai",)),
    )

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=exp_service),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert exp_service.exposures == [(1, "a", 203, "latest")]
    assert store.hit_statuses == []
    assert push_strategy.dispatched == []
    assert exp_service.hit_variants == []


def test_experiment_error_is_fail_open():
    """If experiment service raises, the hit is still processed normally."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()

    class _BrokenExpService:
        def snapshot_running_rules(self):
            return {"r1": [SimpleNamespace(id=1, traffic_split=0.5, rule_name="r1")]}

        @staticmethod
        def pick_variant(*args, **kwargs):
            raise RuntimeError("DB connection failed")

        def record_exposure(self, *args):
            raise RuntimeError("DB connection failed")

        def record_hit_variant(self, *args):
            raise RuntimeError("DB connection failed")

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=_BrokenExpService()),
            store=store,
            service_provider=lambda: None,
        )
    )

    # Hit should still be processed and dispatched
    assert store.hit_statuses == ["pending"]
    assert push_strategy.dispatched == [1]


def test_no_experiment_for_unmatched_rule():
    """If rule_name is not in experiment map, no tracking happens."""
    settings = _settings()
    rule = _rule()
    item = _item()
    store = _Store(rule)
    push_strategy = _PushStrategy()

    exp_service = _FakeExperimentService()
    exp_service._running = {"other_rule": [SimpleNamespace(id=1, traffic_split=0.5, rule_name="other_rule")]}

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, push_strategy, exp_service=exp_service),
            store=store,
            service_provider=lambda: None,
        )
    )

    assert store.hit_statuses == ["pending"]
    assert exp_service.exposures == []
    assert exp_service.hit_variants == []
