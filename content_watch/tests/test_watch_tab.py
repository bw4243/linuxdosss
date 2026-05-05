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
import sys
import unittest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from content_watch.models import WatchRule  # noqa: E402
from content_watch.store import WatchStore  # noqa: E402
from linux_do_gui_watch_tab import (  # noqa: E402
    WatchRuleFormDraft,
    WatchTabController,
    format_csv,
    parse_csv,
)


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


if __name__ == "__main__":
    unittest.main()
