"""Tests for content_watch.rules (P1-3).

DoD requires ≥6 covering keyword / regex / blacklist / weighted-score
branches. We exceed that here so the contract for the notifier
(P2-3) and dedup hash (P1-5) is locked in: reasons are stable, sorted,
deduplicated, and the blocked-by field appears exactly when expected.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.config import Config
from ai_comment_core.settings import (
    WatchSettings,
    build_settings_for_test,
)

from content_watch.models import WatchItem, WatchRule
from content_watch.rules import (
    ItemScore,
    Reason,
    RuleScore,
    evaluate_rule,
    score_item,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def weights() -> WatchSettings:
    """Build the default WatchSettings via the real Config path so the
    weights under test are the same numbers the GUI sees in production
    (title=3, body=1.5, reply=1, author=0.5)."""
    cfg = Config.from_env()
    app = build_settings_for_test(cfg)
    return app.watch


def _item(
    *,
    title: str = "VPS deal",
    author: str = "alice",
    excerpt: str = "",
    topic_id: int = 12345,
) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author=author,
        created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
        excerpt=excerpt,
    )


def _content(
    *,
    title: str = "VPS deal",
    body: str = "cheap VPS in HK",
    replies: Optional[list] = None,
    main_author_id: int = 0,
    main_author_username: str = "",
) -> TopicContent:
    return TopicContent(
        topic_id=12345,
        title=title,
        content=body,
        replies=replies if replies is not None else [],
        reply_count=len(replies or []),
        main_author_id=main_author_id,
        main_author_username=main_author_username,
    )


# ---------------------------------------------------------------------------
# Single-rule keyword matching
# ---------------------------------------------------------------------------


class TestKeywordMatching:
    def test_title_keyword_hit_scores_at_title_weight(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=1.0,
        )
        verdict = evaluate_rule(rule, _item(title="Cheap VPS"), weights)
        assert verdict.score == pytest.approx(weights.score_title_weight)
        assert verdict.matched is True
        assert verdict.blocked is False
        assert len(verdict.reasons) == 1
        assert verdict.reasons[0].matcher == "include_keyword"
        assert verdict.reasons[0].target_field == "title"
        assert verdict.reasons[0].matched_value == "VPS"

    def test_keyword_match_is_case_insensitive(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
        )
        verdict = evaluate_rule(rule, _item(title="cheap VPS deal"), weights)
        assert verdict.matched is True

    def test_body_match_uses_body_weight(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("HK",),
            threshold=0.0,
        )
        item = _item(title="No match here")
        content = _content(title="No match here", body="Server in HK")
        verdict = evaluate_rule(rule, item, weights, content=content)
        # Body weight only — title doesn't contain "HK".
        assert verdict.score == pytest.approx(weights.score_body_weight)
        assert verdict.reasons[0].target_field == "body"

    def test_reply_match_uses_reply_weight(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("HK",),
            threshold=0.0,
        )
        replies = [Reply(user_id=2, username="bob", content="HK ?", created_at="2026")]
        content = _content(title="off topic", body="off topic", replies=replies)
        verdict = evaluate_rule(rule, _item(title="off topic"), weights, content=content)
        assert verdict.score == pytest.approx(weights.score_reply_weight)
        assert verdict.reasons[0].target_field == "reply"

    def test_threshold_below_score_marks_unmatched(self, weights) -> None:
        rule = WatchRule(
            name="strict",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=weights.score_title_weight + 0.01,  # just over
        )
        verdict = evaluate_rule(rule, _item(title="VPS deal"), weights)
        assert verdict.score == pytest.approx(weights.score_title_weight)
        assert verdict.matched is False  # under threshold

    def test_single_generic_keyword_is_treated_as_low_precision(
        self, weights
    ) -> None:
        rule = WatchRule(
            name="gpt",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="GPT 5.6出来了吗？"), weights)
        assert verdict.score == pytest.approx(weights.score_title_weight)
        assert verdict.signal_score == pytest.approx(weights.score_title_weight)
        assert verdict.matched is False

    def test_generic_keyword_floor_is_configurable(self, weights) -> None:
        relaxed = replace(weights, generic_keyword_floor=0.0)
        rule = WatchRule(
            name="gpt",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="GPT 5.6出来了吗？"), relaxed)
        assert verdict.matched is True

    def test_generic_keyword_list_is_configurable(self, weights) -> None:
        tuned = replace(weights, generic_keywords=("coupon",), generic_keyword_floor=10.0)
        rule = WatchRule(
            name="gpt",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="GPT 5.6出来了吗？"), tuned)
        assert verdict.matched is True

    def test_zero_threshold_empty_rule_does_not_match(self, weights) -> None:
        rule = WatchRule(
            name="empty-zero",
            enabled=True,
            source_expr="latest",
            threshold=0.0,
        )

        verdict = evaluate_rule(rule, _item(title="anything"), weights)

        assert verdict.score == 0.0
        assert verdict.signal_score == 0.0
        assert verdict.matched is False

    def test_single_generic_keyword_title_plus_body_still_needs_strong_signal(
        self, weights
    ) -> None:
        rule = WatchRule(
            name="gpt",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt",),
            threshold=0.0,
        )
        item = _item(title="GPT 还能这样用吗？")
        content = _content(title="GPT 还能这样用吗？", body="正文里也只是顺带提到 gpt")
        verdict = evaluate_rule(rule, item, weights, content=content)
        assert verdict.score == pytest.approx(
            weights.score_title_weight + weights.score_body_weight
        )
        assert verdict.matched is False

    def test_multiple_generic_keywords_blocked_by_scaled_floor(self, weights) -> None:
        rule = WatchRule(
            name="gpt-ai",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt", "ai"),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="GPT and AI 热门讨论"), weights)
        assert verdict.score == pytest.approx(weights.score_title_weight * 2)
        # Two generic keywords → floor scales to 8.0, score 6.0 < 8.0.
        assert verdict.matched is False

    def test_generic_plus_non_generic_still_matches(self, weights) -> None:
        rule = WatchRule(
            name="gpt-vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt", "VPS"),
            threshold=0.0,
        )
        # "VPS" is not generic, so the floor does not apply.
        verdict = evaluate_rule(rule, _item(title="GPT VPS benchmark"), weights)
        assert verdict.matched is True

    def test_no_keywords_no_score(self, weights) -> None:
        rule = WatchRule(
            name="empty",
            enabled=True,
            source_expr="latest",
        )
        verdict = evaluate_rule(rule, _item(title="anything"), weights)
        assert verdict.score == 0.0
        assert verdict.matched is False
        assert verdict.reasons == ()

    def test_disabled_rule_returns_zero_quietly(self, weights) -> None:
        rule = WatchRule(
            name="off",
            enabled=False,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="VPS deal"), weights)
        assert verdict.matched is False
        assert verdict.blocked is False
        assert verdict.reasons == ()


# ---------------------------------------------------------------------------
# Regex
# ---------------------------------------------------------------------------


class TestRegex:
    def test_regex_match_uses_field_weight(self, weights) -> None:
        rule = WatchRule(
            name="usd",
            enabled=True,
            source_expr="latest",
            regex_patterns=(r"USD\$\d+",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="VPS USD$5/mo"), weights)
        assert verdict.score == pytest.approx(weights.score_title_weight)
        assert verdict.reasons[0].matcher == "regex"
        assert verdict.reasons[0].matched_value == "USD$5"

    def test_regex_scans_multiple_fields_without_reusing_loop_state(self, weights) -> None:
        rule = WatchRule(
            name="ai",
            enabled=True,
            source_expr="latest",
            regex_patterns=(r"(?i)(?<![a-z0-9])ai(?![a-z0-9])",),
            threshold=0.0,
        )
        content = _content(
            title="AI API access",
            body="Body also mentions AI in a second field.",
        )

        verdict = evaluate_rule(
            rule,
            _item(title="AI API access"),
            weights,
            content=content,
        )

        assert verdict.matched is True
        assert verdict.score == pytest.approx(
            weights.score_title_weight + weights.score_body_weight
        )
        assert [reason.target_field for reason in verdict.reasons] == ["title", "body"]

    def test_invalid_regex_is_logged_and_skipped(self, weights, caplog) -> None:
        rule = WatchRule(
            name="bad",
            enabled=True,
            source_expr="latest",
            regex_patterns=(r"[unbalanced",),  # invalid
            include_keywords=("VPS",),
            threshold=0.0,
        )
        verdict = evaluate_rule(rule, _item(title="VPS"), weights)
        # The keyword still fires; the invalid regex was skipped.
        assert any(r.matcher == "include_keyword" for r in verdict.reasons)
        # No regex reasons at all.
        assert all(r.matcher != "regex" for r in verdict.reasons)


# ---------------------------------------------------------------------------
# Excludes & blacklist
# ---------------------------------------------------------------------------


class TestExcludeAndBlacklist:
    def test_exclude_keyword_blocks_rule(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            exclude_keywords=("游戏",),
            threshold=0.0,
        )
        item = _item(title="VPS 游戏服务器")
        verdict = evaluate_rule(rule, item, weights)
        assert verdict.blocked is True
        assert verdict.matched is False
        assert verdict.score == 0.0
        # The single reason carries the blocking exclude, not the
        # would-be include reason.
        assert len(verdict.reasons) == 1
        assert verdict.reasons[0].matcher == "exclude_keyword"
        assert verdict.reasons[0].matched_value == "游戏"

    def test_exclude_keyword_in_body_also_blocks(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            exclude_keywords=("scam",),
            threshold=0.0,
        )
        item = _item(title="VPS deal")
        content = _content(title="VPS deal", body="this is a scam")
        verdict = evaluate_rule(rule, item, weights, content=content)
        assert verdict.blocked is True

    def test_author_blacklist_blocks_rule(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            author_blacklist=("spammer",),
            threshold=0.0,
        )
        verdict = evaluate_rule(
            rule, _item(title="VPS deal", author="spammer"), weights
        )
        assert verdict.blocked is True
        assert verdict.reasons[0].matcher == "author_blacklist"
        assert verdict.reasons[0].matched_value == "spammer"

    def test_author_blacklist_case_insensitive(self, weights) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            author_blacklist=("Spammer",),
            threshold=0.0,
        )
        verdict = evaluate_rule(
            rule, _item(title="VPS", author="spammer"), weights
        )
        assert verdict.blocked is True

    def test_author_blacklist_matches_second_pass_main_author_username(
        self, weights
    ) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            author_blacklist=("Spammer",),
            threshold=0.0,
        )
        verdict = evaluate_rule(
            rule,
            _item(title="VPS", author=""),
            weights,
            content=_content(main_author_username="spammer"),
        )
        assert verdict.blocked is True
        assert verdict.reasons[0].matcher == "author_blacklist"
        assert verdict.reasons[0].matched_value == "Spammer"

    def test_author_blacklist_matches_second_pass_main_author_id(
        self, weights
    ) -> None:
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            author_blacklist=("42",),
            threshold=0.0,
        )
        verdict = evaluate_rule(
            rule,
            _item(title="VPS", author=""),
            weights,
            content=_content(main_author_id=42),
        )
        assert verdict.blocked is True
        assert verdict.reasons[0].matched_value == "42"


# ---------------------------------------------------------------------------
# Reasons: dedup + ordering
# ---------------------------------------------------------------------------


class TestReasonOrdering:
    def test_reasons_sorted_by_contribution_desc(self, weights) -> None:
        # Two matches: title (weight 3.0) and body (weight 1.5).
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=0.0,
        )
        item = _item(title="VPS deal")
        content = _content(title="VPS deal", body="VPS in HK")
        verdict = evaluate_rule(rule, item, weights, content=content)
        contributions = [r.contribution for r in verdict.reasons]
        assert contributions == sorted(contributions, reverse=True)
        # The top reason should carry the title weight.
        assert verdict.reasons[0].target_field == "title"

    def test_duplicate_reasons_deduplicated(self, weights) -> None:
        # Two replies both contain "VPS" — same matcher/field/value
        # tuple, should collapse to one Reason in the final tuple.
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=0.0,
        )
        replies = [
            Reply(user_id=2, username="bob", content="VPS!", created_at="2026"),
            Reply(user_id=3, username="carol", content="VPS!!", created_at="2026"),
        ]
        content = _content(title="off topic", body="off topic", replies=replies)
        verdict = evaluate_rule(
            rule, _item(title="off topic"), weights, content=content
        )
        # Both replies hit but reasons are dedup'd by (rule, matcher,
        # field, value) — the reply contribution should appear once.
        reply_reasons = [r for r in verdict.reasons if r.target_field == "reply"]
        assert len(reply_reasons) == 1


# ---------------------------------------------------------------------------
# score_item — multi-rule aggregation
# ---------------------------------------------------------------------------


class TestScoreItemAggregation:
    def test_two_rules_match_total_sums(self, weights) -> None:
        rule_a = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=0.0,
            weight=1.0,
        )
        rule_b = WatchRule(
            name="hk",
            enabled=True,
            source_expr="latest",
            include_keywords=("HK",),
            threshold=0.0,
            weight=2.0,  # rule weight multiplier
        )
        item = _item(title="VPS in HK")
        verdict = score_item([rule_a, rule_b], item, weights)
        assert isinstance(verdict, ItemScore)
        assert verdict.matched_rules == ("vps", "hk")
        assert verdict.blocked_by is None
        # rule_a: title_weight × 1.0; rule_b: title_weight × 2.0
        expected = weights.score_title_weight * 1.0 + weights.score_title_weight * 2.0
        assert verdict.total_score == pytest.approx(expected)

    def test_one_blocked_rule_suppresses_other_rule_score(self, weights) -> None:
        rule_a = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=0.0,
        )
        rule_b = WatchRule(
            name="exclude-games",
            enabled=True,
            source_expr="latest",
            exclude_keywords=("游戏",),
        )
        item = _item(title="VPS 游戏专用")
        verdict = score_item([rule_a, rule_b], item, weights)
        assert verdict.blocked_by == "exclude-games"
        # blocked => total_score collapsed to 0 even though rule_a
        # would have scored on its own.
        assert verdict.total_score == 0.0
        assert verdict.matched_rules == ()
        # Reasons preserved across both rules so the audit log can
        # explain the suppression alongside the would-be match.
        assert any(r.matcher == "exclude_keyword" for r in verdict.reasons)
        assert any(r.matcher == "include_keyword" for r in verdict.reasons)

    def test_no_rules_no_score(self, weights) -> None:
        verdict = score_item([], _item(), weights)
        assert verdict.total_score == 0.0
        assert verdict.matched_rules == ()
        assert verdict.reasons == ()
        assert verdict.blocked_by is None

    def test_below_threshold_rule_does_not_count_as_matched(self, weights) -> None:
        rule = WatchRule(
            name="strict",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=weights.score_title_weight * 10,  # impossible
        )
        verdict = score_item([rule], _item(title="VPS"), weights)
        assert verdict.matched_rules == ()
        assert verdict.total_score == 0.0
        assert verdict.signal_score == pytest.approx(weights.score_title_weight)
        # But reasons are still surfaced (this is the diagnostic path).
        assert len(verdict.reasons) == 1
