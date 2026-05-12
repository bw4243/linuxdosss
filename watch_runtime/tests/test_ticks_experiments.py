"""Tests for experiment integration in watch scan ticks (B1)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from content_watch.dedup import Deduplicator
from content_watch.models import WatchItem, WatchRule, WatchRun
from content_watch.rules import ItemScore, Reason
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
    def __init__(self, item: WatchItem) -> None:
        self.item = item

    async def scan(self, source, rules):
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
    def __init__(self):
        self.dispatched: list[int] = []

    def dispatch_one(self, *, hit_id, item, score, reasons):
        self.dispatched.append(hit_id)
        return SimpleNamespace(total_pushed=1)


class _FakeExperimentService:
    """Fake experiment service for testing tick integration."""

    def __init__(self):
        self.exposures: list[tuple] = []
        self.hit_variants: list[tuple] = []
        self._running = {"r1": [SimpleNamespace(
            id=1,
            traffic_split=0.5,
            rule_name="r1",
        )]}

    def snapshot_running_rules(self):
        return self._running

    @staticmethod
    def pick_variant(exp_id, traffic_split, topic_id, source_key, *, seed=0):
        from web_admin.services.experiments import ExperimentService
        return ExperimentService.pick_variant(exp_id, traffic_split, topic_id, source_key, seed=seed)

    def record_exposure(self, exp_id, variant, topic_id, source_key):
        self.exposures.append((exp_id, variant, topic_id, source_key))

    def record_hit_variant(self, hit_id, exp_id, variant):
        self.hit_variants.append((hit_id, exp_id, variant))


def _runtime(item, settings, push_strategy, exp_service=None):
    runtime = {
        "parse_sources": lambda raw: [SimpleNamespace(key="latest")],
        "sources_raw": "latest",
        "scanner": _Scanner(item),
        "dispatcher": _Dispatcher(),
        "pipeline": _Pipeline(item),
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
