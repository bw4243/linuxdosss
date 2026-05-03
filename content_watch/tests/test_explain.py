"""Tests for content_watch.explain (P1-6)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from content_watch.explain import (
    DEFAULT_REASON_LIMIT,
    explain_hit,
    explain_score,
    reason_lines,
    reason_summary,
)
from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason


def _reason(
    *,
    rule: str = "vps",
    matcher: str = "include_keyword",
    field: str = "title",
    value: str = "vps",
    contribution: float = 1.0,
) -> Reason:
    return Reason(
        rule_name=rule,
        matcher=matcher,
        target_field=field,
        matched_value=value,
        contribution=contribution,
    )


def _score(*reasons: Reason, total: float = 0.0) -> ItemScore:
    return ItemScore(
        total_score=total or sum(r.contribution for r in reasons),
        matched_rules=tuple({r.rule_name for r in reasons}),
        reasons=tuple(reasons),
        blocked_by=None,
    )


def _item() -> WatchItem:
    return WatchItem(
        topic_id=1,
        source_key="latest",
        title="VPS deal",
        url="https://linux.do/t/x/1",
        author="alice",
        created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
    )


# ---------------------------------------------------------------------------
# Order + dedup contract (DoD)
# ---------------------------------------------------------------------------


class TestOrderingAndDedup:
    def test_higher_contribution_comes_first(self) -> None:
        score = _score(
            _reason(rule="a", value="x", contribution=0.5),
            _reason(rule="b", value="y", contribution=2.0),
            _reason(rule="c", value="z", contribution=1.0),
        )
        rendered = explain_score(score)
        assert [r.contribution for r in rendered] == [2.0, 1.0, 0.5]
        assert [r.rule_name for r in rendered] == ["b", "c", "a"]

    def test_duplicate_reason_tuple_collapses(self) -> None:
        # Same (rule, matcher, field, value) appearing twice with
        # slightly different contributions — defensive re-dedup keeps
        # only the first occurrence (the engine already deduped at
        # source, so both inputs would normally be identical).
        score = _score(
            _reason(rule="a", value="x", contribution=2.0),
            _reason(rule="a", value="x", contribution=1.0),
            _reason(rule="b", value="y", contribution=1.5),
        )
        rendered = explain_score(score)
        assert len(rendered) == 2
        # First survivor of the duplicate pair retained the original
        # ordering, then sort placed it appropriately.
        rule_names = [r.rule_name for r in rendered]
        assert set(rule_names) == {"a", "b"}
        contributions = [r.contribution for r in rendered]
        # Sorted descending after dedup.
        assert contributions == sorted(contributions, reverse=True)


# ---------------------------------------------------------------------------
# Output shape
# ---------------------------------------------------------------------------


class TestOutputShape:
    def test_explain_hit_alias_matches_explain_score(self) -> None:
        score = _score(_reason())
        assert explain_hit(_item(), score) == explain_score(score)

    def test_label_carries_rule_matcher_field_value(self) -> None:
        score = _score(_reason(rule="r", matcher="regex", field="body", value="0day"))
        rendered = explain_score(score)
        assert rendered[0].label == "[r] regex/body=\"0day\""

    def test_description_uses_human_matcher_label(self) -> None:
        score = _score(
            _reason(matcher="include_keyword"),
            _reason(matcher="regex", value="\\d+"),
        )
        descs = [r.description for r in explain_score(score)]
        assert all("keyword match" in d or "regex match" in d for d in descs)

    def test_reason_lines_returns_descriptions(self) -> None:
        score = _score(_reason(rule="a", contribution=2), _reason(rule="b", contribution=1))
        lines = reason_lines(score)
        assert lines[0].startswith("a:")
        assert lines[1].startswith("b:")

    def test_reason_summary_joins_with_separator(self) -> None:
        score = _score(_reason(rule="a"), _reason(rule="b"))
        summary = reason_summary(score, separator=" | ")
        assert " | " in summary


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------


class TestLimits:
    def test_limit_truncates_after_sort(self) -> None:
        score = _score(
            _reason(rule="a", value="x", contribution=0.1),
            _reason(rule="b", value="y", contribution=2.0),
            _reason(rule="c", value="z", contribution=1.0),
        )
        rendered = explain_score(score, limit=2)
        assert [r.rule_name for r in rendered] == ["b", "c"]

    def test_limit_zero_returns_empty(self) -> None:
        score = _score(_reason())
        assert explain_score(score, limit=0) == ()

    def test_limit_none_keeps_all(self) -> None:
        score = _score(*[_reason(value=f"v{i}", contribution=float(i)) for i in range(10)])
        rendered = explain_score(score, limit=None)
        assert len(rendered) == 10

    def test_default_summary_limit_caps_long_lists(self) -> None:
        score = _score(
            *[_reason(value=f"v{i}", contribution=float(i)) for i in range(20)]
        )
        lines_in_summary = reason_summary(score).split("; ")
        assert len(lines_in_summary) == DEFAULT_REASON_LIMIT
