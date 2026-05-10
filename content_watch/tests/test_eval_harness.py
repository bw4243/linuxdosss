"""Tests for scripts/check_watch_eval.py — offline eval harness."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from ai_comment_core.config import Config
from ai_comment_core.settings import WatchSettings, build_settings_for_test

from content_watch.models import WatchItem, WatchRule
from content_watch.rules import score_item
from content_watch.store import WatchStore

from scripts.check_watch_eval import (
    EvalSummary,
    RuleEvalResult,
    SourceEvalResult,
    evaluate_rules,
    format_json,
    format_text,
    main,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def weights() -> WatchSettings:
    cfg = Config.from_env()
    return build_settings_for_test(cfg).watch


@pytest.fixture
def store() -> WatchStore:
    s = WatchStore(":memory:")
    yield s
    s.close()


def _item(
    topic_id: int,
    title: str,
    source_key: str = "latest",
    author: str = "alice",
    excerpt: str = "",
) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key=source_key,
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author=author,
        created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
        excerpt=excerpt,
    )


def _seed_store(store: WatchStore) -> None:
    """Insert a minimal set of rules + items for testing."""
    store.upsert_rule(
        WatchRule(
            name="vps-alert",
            enabled=True,
            source_expr="latest",
            include_keywords=("VPS",),
            threshold=1.0,
        )
    )
    store.upsert_rule(
        WatchRule(
            name="rce-0day",
            enabled=True,
            source_expr="latest",
            include_keywords=("RCE", "0day"),
            regex_patterns=(r"CVE-\d{4}-\d+",),
            threshold=2.0,
        )
    )
    store.upsert_rule(
        WatchRule(
            name="disabled-rule",
            enabled=False,
            source_expr="latest",
            include_keywords=("test",),
        )
    )
    # Items: some match, some don't.
    store.upsert_item(_item(100, "Cheap VPS in Hong Kong"))
    store.upsert_item(_item(101, "RCE 0day exploit CVE-2026-1234"))
    store.upsert_item(_item(102, "Chatting about random stuff"))
    store.upsert_item(_item(103, "VPS deal with RCE fix"))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestEvaluateRules:
    def test_returns_correct_counts(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)

        assert summary.rules_total == 3
        assert summary.rules_enabled == 2
        assert summary.items_unique == 4
        assert len(summary.per_rule) == 3

    def test_matching_rule_detects_hits(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)

        vps_result = next(r for r in summary.per_rule if r.rule_name == "vps-alert")
        assert vps_result.enabled is True
        # "Cheap VPS in Hong Kong" and "VPS deal with RCE fix" contain "VPS"
        assert vps_result.items_matched >= 2

    def test_disabled_rule_scores_zero(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)

        disabled = next(r for r in summary.per_rule if r.rule_name == "disabled-rule")
        assert disabled.enabled is False
        assert disabled.items_matched == 0
        assert disabled.items_scored == 4

    def test_per_source_aggregation(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)

        assert len(summary.per_source) >= 1
        latest = next(s for s in summary.per_source if s.source_key == "latest")
        assert latest.items_total == 4
        assert latest.rules_evaluated == 2  # only enabled rules
        assert latest.items_matched > 0

    def test_no_items_returns_empty(self, store, weights) -> None:
        store.upsert_rule(
            WatchRule(name="empty", enabled=True, source_expr="latest", include_keywords=("x",))
        )
        summary = evaluate_rules(store, weights)
        assert summary.items_total == 0
        assert summary.items_unique == 0
        assert summary.per_rule[0].items_matched == 0
        assert summary.per_source == ()


class TestFormatText:
    def test_contains_rule_names(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)
        text = format_text(summary)

        assert "vps-alert" in text
        assert "rce-0day" in text
        assert "disabled-rule" in text
        assert "Per-Rule Quality" in text
        assert "Per-Source Quality" in text

    def test_empty_summary_is_valid(self, store, weights) -> None:
        summary = evaluate_rules(store, weights)
        text = format_text(summary)
        assert "Watch Offline Evaluation Report" in text


class TestFormatJson:
    def test_produces_valid_json(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)
        raw = format_json(summary)
        data = json.loads(raw)

        assert data["rules_total"] == 3
        assert isinstance(data["per_rule"], list)
        assert len(data["per_rule"]) == 3

    def test_json_includes_all_fields(self, store, weights) -> None:
        _seed_store(store)
        summary = evaluate_rules(store, weights)
        data = json.loads(format_json(summary))

        rule = data["per_rule"][0]
        assert "rule_name" in rule
        assert "items_matched" in rule
        assert "avg_score" in rule
        assert "top_reasons" in rule


class TestReadOnlyContract:
    """The harness must never bootstrap schema on an existing DB."""

    def test_main_fails_loudly_when_watch_tables_missing(
        self, tmp_path, capsys
    ) -> None:
        db_path = tmp_path / "no_watch_tables.db"
        # Create a real SQLite file with no watch tables.
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("CREATE TABLE marker (x INTEGER)")
            conn.commit()
        finally:
            conn.close()

        rc = main(["--db", str(db_path)])
        assert rc == 1
        captured = capsys.readouterr()
        assert "missing watch tables" in captured.err

        # Confirm the harness did NOT silently create the watch_rules table.
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='watch_rules'"
            ).fetchone()
        finally:
            conn.close()
        assert row is None

    def test_main_fails_when_db_path_missing(self, tmp_path, capsys) -> None:
        missing = tmp_path / "does_not_exist.db"
        rc = main(["--db", str(missing)])
        assert rc == 1
        assert "DB not found" in capsys.readouterr().err
        assert not missing.exists()

    def test_main_reports_non_table_sqlite_errors_generically(
        self, tmp_path, monkeypatch, capsys
    ) -> None:
        db_path = tmp_path / "locked.db"
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("CREATE TABLE marker (x INTEGER)")
            conn.commit()
        finally:
            conn.close()

        class BrokenWatchStore:
            def __init__(self, *args, **kwargs):
                raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr("scripts.check_watch_eval.WatchStore", BrokenWatchStore)

        rc = main(["--db", str(db_path)])
        assert rc == 1
        err = capsys.readouterr().err
        assert "failed to read DB" in err
        assert "missing watch tables" not in err


class TestSourceScoping:
    """Per-rule and per-source numbers must respect ``rule.source_expr``."""

    def test_rule_only_scores_items_from_its_own_sources(
        self, store, weights
    ) -> None:
        # rule-a applies only to "latest"; rule-b applies only to "tag:hot".
        store.upsert_rule(
            WatchRule(
                name="rule-a",
                enabled=True,
                source_expr="latest",
                include_keywords=("VPS",),
                threshold=1.0,
            )
        )
        store.upsert_rule(
            WatchRule(
                name="rule-b",
                enabled=True,
                source_expr="tag:hot",
                include_keywords=("RCE",),
                threshold=1.0,
            )
        )
        # latest items: one VPS-match, one RCE-match (must NOT count for rule-b).
        store.upsert_item(_item(100, "Cheap VPS sale", source_key="latest"))
        store.upsert_item(_item(101, "RCE 0day exploit", source_key="latest"))
        # tag:hot items: one RCE-match, one VPS-match (must NOT count for rule-a).
        store.upsert_item(_item(200, "RCE in apache", source_key="tag:hot"))
        store.upsert_item(_item(201, "VPS deal", source_key="tag:hot"))

        summary = evaluate_rules(store, weights)
        rule_a = next(r for r in summary.per_rule if r.rule_name == "rule-a")
        rule_b = next(r for r in summary.per_rule if r.rule_name == "rule-b")

        # rule-a saw only the two latest items; only the VPS title matched.
        assert rule_a.items_scored == 2
        assert rule_a.items_matched == 1
        # rule-b saw only the two tag:hot items; only the RCE title matched.
        assert rule_b.items_scored == 2
        assert rule_b.items_matched == 1

    def test_cross_source_topic_collision_kept_distinct(
        self, store, weights
    ) -> None:
        store.upsert_rule(
            WatchRule(
                name="rule-multi",
                enabled=True,
                source_expr="latest,tag:hot",
                include_keywords=("VPS",),
                threshold=1.0,
            )
        )
        # Same topic_id surfacing in two sources — must NOT collapse.
        store.upsert_item(
            WatchItem(
                topic_id=500,
                source_key="latest",
                title="VPS deal seen on latest",
                url="https://linux.do/t/from-latest/500",
                author="alice",
                created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
            )
        )
        store.upsert_item(
            WatchItem(
                topic_id=500,
                source_key="tag:hot",
                title="VPS deal seen on tag:hot",
                url="https://linux.do/t/from-hot/500",
                author="alice",
                created_at=datetime(2026, 5, 3, tzinfo=timezone.utc),
            )
        )

        summary = evaluate_rules(store, weights)
        # Both rows survive — distinct (source_key, topic_id) keys.
        assert summary.items_unique == 2
        assert summary.items_total == 2

        rule = summary.per_rule[0]
        assert rule.items_scored == 2
        assert rule.items_matched == 2

    def test_per_source_rules_evaluated_counts_only_applicable_rules(
        self, store, weights
    ) -> None:
        store.upsert_rule(
            WatchRule(
                name="rule-latest-only",
                enabled=True,
                source_expr="latest",
                include_keywords=("alpha",),
                threshold=1.0,
            )
        )
        store.upsert_rule(
            WatchRule(
                name="rule-hot-only",
                enabled=True,
                source_expr="tag:hot",
                include_keywords=("beta",),
                threshold=1.0,
            )
        )
        store.upsert_rule(
            WatchRule(
                name="rule-both",
                enabled=True,
                source_expr="latest,tag:hot",
                include_keywords=("gamma",),
                threshold=1.0,
            )
        )
        # Disabled rules must never bump the count.
        store.upsert_rule(
            WatchRule(
                name="rule-disabled-latest",
                enabled=False,
                source_expr="latest",
                include_keywords=("delta",),
                threshold=1.0,
            )
        )
        store.upsert_item(_item(1, "alpha gamma", source_key="latest"))
        store.upsert_item(_item(2, "beta gamma", source_key="tag:hot"))

        summary = evaluate_rules(store, weights)
        latest = next(s for s in summary.per_source if s.source_key == "latest")
        hot = next(s for s in summary.per_source if s.source_key == "tag:hot")

        # Each source sees its own enabled rule + the multi-source rule.
        assert latest.rules_evaluated == 2
        assert hot.rules_evaluated == 2

    def test_unrelated_source_rule_does_not_block_other_source(
        self, store, weights
    ) -> None:
        # rule-x has an exclude keyword that, if applied across sources,
        # would wrongly suppress matching items from another source.
        store.upsert_rule(
            WatchRule(
                name="rule-x",
                enabled=True,
                source_expr="latest",
                include_keywords=("VPS",),
                exclude_keywords=("spam",),
                threshold=1.0,
            )
        )
        store.upsert_rule(
            WatchRule(
                name="rule-y",
                enabled=True,
                source_expr="tag:hot",
                include_keywords=("VPS",),
                threshold=1.0,
            )
        )
        # tag:hot item contains "spam" but rule-x's exclude must NOT see it.
        store.upsert_item(_item(11, "VPS deal (spam)", source_key="tag:hot"))
        store.upsert_item(_item(12, "VPS sale", source_key="latest"))

        summary = evaluate_rules(store, weights)
        rule_y = next(r for r in summary.per_rule if r.rule_name == "rule-y")
        # rule-y on its own source: the spam tag:hot item still matches.
        assert rule_y.items_matched == 1
        assert rule_y.items_blocked == 0
