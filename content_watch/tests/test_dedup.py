"""Tests for content_watch.dedup (P1-5)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

import pytest

from ai_comment_core.config import Config
from ai_comment_core.settings import build_settings_for_test

from content_watch.dedup import (
    DedupAction,
    DedupVerdict,
    Deduplicator,
    compute_dedup_key,
    compute_rule_hash,
    normalize_url,
    should_dispatch,
)
from content_watch.models import WatchItem, WatchRule


@pytest.fixture
def weights():
    cfg = Config.from_env()
    return build_settings_for_test(cfg).watch


def _item(
    *,
    topic_id: int = 100,
    source_key: str = "latest",
    matched: tuple = ("vps",),
    url: str = "https://linux.do/t/x/100",
) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key=source_key,
        title="VPS deal",
        url=url,
        author="alice",
        created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
        matched_rules=matched,
        score=2.0,
    )


def _rule(
    *,
    name: str = "vps",
    include=("vps",),
    exclude=(),
    threshold=0.5,
    weight=1.0,
) -> WatchRule:
    return WatchRule(
        name=name,
        enabled=True,
        source_expr="latest",
        include_keywords=tuple(include),
        exclude_keywords=tuple(exclude),
        threshold=threshold,
        weight=weight,
    )


class _FixedClock:
    """tz-aware fake clock — drop-in for ``datetime.now``."""

    def __init__(self, start: datetime) -> None:
        self._t = start

    def __call__(self) -> datetime:
        return self._t

    def advance(self, **kwargs) -> None:
        self._t = self._t + timedelta(**kwargs)


# ---------------------------------------------------------------------------
# Hash / key derivation
# ---------------------------------------------------------------------------


class TestRuleHash:
    def test_rename_does_not_change_hash(self) -> None:
        a = _rule(name="vps")
        b = _rule(name="vps_v2")  # same matchers, different display name
        assert compute_rule_hash(a) == compute_rule_hash(b)

    def test_keyword_set_changes_hash(self) -> None:
        a = _rule(include=("vps",))
        b = _rule(include=("vps", "deal"))
        assert compute_rule_hash(a) != compute_rule_hash(b)

    def test_keyword_order_does_not_change_hash(self) -> None:
        a = _rule(include=("vps", "deal"))
        b = _rule(include=("deal", "vps"))
        assert compute_rule_hash(a) == compute_rule_hash(b)


class TestDedupKey:
    def test_topic_id_present_uses_id_form(self) -> None:
        item = _item(topic_id=999)
        rule = _rule()
        key = compute_dedup_key(item, rule)
        assert "::id:999::" in key
        assert key.startswith("latest::")

    def test_zero_topic_id_falls_back_to_normalized_url(self) -> None:
        item = _item(
            topic_id=0,
            url="https://linux.do/t/foo/0?u=alice#reply-3",
        )
        rule = _rule()
        key = compute_dedup_key(item, rule)
        # Query / fragment stripped, no double-slash artifacts.
        assert "u=alice" not in key
        assert "#reply-3" not in key
        assert "::url:https://linux.do/t/foo/0::" in key


class TestNormalizeUrl:
    def test_strips_query_fragment_and_trailing_slash(self) -> None:
        normalized = normalize_url(
            "https://linux.do/t/foo/123/?u=alice#reply-3"
        )
        assert normalized == "https://linux.do/t/foo/123"


# ---------------------------------------------------------------------------
# Deduplicator behaviour
# ---------------------------------------------------------------------------


class TestDeduplicatorVerdicts:
    def test_first_sighting_is_new(self, weights) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        item = _item(topic_id=1, matched=("vps",))

        verdicts = d.evaluate(item, [rule])
        assert len(verdicts) == 1
        assert verdicts[0].action is DedupAction.NEW
        assert verdicts[0].first_seen_at == clock()
        # Evaluate is non-mutating until register() runs.
        assert len(d) == 0

    def test_register_then_immediate_re_eval_is_suppress(self, weights) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        item = _item(topic_id=2, matched=("vps",))

        d.evaluate_and_register(item, [rule])
        clock.advance(minutes=1)  # well within cooldown
        again = d.evaluate(item, [rule])
        assert again[0].action is DedupAction.SUPPRESS
        # First-seen preserved, last-seen advanced to "now".
        assert again[0].first_seen_at < again[0].last_seen_at

    def test_after_cooldown_action_is_refresh(self, weights) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        item = _item(topic_id=3, matched=("vps",))

        d.evaluate_and_register(item, [rule])
        # Advance just past cooldown.
        clock.advance(hours=weights.dedup_cooldown_hours, seconds=1)
        again = d.evaluate(item, [rule])
        assert again[0].action is DedupAction.REFRESH
        # First-seen preserved across the cooldown window.
        first_verdict = next(iter(d._state.values()))
        assert again[0].first_seen_at == first_verdict.first_seen_at

    def test_different_rules_dedup_independently(self, weights) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        vps = _rule(name="vps", include=("vps",))
        sec = _rule(name="security", include=("0day",))
        item = _item(topic_id=4, matched=("vps", "security"))

        verdicts = d.evaluate_and_register(item, [vps, sec])
        actions = [v.action for v in verdicts]
        assert actions == [DedupAction.NEW, DedupAction.NEW]
        # Two distinct dedup keys → two state entries.
        assert len(d) == 2

    def test_unknown_matched_rule_is_skipped_with_warning(
        self, weights, caplog
    ) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        item = _item(topic_id=5, matched=("nonexistent",))

        verdicts = d.evaluate(item, [_rule()])
        assert verdicts == []

    def test_register_only_after_success_keeps_window_open(
        self, weights
    ) -> None:
        """Splitting evaluate / register lets a failed push leave
        dedup state untouched, so the next round can re-notify."""
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        item = _item(topic_id=6, matched=("vps",))

        # First evaluate but don't register (simulating push failure).
        verdicts = d.evaluate(item, [rule])
        assert verdicts[0].action is DedupAction.NEW
        # State still empty.
        assert len(d) == 0

        # Next round, even seconds later, is still NEW because we
        # never recorded the prior sighting.
        clock.advance(seconds=30)
        again = d.evaluate(item, [rule])
        assert again[0].action is DedupAction.NEW


class TestDeduplicatorRehydrate:
    def test_rehydrate_restores_recent_state(self, weights) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 30, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        item = _item(topic_id=8, matched=("vps",))
        key = compute_dedup_key(item, rule)
        first_seen = datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc)
        last_seen = datetime(2026, 5, 3, 12, 20, tzinfo=timezone.utc)

        loaded = d.rehydrate([(key, first_seen, last_seen)])

        assert loaded == 1
        again = d.evaluate(item, [rule])
        assert again[0].action is DedupAction.SUPPRESS
        assert again[0].first_seen_at == first_seen
        assert again[0].last_seen_at == clock()


class TestDispatchGate:
    def test_suppress_verdict_does_not_dispatch(self, weights) -> None:
        rule = _rule()
        item = _item(topic_id=9, matched=("vps",))
        verdict = DedupVerdict(
            item=item,
            rule=rule,
            dedup_key=compute_dedup_key(item, rule),
            rule_hash=compute_rule_hash(rule),
            action=DedupAction.SUPPRESS,
            first_seen_at=datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
            last_seen_at=datetime(2026, 5, 3, 12, 1, tzinfo=timezone.utc),
        )
        assert should_dispatch(verdict) is False

    def test_new_verdict_dispatches(self, weights) -> None:
        rule = _rule()
        item = _item(topic_id=10, matched=("vps",))
        verdict = DedupVerdict(
            item=item,
            rule=rule,
            dedup_key=compute_dedup_key(item, rule),
            rule_hash=compute_rule_hash(rule),
            action=DedupAction.NEW,
            first_seen_at=datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
            last_seen_at=datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc),
        )
        assert should_dispatch(verdict) is True


class TestDeduplicatorScopes:
    def test_same_topic_different_source_dedup_independently(
        self, weights
    ) -> None:
        clock = _FixedClock(datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc))
        d = Deduplicator(weights, clock=clock)
        rule = _rule()
        a = _item(topic_id=7, source_key="latest", matched=("vps",))
        b = _item(topic_id=7, source_key="tag:deals", matched=("vps",))

        d.evaluate_and_register(a, [rule])
        verdict = d.evaluate(b, [rule])
        assert verdict[0].action is DedupAction.NEW
