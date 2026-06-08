"""Regression coverage for the tuned production ``ai`` watch rule."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from ai_comment_core.config import Config
from ai_comment_core.settings import WatchSettings, build_settings_for_test
from content_watch.models import WatchItem, WatchRule
from content_watch.rule_io import rules_from_export_payload
from content_watch.rules import score_item


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "ai_rule_regression.json"


@pytest.fixture(scope="module")
def fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ai_rule(fixture_payload: dict[str, Any]) -> WatchRule:
    rules = rules_from_export_payload(fixture_payload["rule_export"])
    assert len(rules) == 1
    rule = rules[0]
    assert rule.name == "ai"
    return rule


@pytest.fixture(scope="module")
def watch_settings() -> WatchSettings:
    return build_settings_for_test(Config.from_env()).watch


def _score_title(rule: WatchRule, settings: WatchSettings, title: str):
    item = WatchItem(
        topic_id=999000,
        source_key="latest",
        title=title,
        url="https://linux.do/t/regression-ai-rule",
        author="",
        created_at=datetime(2026, 6, 7, tzinfo=timezone.utc),
    )
    return score_item([rule], item, settings)


def _samples(payload: dict[str, Any], group: str) -> list[dict[str, Any]]:
    samples = payload["samples"][group]
    assert isinstance(samples, list)
    return samples


def test_fixture_exports_tuned_ai_rule(fixture_payload: dict[str, Any], ai_rule: WatchRule) -> None:
    assert fixture_payload["version"] == 1
    assert "codex" in ai_rule.include_keywords
    assert "anthropic" in ai_rule.include_keywords
    assert "vibe coding" in ai_rule.include_keywords
    assert "seedance" in ai_rule.include_keywords
    assert r"(?i)(?<![a-z0-9])ai(?![a-z0-9])" in ai_rule.regex_patterns
    assert r"(大模型|语言模型|开源模型|闭源模型|模型服务)" in ai_rule.regex_patterns


def test_relevant_samples_match_keyword_rule(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    misses: list[str] = []
    for sample in _samples(fixture_payload, "relevant"):
        score = _score_title(ai_rule, watch_settings, sample["title"])
        if not score.matched_rules:
            misses.append(sample["title"])
    assert misses == []


def test_direct_irrelevant_controls_do_not_match_keyword_rule(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    false_positives: list[tuple[str, tuple[str, ...]]] = []
    for sample in _samples(fixture_payload, "irrelevant_no_keyword_match"):
        score = _score_title(ai_rule, watch_settings, sample["title"])
        if score.matched_rules:
            false_positives.append(
                (sample["title"], tuple(reason.matched_value for reason in score.reasons))
            )
    assert false_positives == []


def test_llm_rejected_samples_are_documented_keyword_hits(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    samples = _samples(fixture_payload, "llm_rejected_keyword_hits")
    assert samples
    for sample in samples:
        score = _score_title(ai_rule, watch_settings, sample["title"])
        assert score.matched_rules, sample["title"]
        assert sample["expected_final_label"] == "irrelevant"


def test_irrelevant_approved_keyword_hits_are_documented_for_final_filtering(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    samples = _samples(fixture_payload, "irrelevant_approved_keyword_hits")
    assert samples

    misses: list[str] = []
    invalid_labels: list[str] = []
    for sample in samples:
        score = _score_title(ai_rule, watch_settings, sample["title"])
        if not score.matched_rules:
            misses.append(sample["title"])
        if sample.get("expected_final_label") != "irrelevant":
            invalid_labels.append(sample["title"])

    assert misses == []
    assert invalid_labels == []


def test_low_signal_keyword_hits_are_documented_for_final_review(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    samples = _samples(fixture_payload, "low_signal_keyword_hits")
    assert samples
    invalid_labels: list[str] = []
    misses: list[str] = []
    missing_categories: list[str] = []

    for sample in samples:
        score = _score_title(ai_rule, watch_settings, sample["title"])
        if not score.matched_rules:
            misses.append(sample["title"])
        if sample.get("expected_final_label") not in {"irrelevant", "review"}:
            invalid_labels.append(sample["title"])
        if not sample.get("low_signal_category"):
            missing_categories.append(sample["title"])

    assert misses == []
    assert invalid_labels == []
    assert missing_categories == []


def test_low_signal_keyword_hits_include_kyc_verification_bypass(
    fixture_payload: dict[str, Any],
) -> None:
    samples = _samples(fixture_payload, "low_signal_keyword_hits")

    assert any(
        sample.get("low_signal_category") == "login_verification"
        and "KYC" in sample["title"]
        and "跳验证" in sample["title"]
        for sample in samples
    )
