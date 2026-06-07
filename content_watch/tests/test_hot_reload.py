"""Hot-update seams for long-lived watch runtime components."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ai_comment_core.settings import WatchSettings
from content_watch.dedup import DedupAction, Deduplicator
from content_watch.models import WatchItem, WatchRule
from content_watch.notifier import (
    Notifier,
    NotifyChannel,
    NotifyPayload,
)
from content_watch.push import PushStrategy
from content_watch.semantic import ContentSemanticJudge


def _settings(**overrides) -> WatchSettings:
    values = dict(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=1.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=10.0,
        generic_keywords=(),
        generic_keyword_floor=2.0,
        llm_batch_size=5,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )
    values.update(overrides)
    return WatchSettings(**values)


def _item() -> WatchItem:
    return WatchItem(
        topic_id=1,
        source_key="latest",
        title="hot topic",
        url="https://example.com/t/1",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="body",
        matched_rules=("r1",),
        score=3.0,
    )


def _rule() -> WatchRule:
    return WatchRule(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("hot",),
    )


class _Channel(NotifyChannel):
    name = "test"

    def __init__(self) -> None:
        self.sent = 0

    def is_available(self) -> bool:
        return True

    def send(self, payload: NotifyPayload) -> None:
        self.sent += 1


class _Store:
    def __init__(self) -> None:
        self.notified: list[int] = []

    def mark_hit_notified(self, hit_id: int, *, notified_at=None) -> bool:
        self.notified.append(hit_id)
        return True


def test_deduplicator_update_settings_preserves_state_and_changes_cooldown():
    now = datetime(2026, 5, 11, tzinfo=timezone.utc)
    current = [now]
    dedup = Deduplicator(_settings(dedup_cooldown_hours=1.0), clock=lambda: current[0])
    item = _item()
    rule = _rule()

    first = dedup.evaluate(item, [rule])[0]
    dedup.register(first)
    current[0] = now + timedelta(hours=2)
    assert dedup.evaluate(item, [rule])[0].action is DedupAction.REFRESH

    dedup.update_settings(_settings(dedup_cooldown_hours=24.0))
    assert dedup.evaluate(item, [rule])[0].action is DedupAction.SUPPRESS


def test_push_strategy_update_settings_changes_instant_threshold():
    store = _Store()
    channel = _Channel()
    strategy = PushStrategy(
        store=store,  # type: ignore[arg-type]
        notifier=Notifier([channel], max_attempts=1, sleep=lambda _s: None),
        settings=_settings(instant_push_score_threshold=10.0),
    )

    assert strategy.dispatch_one(
        hit_id=1,
        item=_item(),
        score=5.0,
        reasons=("title:hot",),
    ).skipped == 1

    strategy.update_settings(_settings(instant_push_score_threshold=4.0))
    outcome = strategy.dispatch_one(
        hit_id=1,
        item=_item(),
        score=5.0,
        reasons=("title:hot",),
    )
    assert outcome.instant_pushed == 1
    assert channel.sent == 1
    assert store.notified == [1]


def test_notifier_update_channels_affects_subsequent_notify():
    notifier = Notifier([], max_attempts=1, sleep=lambda _s: None)
    assert notifier.notify(NotifyPayload(title="t", body="b")).outcomes == []

    channel = _Channel()
    notifier.update_channels([channel])
    result = notifier.notify(NotifyPayload(title="t", body="b"))

    assert result.delivered_count == 1
    assert channel.sent == 1


def test_semantic_judge_reconfigure_swaps_service_and_threshold():
    first_service = object()
    second_service = object()
    judge = ContentSemanticJudge(  # type: ignore[arg-type]
        first_service,
        relevance_threshold=0.3,
        max_replies=3,
    )

    judge.reconfigure(
        ai_service=second_service,
        relevance_threshold=0.9,
        max_replies=1,
    )

    assert judge._ai_service is second_service
    assert judge._relevance_threshold == 0.9
    assert judge._max_replies == 1


def test_semantic_judge_reconfigure_can_clear_cache_and_budget_checker():
    first_service = object()
    checker = lambda: True
    cache = object()
    judge = ContentSemanticJudge(  # type: ignore[arg-type]
        first_service,
        relevance_threshold=0.3,
        max_replies=3,
        cache=cache,  # type: ignore[arg-type]
        budget_checker=checker,
    )

    judge.reconfigure(cache=None, budget_checker=None)

    assert judge._cache is None
    assert judge._budget_checker is None
