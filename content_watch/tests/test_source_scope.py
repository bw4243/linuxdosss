from __future__ import annotations

from ai_comment_core.monitor_source_parser import MonitorSource
from content_watch.models import WatchRule
from content_watch.source_scope import filter_rules_for_source, rule_applies_to_source


LATEST = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
TAG_AI = MonitorSource(key="tag:ai", type="tag", value="ai", interval_minutes=10)


def test_rule_applies_to_matching_source_object() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="latest,tag:ai")

    assert rule_applies_to_source(rule, LATEST) is True
    assert rule_applies_to_source(rule, TAG_AI) is True


def test_rule_applies_to_matching_source_key_string() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="tag:ai")

    assert rule_applies_to_source(rule, "tag:ai") is True
    assert rule_applies_to_source(rule, "latest") is False


def test_invalid_source_expr_is_not_applicable() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="bad:")

    assert rule_applies_to_source(rule, "latest") is False


def test_filter_rules_for_source_preserves_order() -> None:
    latest = WatchRule(name="latest-rule", enabled=True, source_expr="latest")
    tag = WatchRule(name="tag-rule", enabled=True, source_expr="tag:ai")
    both = WatchRule(name="both-rule", enabled=True, source_expr="latest,tag:ai")

    filtered = filter_rules_for_source([latest, tag, both], "latest")

    assert [rule.name for rule in filtered] == ["latest-rule", "both-rule"]
