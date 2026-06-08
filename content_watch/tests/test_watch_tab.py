"""Tests for ``linux_do_gui_watch_tab.WatchTabController`` (P3-1).

The Tk widget tree is exercised separately by smoke tests when a
display is available; this module covers the headless surface:

- ``parse_csv`` / ``format_csv`` round-tripping
- ``WatchRuleFormDraft.to_rule`` validation paths
- Controller CRUD flow against an in-memory :class:`WatchStore`
- Dirty tracking
"""

from __future__ import annotations

import os
import json
import sys
import unittest
from datetime import datetime, timezone

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

pytest.importorskip("tkinter", reason="Tkinter is not available in this Python environment")

from content_watch.dedup import (  # noqa: E402
    DedupAction,
    DedupVerdict,
    compute_dedup_key,
    compute_rule_hash,
)
from content_watch.models import WatchItem, WatchRule  # noqa: E402
from content_watch.store import (  # noqa: E402
    WatchRuleSummary,
    WatchRuleVersionSummary,
    WatchStore,
)
from linux_do_gui_watch_tab import (  # noqa: E402
    CDKEY_WEB_ADMIN_PATH,
    WatchTabLifecycle,
    export_rules_json,
    export_rule_report_text,
    export_rule_version_history_text,
    export_rule_version_comparison_text,
    render_rule_version_details,
    render_rule_version_comparison_csv,
    render_rule_version_comparison_markdown,
    render_rule_version_diff,
    render_rule_version_history_csv,
    render_rule_version_history_markdown,
    WatchRuleFormDraft,
    WatchTabController,
    format_csv,
    import_rules_json,
    parse_csv,
    render_rule_report_csv,
    render_rule_report_markdown,
    suggest_exclude_keywords_from_titles,
    summarize_rule_feedback,
    summarize_rule_version_comparison,
)


def test_cdkey_web_admin_entry_helpers() -> None:
    from linux_do_gui_watch_tab import (
        cdkey_web_admin_label,
        cdkey_web_admin_url,
    )

    assert CDKEY_WEB_ADMIN_PATH == "/cdkey"
    assert cdkey_web_admin_label() == "CDKey 监控"
    assert cdkey_web_admin_url("http://localhost:8080") == "http://localhost:8080/cdkey"


def test_watch_lifecycle_can_open_cdkey_web_admin() -> None:
    opened = []
    lifecycle = WatchTabLifecycle(
        start=lambda: None,
        stop=lambda: None,
        restart=lambda: None,
        is_running=lambda: False,
        open_cdkey_web_admin=lambda: opened.append(CDKEY_WEB_ADMIN_PATH),
    )

    assert lifecycle.open_cdkey_web_admin is not None
    lifecycle.open_cdkey_web_admin()

    assert opened == ["/cdkey"]


def _store() -> WatchStore:
    return WatchStore(":memory:")


class CsvHelpersTests(unittest.TestCase):
    def test_parse_csv_strips_and_drops_empty(self) -> None:
        self.assertEqual(parse_csv("foo, bar ,, baz"), ("foo", "bar", "baz"))

    def test_parse_csv_empty_input(self) -> None:
        self.assertEqual(parse_csv(""), ())
        self.assertEqual(parse_csv(None), ())  # type: ignore[arg-type]

    def test_format_csv_round_trip(self) -> None:
        values = ("a", "b", "c")
        self.assertEqual(parse_csv(format_csv(values)), values)


class WatchRuleFormDraftTests(unittest.TestCase):
    def test_to_rule_minimum_valid(self) -> None:
        draft = WatchRuleFormDraft(name="my-rule", source_expr="latest")
        rule = draft.to_rule()
        self.assertEqual(rule.name, "my-rule")
        self.assertEqual(rule.source_expr, "latest")
        self.assertTrue(rule.enabled)
        self.assertEqual(rule.threshold, 1.0)
        self.assertEqual(rule.weight, 1.0)

    def test_to_rule_full_csv_fields(self) -> None:
        draft = WatchRuleFormDraft(
            name="rich",
            source_expr="category:5",
            include_keywords="alpha, beta",
            exclude_keywords="spam",
            regex_patterns=r"\bfoo\b",
            author_blacklist="evil, mallory",
            threshold="2.5",
            weight="3.0",
        )
        rule = draft.to_rule()
        self.assertEqual(rule.include_keywords, ("alpha", "beta"))
        self.assertEqual(rule.exclude_keywords, ("spam",))
        self.assertEqual(rule.regex_patterns, (r"\bfoo\b",))
        self.assertEqual(rule.author_blacklist, ("evil", "mallory"))
        self.assertEqual(rule.threshold, 2.5)
        self.assertEqual(rule.weight, 3.0)

    def test_to_rule_rejects_empty_name(self) -> None:
        draft = WatchRuleFormDraft(name="   ", source_expr="latest")
        with self.assertRaises(ValueError) as ctx:
            draft.to_rule()
        self.assertIn("名称", str(ctx.exception))

    def test_to_rule_rejects_empty_source(self) -> None:
        draft = WatchRuleFormDraft(name="r", source_expr="")
        with self.assertRaises(ValueError) as ctx:
            draft.to_rule()
        self.assertIn("源", str(ctx.exception))

    def test_to_rule_rejects_non_numeric_threshold(self) -> None:
        draft = WatchRuleFormDraft(name="r", source_expr="latest", threshold="abc")
        with self.assertRaises(ValueError) as ctx:
            draft.to_rule()
        self.assertIn("阈值", str(ctx.exception))

    def test_to_rule_rejects_negative_weight(self) -> None:
        draft = WatchRuleFormDraft(name="r", source_expr="latest", weight="-1")
        with self.assertRaises(ValueError) as ctx:
            draft.to_rule()
        self.assertIn("权重", str(ctx.exception))

    def test_from_rule_round_trip(self) -> None:
        rule = WatchRule(
            name="rt",
            enabled=False,
            source_expr="latest",
            include_keywords=("x", "y"),
            exclude_keywords=("z",),
            regex_patterns=(),
            author_blacklist=("bad",),
            threshold=0.5,
            weight=4.0,
        )
        draft = WatchRuleFormDraft.from_rule(rule)
        self.assertFalse(draft.enabled)
        self.assertEqual(parse_csv(draft.include_keywords), ("x", "y"))
        self.assertEqual(draft.author_blacklist, "bad")
        # threshold / weight serialised as strings
        self.assertEqual(float(draft.threshold), 0.5)
        # to_rule should produce an equal rule.
        self.assertEqual(draft.to_rule(), rule)

    def test_update_returns_modified_copy(self) -> None:
        draft = WatchRuleFormDraft(name="a")
        new_draft = draft.update("name", "b")
        self.assertEqual(draft.name, "a")
        self.assertEqual(new_draft.name, "b")

    def test_update_rejects_unknown_field(self) -> None:
        draft = WatchRuleFormDraft()
        with self.assertRaises(KeyError):
            draft.update("not_a_field", "x")


class WatchTabControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = _store()
        self.addCleanup(self.store.close)
        self.controller = WatchTabController(lambda: self.store)

    def test_initial_state_clean(self) -> None:
        self.assertEqual(self.controller.rules, ())
        self.assertIsNone(self.controller.selected_name)
        self.assertFalse(self.controller.is_dirty())

    def test_save_persists_rule_and_clears_dirty(self) -> None:
        self.controller.update_field("name", "first")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("include_keywords", "alpha,beta")
        self.assertTrue(self.controller.is_dirty())

        rule = self.controller.save()
        self.assertEqual(rule.name, "first")
        self.assertFalse(self.controller.is_dirty())
        self.assertEqual(self.controller.selected_name, "first")
        # Reloaded list reflects the persisted rule.
        self.assertEqual([r.name for r in self.controller.rules], ["first"])

    def test_select_loads_rule_and_dirty_resets(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.controller.begin_new()
        self.controller.update_field("name", "beta")
        self.controller.update_field("source_expr", "tag:bar")
        self.controller.save()

        self.controller.select("alpha")
        self.assertEqual(self.controller.draft.name, "alpha")
        self.assertFalse(self.controller.is_dirty())

        # Edit one field — dirty should flip True; selecting the same
        # rule again should reset dirty back to False.
        self.controller.update_field("threshold", "5.0")
        self.assertTrue(self.controller.is_dirty())
        self.controller.select("alpha")
        self.assertFalse(self.controller.is_dirty())

    def test_begin_new_clears_form_and_selection(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()

        self.controller.begin_new()
        self.assertIsNone(self.controller.selected_name)
        self.assertEqual(self.controller.draft.name, "")
        self.assertFalse(self.controller.is_dirty())

    def test_delete_removes_from_store(self) -> None:
        self.controller.update_field("name", "doomed")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.controller.select("doomed")

        self.assertTrue(self.controller.delete_selected())
        self.assertEqual(self.controller.rules, ())
        self.assertIsNone(self.controller.selected_name)

    def test_delete_with_no_selection_is_noop(self) -> None:
        self.assertFalse(self.controller.delete_selected())

    def test_save_validation_does_not_persist(self) -> None:
        # Empty name → ValueError, store stays empty.
        self.controller.update_field("name", "")
        self.controller.update_field("source_expr", "latest")
        with self.assertRaises(ValueError):
            self.controller.save()
        self.assertEqual(self.store.list_rules(), [])

    def test_save_overwrites_existing_rule(self) -> None:
        self.controller.update_field("name", "x")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("threshold", "1.0")
        first = self.controller.save()
        self.assertEqual(first.threshold, 1.0)

        # Edit the same rule and save again.
        self.controller.update_field("threshold", "9.0")
        second = self.controller.save()
        self.assertEqual(second.threshold, 9.0)
        # Still only one rule on the row.
        self.assertEqual(len(self.controller.rules), 1)

    def test_export_import_rules_round_trip(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("include_keywords", "foo,bar")
        self.controller.save()

        payload = export_rules_json(self.controller.rules)
        imported = import_rules_json(payload)
        self.assertEqual(len(imported), 1)
        self.assertEqual(imported[0].name, "alpha")
        self.assertEqual(imported[0].include_keywords, ("foo", "bar"))

    def test_import_rules_upserts_and_refreshes(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()

        imported = import_rules_json(
            json.dumps(
                {
                    "version": 1,
                    "rules": [
                        {
                            "name": "alpha",
                            "enabled": False,
                            "source_expr": "tag:foo",
                            "include_keywords": ["x"],
                            "exclude_keywords": [],
                            "regex_patterns": [],
                            "author_blacklist": [],
                            "threshold": 2.0,
                            "weight": 3.0,
                        },
                        {
                            "name": "beta",
                            "enabled": True,
                            "source_expr": "latest",
                            "include_keywords": ["y"],
                            "exclude_keywords": [],
                            "regex_patterns": [],
                            "author_blacklist": [],
                            "threshold": 1.0,
                            "weight": 1.0,
                        },
                    ],
                },
                ensure_ascii=False,
            )
        )
        count = self.controller.import_rules(imported)
        self.assertEqual(count, 2)
        self.assertEqual([rule.name for rule in self.controller.rules], ["alpha", "beta"])
        self.assertFalse(self.controller.rules[0].enabled)
        self.assertEqual(self.controller.rules[0].source_expr, "tag:foo")

    def test_suggest_exclude_keywords_from_titles(self) -> None:
        suggestions = suggest_exclude_keywords_from_titles(
            [
                "GPT 抽奖 福利 活动",
                "GPT 抽奖 福利",
                "GPT 免费 活动",
                "GPT 抽奖",
            ],
            include_keywords=("gpt",),
        )
        self.assertIn("抽奖", suggestions)
        self.assertIn("福利", suggestions)
        self.assertIn("活动", suggestions)

    def test_export_rule_report_uses_all_rules(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        report = self.controller.export_rule_report(format="md")
        self.assertIn("# 规则反馈报表", report)
        self.assertIn("alpha", report)

    def test_rule_versions_latest_first(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("include_keywords", "foo")
        self.controller.save()

        self.controller.update_field("include_keywords", "foo,bar")
        self.controller.update_field("threshold", "3.5")
        self.controller.save()

        versions = self.controller.rule_versions("alpha", limit=10)
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0].event, "save")
        self.assertEqual(versions[0].rule.include_keywords, ("foo", "bar"))
        self.assertEqual(versions[1].rule.include_keywords, ("foo",))

    def test_rollback_rule_version_restores_controller_state(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("threshold", "1.0")
        self.controller.save()

        self.controller.update_field("threshold", "4.0")
        self.controller.update_field("exclude_keywords", "promo")
        self.controller.save()

        versions = self.controller.rule_versions("alpha", limit=10)
        restored = self.controller.rollback_rule_version(versions[-1].id)

        self.assertEqual(self.controller.selected_name, "alpha")
        self.assertFalse(self.controller.is_dirty())
        self.assertEqual(self.controller.draft.threshold, "1.0")
        self.assertEqual(self.controller.draft.exclude_keywords, "")
        self.assertEqual(restored.threshold, 1.0)

    def test_auto_clean_selected_rule_appends_suggestions_and_saves(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()

        store = self.controller._store_provider()  # noqa: SLF001 - test fixture
        rule = store.get_rule_by_name("alpha")
        assert rule is not None
        # Seed a couple of hits so the heuristic has something to learn from.
        now = datetime(2026, 5, 6, 10, 0, tzinfo=timezone.utc)
        for topic_id, title in ((1, "GPT 抽奖 福利"), (2, "GPT 抽奖 活动")):
            item = WatchItem(
                topic_id=topic_id,
                source_key="latest",
                title=title,
                url=f"https://forum.example/t/{topic_id}",
                author="alice",
                created_at=now,
                matched_rules=("alpha",),
                score=2.5,
            )
            item_id = store.upsert_item(item)
            verdict = DedupVerdict(
                item=item,
                rule=rule,
                dedup_key=compute_dedup_key(item, rule),
                rule_hash=compute_rule_hash(rule),
                action=DedupAction.NEW,
                first_seen_at=now,
                last_seen_at=now,
            )
            store.record_hit(verdict, item_id=item_id, score=2.0, reasons=("title:gpt",))

        suggestions = self.controller.auto_clean_selected_rule()
        self.assertIn("抽奖", suggestions)
        self.assertIn("福利", self.controller.draft.exclude_keywords)
        self.assertIn("活动", self.controller.draft.exclude_keywords)

    def test_render_rule_version_diff_and_details(self) -> None:
        current = WatchRule(
            name="alpha",
            enabled=True,
            source_expr="latest",
            include_keywords=("gpt", "codex"),
            exclude_keywords=("抽奖",),
            threshold=3.0,
            weight=1.0,
        )
        snapshot = WatchRule(
            name="alpha",
            enabled=False,
            source_expr="tag:ai",
            include_keywords=("gpt",),
            exclude_keywords=(),
            threshold=1.0,
            weight=1.0,
        )
        self.store.upsert_rule(snapshot)
        version = self.store.list_rule_versions("alpha", limit=1)[0]

        diff_lines = render_rule_version_diff(current, snapshot)
        self.assertTrue(any("状态" in line for line in diff_lines))
        self.assertTrue(any("来源" in line for line in diff_lines))
        self.assertTrue(any("阈值" in line for line in diff_lines))

        details = render_rule_version_details(version, current_rule=current)
        self.assertIn("快照内容", details)
        self.assertIn("与当前规则对比", details)
        self.assertIn("tag:ai", details)

    def test_summarize_rule_version_comparison(self) -> None:
        before = WatchRuleVersionSummary(
            id=1,
            rule_name="alpha",
            event="save",
            rule=WatchRule(name="alpha", enabled=True, source_expr="latest"),
            created_at=datetime(2026, 5, 7, 10, 0, tzinfo=timezone.utc),
            hits_total=10,
            pending_count=6,
            notified_count=2,
            skipped_count=2,
            last_seen_at=None,
        )
        after = WatchRuleSummary(
            rule_name="alpha",
            enabled=True,
            source_expr="latest",
            hits_total=8,
            pending_count=1,
            notified_count=6,
            skipped_count=1,
            last_seen_at=None,
        )
        text = summarize_rule_version_comparison(before, after)
        self.assertIn("回滚前后", text)
        self.assertIn("10→8", text)
        self.assertIn("通知率", text)
        self.assertIn("待推送", text)

    def test_export_rule_history_text_round_trip(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("include_keywords", "foo")
        self.controller.save()
        self.controller.update_field("include_keywords", "foo,bar")
        self.controller.save()

        md = self.controller.export_rule_history("alpha", format="md")
        csv_text = self.controller.export_rule_history("alpha", format="csv")

        self.assertIn("# 规则版本历史", md)
        self.assertIn("版本ID", md)
        self.assertIn("alpha", md)
        self.assertIn("version_id,event,created_at", csv_text)
        self.assertIn("save", csv_text)

        versions = self.controller.rule_versions("alpha", limit=10)
        self.assertIn("规则版本历史", render_rule_version_history_markdown(versions))
        self.assertIn("version_id", render_rule_version_history_csv(versions))
        self.assertIn(
            "规则版本历史",
            export_rule_version_history_text(versions, format="md"),
        )

    def test_export_rule_version_comparison_text_round_trip(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.update_field("include_keywords", "foo")
        self.controller.save()
        self.controller.update_field("include_keywords", "foo,bar")
        self.controller.update_field("threshold", "3.0")
        self.controller.save()

        versions = self.controller.rule_version_summaries("alpha", limit=10)
        before = versions[-1]
        after = self.controller.rule_summary("alpha")
        current = self.controller.current_rule()
        raw_version = self.controller.rule_versions("alpha", limit=10)[-1]
        md = export_rule_version_comparison_text(
            raw_version,
            before,
            after,
            current_rule=current,
            format="md",
        )
        csv_text = export_rule_version_comparison_text(
            raw_version,
            before,
            after,
            current_rule=current,
            format="csv",
        )

        self.assertIn("# 规则回滚前后对比 - alpha", md)
        self.assertIn("回滚前后：", md)
        self.assertIn("命中", md)
        self.assertIn("stage,event,hits_total", csv_text)
        self.assertIn("回滚前", csv_text)
        self.assertIn("当前", csv_text)

        self.assertIn(
            "规则回滚前后对比",
            render_rule_version_comparison_markdown(raw_version, before, after),
        )
        self.assertIn(
            "stage,event,hits_total",
            render_rule_version_comparison_csv(raw_version, before, after),
        )

    def test_controller_export_rule_version_comparison(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.controller.update_field("threshold", "2.0")
        self.controller.save()

        versions = self.controller.rule_versions("alpha", limit=10)
        payload = self.controller.export_rule_version_comparison(
            versions[-1].id,
            rule_name="alpha",
            format="md",
        )
        self.assertIn("规则回滚前后对比 - alpha", payload)
        self.assertIn("回滚前", payload)
        self.assertIn("当前", payload)

    def test_latest_rule_version_comparison_uses_latest_snapshot(self) -> None:
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.controller.update_field("threshold", "2.0")
        self.controller.save()

        text = self.controller.latest_rule_version_comparison("alpha")
        self.assertIn("最近对比：", text)
        self.assertIn("命中", text)

    def test_summarize_rule_feedback(self) -> None:
        from content_watch.store import WatchRuleSummary

        text = summarize_rule_feedback(
            [
                WatchRuleSummary(
                    rule_name="hot",
                    enabled=True,
                    source_expr="latest",
                    hits_total=10,
                    pending_count=6,
                    notified_count=1,
                    skipped_count=3,
                    last_seen_at=None,
                ),
                WatchRuleSummary(
                    rule_name="ok",
                    enabled=True,
                    source_expr="latest",
                    hits_total=4,
                    pending_count=0,
                    notified_count=4,
                    skipped_count=0,
                    last_seen_at=None,
                ),
            ]
        )
        self.assertIn("hot", text)
        self.assertIn("补排除词", text)
        self.assertIn("ok", text)
        self.assertIn("表现稳定", text)

    def test_render_rule_report_text(self) -> None:
        from content_watch.store import WatchRuleSummary

        summaries = [
            WatchRuleSummary(
                rule_name="hot",
                enabled=True,
                source_expr="latest",
                hits_total=10,
                pending_count=6,
                notified_count=1,
                skipped_count=3,
                last_seen_at=None,
            )
        ]
        md = render_rule_report_markdown(summaries)
        csv_text = render_rule_report_csv(summaries)
        self.assertIn("# 规则反馈报表", md)
        self.assertIn("hot", md)
        self.assertIn("rule_name", csv_text)
        self.assertIn("hot", csv_text)
        self.assertIn("补排除词", export_rule_report_text(summaries, format="md"))

    def test_save_rename_deletes_old_rule(self) -> None:
        """Renaming a rule via save() must not leave the old name behind."""
        self.controller.update_field("name", "original")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.assertEqual(len(self.controller.rules), 1)
        self.assertEqual(self.controller.rules[0].name, "original")

        # Now rename: select the rule, change name, save
        self.controller.select("original")
        self.controller.update_field("name", "renamed")
        self.controller.save()

        # Should have exactly one rule with the new name
        self.assertEqual(len(self.controller.rules), 1)
        self.assertEqual(self.controller.rules[0].name, "renamed")
        # Old name must not exist
        store = self.controller._store_provider()
        self.assertIsNone(store.get_rule_by_name("original"))

    def test_save_rename_to_existing_name_raises(self) -> None:
        """Renaming a rule to an already-existing name must raise ValueError."""
        # Create two rules
        self.controller.update_field("name", "alpha")
        self.controller.update_field("source_expr", "latest")
        self.controller.save()
        self.controller.begin_new()
        self.controller.update_field("name", "beta")
        self.controller.update_field("source_expr", "tag:foo")
        self.controller.save()
        self.assertEqual(len(self.controller.rules), 2)

        # Try to rename beta -> alpha (collision)
        self.controller.select("beta")
        self.controller.update_field("name", "alpha")
        with self.assertRaises(ValueError) as ctx:
            self.controller.save()
        self.assertIn("已存在", str(ctx.exception))

        # Both rules should still exist unchanged
        self.assertEqual(len(self.controller.rules), 2)
        names = {r.name for r in self.controller.rules}
        self.assertEqual(names, {"alpha", "beta"})


if __name__ == "__main__":
    unittest.main()
