"""Regression pack for 2026-05-08 watch improvements.

Covers the four sub-tasks shipped together:

1. eval harness — offline scoring + summary output
2. rule tuning — generic keyword floor scaling
3. dispatch policy — suppressed verdicts never leak into push
4. end-to-end pipeline — rules → score → dedup → push happy path

Each section pins behaviour that was either broken before or newly
added, so a future refactor cannot silently regress without tripping
at least one of these tests.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import replace
from datetime import datetime, timezone

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ai_comment_core.config import Config
from ai_comment_core.settings import WatchSettings, build_settings_for_test

from content_watch.dedup import (
    DedupAction,
    DedupVerdict,
    Deduplicator,
    compute_dedup_key,
    compute_rule_hash,
    should_dispatch,
)
from content_watch.models import WatchItem, WatchRule
from content_watch.rules import evaluate_rule, score_item
from content_watch.store import WatchStore

from scripts.check_watch_eval import evaluate_rules, format_json, format_text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utc(y: int, m: int, d: int, h: int = 0) -> datetime:
    return datetime(y, m, d, h, tzinfo=timezone.utc)


def _item(topic_id: int, title: str, source_key: str = "latest") -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key=source_key,
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author="alice",
        created_at=_utc(2026, 5, 3),
    )


@pytest.fixture
def weights() -> WatchSettings:
    cfg = Config.from_env()
    return build_settings_for_test(cfg).watch


@pytest.fixture
def store() -> WatchStore:
    s = WatchStore(":memory:")
    yield s
    s.close()


# ---------------------------------------------------------------------------
# 1. Eval harness regression
# ---------------------------------------------------------------------------


class TestEvalHarnessRegression:
    """The eval harness must produce correct summaries for a seeded store."""

    def test_eval_summary_covers_rules_and_sources(self, store, weights) -> None:
        store.upsert_rule(
            WatchRule(name="r1", enabled=True, source_expr="latest",
                      include_keywords=("VPS",), threshold=1.0)
        )
        store.upsert_rule(
            WatchRule(name="r2", enabled=False, source_expr="latest",
                      include_keywords=("x",))
        )
        store.upsert_item(_item(1, "Cheap VPS deal"))
        store.upsert_item(_item(2, "Unrelated post"))

        summary = evaluate_rules(store, weights)

        assert summary.rules_total == 2
        assert summary.rules_enabled == 1
        assert summary.items_unique == 2
        # "r1" matches item 1.
        r1 = next(r for r in summary.per_rule if r.rule_name == "r1")
        assert r1.items_matched >= 1
        # "r2" is disabled → zero matches.
        r2 = next(r for r in summary.per_rule if r.rule_name == "r2")
        assert r2.items_matched == 0

    def test_eval_json_output_is_valid(self, store, weights) -> None:
        store.upsert_rule(
            WatchRule(name="x", enabled=True, source_expr="latest",
                      include_keywords=("foo",), threshold=0.0)
        )
        store.upsert_item(_item(1, "foo bar"))
        summary = evaluate_rules(store, weights)
        data = json.loads(format_json(summary))
        assert "per_rule" in data
        assert "per_source" in data


# ---------------------------------------------------------------------------
# 2. Generic keyword floor regression
# ---------------------------------------------------------------------------


class TestGenericKeywordFloorRegression:
    """Pins the scaled-floor behavior for generic-only rules."""

    def test_single_generic_keyword_blocked_by_instant_push_threshold(
        self, weights
    ) -> None:
        rule = WatchRule(
            name="g", enabled=True, source_expr="latest",
            include_keywords=("gpt",), threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(1, "GPT 5 来了"), weights)
        # score=title_weight=3.0, floor=max(4.0,5.0)=5.0 → blocked.
        assert verdict.matched is False
        assert verdict.signal_score > 0  # near-miss kept for 2nd pass

    def test_two_generic_keywords_blocked_by_scaled_floor(self, weights) -> None:
        rule = WatchRule(
            name="g2", enabled=True, source_expr="latest",
            include_keywords=("gpt", "ai"), threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(1, "GPT and AI 讨论"), weights)
        # score=title_weight*2=6.0, floor=4.0*2=8.0 → blocked.
        assert verdict.matched is False

    def test_generic_plus_non_generic_bypasses_floor(self, weights) -> None:
        rule = WatchRule(
            name="mix", enabled=True, source_expr="latest",
            include_keywords=("gpt", "VPS"), threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(1, "GPT VPS test"), weights)
        # "VPS" is not generic → floor=0 → score clears.
        assert verdict.matched is True

    def test_default_generic_list_includes_extended_terms(self, weights) -> None:
        """The default list was extended with chatgpt, claude, etc."""
        from content_watch.rules import _is_generic_keyword
        assert _is_generic_keyword("chatgpt", weights) is True
        assert _is_generic_keyword("claude", weights) is True
        assert _is_generic_keyword("deepseek", weights) is True
        assert _is_generic_keyword("VPS", weights) is False


# ---------------------------------------------------------------------------
# 3. Dispatch policy regression
# ---------------------------------------------------------------------------


class TestDispatchPolicyRegression:
    """Pins that suppressed / zero-score hits never produce notifications."""

    def test_suppress_verdict_inserts_as_skipped(self, store) -> None:
        rule = WatchRule(
            name="r", enabled=True, source_expr="latest",
            include_keywords=("x",), threshold=1.0,
        )
        store.upsert_rule(rule)
        item = _item(1, "test topic")
        item_id = store.upsert_item(item)
        verdict = DedupVerdict(
            item=item, rule=rule,
            dedup_key=compute_dedup_key(item, rule),
            rule_hash=compute_rule_hash(rule),
            action=DedupAction.SUPPRESS,
            first_seen_at=_utc(2026, 5, 4),
            last_seen_at=_utc(2026, 5, 4),
        )
        store.record_hit(verdict, item_id=item_id, score=2.0, reasons=("kw",))
        pending = store.list_pending_hits()
        assert len(pending) == 0

    def test_should_dispatch_false_for_suppress(self) -> None:
        item = _item(1, "t")
        rule = WatchRule(
            name="r", enabled=True, source_expr="latest",
            include_keywords=("x",),
        )
        verdict = DedupVerdict(
            item=item, rule=rule,
            dedup_key="k", rule_hash="h",
            action=DedupAction.SUPPRESS,
            first_seen_at=_utc(2026, 5, 4),
            last_seen_at=_utc(2026, 5, 4),
        )
        assert should_dispatch(verdict) is False

    def test_should_dispatch_true_for_new(self) -> None:
        item = _item(1, "t")
        rule = WatchRule(
            name="r", enabled=True, source_expr="latest",
            include_keywords=("x",),
        )
        verdict = DedupVerdict(
            item=item, rule=rule,
            dedup_key="k", rule_hash="h",
            action=DedupAction.NEW,
            first_seen_at=_utc(2026, 5, 4),
            last_seen_at=_utc(2026, 5, 4),
        )
        assert should_dispatch(verdict) is True


# ---------------------------------------------------------------------------
# 4. End-to-end pipeline regression
# ---------------------------------------------------------------------------


class TestEndToEndPipeline:
    """Wires rules → score → dedup → push and verifies the happy path."""

    def test_new_match_dispatches_suppress_does_not(self, store, weights) -> None:
        rule = WatchRule(
            name="vps", enabled=True, source_expr="latest",
            include_keywords=("VPS",), threshold=1.0,
        )
        store.upsert_rule(rule)
        item = _item(1, "Cheap VPS")
        store.upsert_item(item)

        # First evaluation: score and verify match.
        verdict = score_item([rule], item, weights)
        assert "vps" in verdict.matched_rules

        # Rebuild item with matched_rules populated (as the pipeline does).
        scored_item = replace(
            item, matched_rules=verdict.matched_rules,
            score=verdict.total_score,
        )

        # Dedup: first sighting → NEW.
        dedup = Deduplicator(weights)
        dedup_verdicts = dedup.evaluate_and_register(scored_item, [rule])
        assert len(dedup_verdicts) == 1
        assert dedup_verdicts[0].action == DedupAction.NEW
        assert should_dispatch(dedup_verdicts[0]) is True

        # Record the hit.
        item_id = store.upsert_item(scored_item)
        store.record_hit(
            dedup_verdicts[0], item_id=item_id,
            score=verdict.total_score, reasons=("kw",),
        )
        assert len(store.list_pending_hits()) == 1

        # Second evaluation within cooldown → SUPPRESS.
        dedup_verdicts2 = dedup.evaluate_and_register(scored_item, [rule])
        assert dedup_verdicts2[0].action == DedupAction.SUPPRESS
        assert should_dispatch(dedup_verdicts2[0]) is False

        # Record the suppressed verdict → should not create new pending.
        store.record_hit(
            dedup_verdicts2[0], item_id=item_id,
            score=verdict.total_score, reasons=("kw",),
        )
        # Still only 1 pending (the original NEW hit).
        assert len(store.list_pending_hits()) == 1

    def test_blocked_item_never_reaches_dedup(self, weights) -> None:
        rule = WatchRule(
            name="ex", enabled=True, source_expr="latest",
            include_keywords=("VPS",),
            exclude_keywords=("expired",),
            threshold=1.0,
        )
        item = _item(1, "VPS expired deal")
        verdict = score_item([rule], item, weights)
        assert verdict.blocked_by == "ex"
        assert verdict.matched_rules == ()
        # Blocked items should never enter the dedup layer.
        assert len(verdict.matched_rules) == 0

    def test_disabled_rule_produces_no_signal(self, weights) -> None:
        rule = WatchRule(
            name="off", enabled=False, source_expr="latest",
            include_keywords=("VPS",), threshold=0.0,
        )
        item = _item(1, "VPS deal")
        verdict = score_item([rule], item, weights)
        assert verdict.total_score == 0.0
        assert verdict.matched_rules == ()
