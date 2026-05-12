"""Headless watch tab controller and form draft models."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any, Callable, Iterable, List, Optional

from content_watch.models import WatchRule
from content_watch.store import WatchRuleSummary, WatchRuleVersion, WatchRuleVersionSummary, WatchStore
from watch_tab_exports import (
    export_rule_report_text,
    export_rule_version_comparison_text,
    export_rule_version_history_text,
    export_rules_json,
    format_csv,
    parse_csv,
    suggest_exclude_keywords_from_titles,
    summarize_rule_version_comparison,
)

@dataclass
class WatchRuleFormDraft:
    """In-progress edit state for a single rule.

    Mirrors :class:`WatchRule` fields one-to-one but stores list-valued
    fields as raw comma-separated strings so the user can edit them
    inline. :meth:`to_rule` validates and converts; :meth:`from_rule`
    is the inverse used to populate the form on selection.
    """

    name: str = ""
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: str = ""
    exclude_keywords: str = ""
    regex_patterns: str = ""
    author_blacklist: str = ""
    threshold: str = "1.0"
    weight: str = "1.0"
    matching_mode: str = "keyword"
    llm_prompt: str = ""
    llm_must_match_keywords: bool = False

    @classmethod
    def from_rule(cls, rule: WatchRule) -> "WatchRuleFormDraft":
        return cls(
            name=rule.name,
            enabled=rule.enabled,
            source_expr=rule.source_expr,
            include_keywords=format_csv(rule.include_keywords),
            exclude_keywords=format_csv(rule.exclude_keywords),
            regex_patterns=format_csv(rule.regex_patterns),
            author_blacklist=format_csv(rule.author_blacklist),
            threshold=str(rule.threshold),
            weight=str(rule.weight),
            matching_mode=rule.matching_mode,
            llm_prompt=rule.llm_prompt or "",
            llm_must_match_keywords=rule.llm_must_match_keywords,
        )

    def to_rule(self) -> WatchRule:
        """Validate the draft and produce a :class:`WatchRule`.

        Raises :class:`ValueError` with a user-readable Chinese message
        on any validation failure. The caller (the GUI save handler)
        surfaces these via ``messagebox.showerror``.
        """
        name = (self.name or "").strip()
        if not name:
            raise ValueError("规则名称不能为空")
        source = (self.source_expr or "").strip()
        if not source:
            raise ValueError("源表达式不能为空")
        threshold = _parse_non_negative_float(self.threshold, "阈值")
        weight = _parse_non_negative_float(self.weight, "权重")
        return WatchRule(
            name=name,
            enabled=bool(self.enabled),
            source_expr=source,
            include_keywords=parse_csv(self.include_keywords),
            exclude_keywords=parse_csv(self.exclude_keywords),
            regex_patterns=parse_csv(self.regex_patterns),
            author_blacklist=parse_csv(self.author_blacklist),
            threshold=threshold,
            weight=weight,
            matching_mode=self.matching_mode or "keyword",
            llm_prompt=self.llm_prompt.strip() or None,
            llm_must_match_keywords=bool(self.llm_must_match_keywords),
        )

    def update(self, field_name: str, value: Any) -> "WatchRuleFormDraft":
        """Return a copy with one field overridden.

        ``replace`` keeps the dataclass immutable-ish at the call site
        which makes dirty-tracking a one-line equality compare in
        :class:`WatchTabController`.
        """
        if field_name not in {f.name for f in fields(self)}:
            raise KeyError(f"WatchRuleFormDraft has no field {field_name!r}")
        return replace(self, **{field_name: value})


def _parse_non_negative_float(raw: str, label: str) -> float:
    text = (str(raw) if raw is not None else "").strip()
    if not text:
        raise ValueError(f"{label}必须填写")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{label}必须是数字") from exc
    if value < 0:
        raise ValueError(f"{label}不能为负数")
    return value


class WatchTabController:
    """Headless rule-editor state machine for the watch tab.

    The Tk widgets in :func:`init_watch_tab` push variable changes into
    this controller via :meth:`update_field`; the controller owns the
    dirty flag, the currently-loaded rule list and the
    :class:`WatchStore` round-trips. Tests instantiate the controller
    directly with a fake/in-memory store.
    """

    EMPTY_DRAFT = WatchRuleFormDraft()

    def __init__(self, store_provider: Callable[[], WatchStore]) -> None:
        self._store_provider = store_provider
        self._rules: List[WatchRule] = []
        self._selected_name: Optional[str] = None
        self._draft = WatchRuleFormDraft()
        self._baseline = WatchRuleFormDraft()

    # ----- read-only views --------------------------------------------

    @property
    def rules(self) -> tuple[WatchRule, ...]:
        return tuple(self._rules)

    @property
    def selected_name(self) -> Optional[str]:
        return self._selected_name

    @property
    def draft(self) -> WatchRuleFormDraft:
        return self._draft

    def is_dirty(self) -> bool:
        return self._draft != self._baseline

    # ----- rule list mutation -----------------------------------------

    def reload(self) -> tuple[WatchRule, ...]:
        """Refresh the in-memory rule list from the store.

        Preserves the current selection if the rule still exists;
        otherwise falls back to "no selection" and clears the form.
        """
        store = self._store_provider()
        self._rules = list(store.list_rules())
        if self._selected_name is not None:
            existing = self._find_rule(self._selected_name)
            if existing is None:
                self._selected_name = None
                self._set_draft(WatchRuleFormDraft())
        return tuple(self._rules)

    def rule_summaries(
        self, *, limit: Optional[int] = 8
    ) -> tuple[WatchRuleSummary, ...]:
        """Return the per-rule hit summary used by the stats panel."""
        store = self._store_provider()
        return tuple(store.list_rule_summaries(limit=limit))

    def export_rules_json(self) -> str:
        """Serialize the current rule set for file export."""
        return export_rules_json(self.reload())

    def import_rules(self, rules: Iterable[WatchRule]) -> int:
        """Upsert imported rules and refresh the cached list."""
        store = self._store_provider()
        selected_name = self._selected_name
        count = 0
        for rule in rules:
            store.upsert_rule(rule)
            count += 1
        self.reload()
        if selected_name is not None:
            refreshed = self._find_rule(selected_name)
            if refreshed is not None:
                self._set_draft(WatchRuleFormDraft.from_rule(refreshed))
        return count

    def suggest_exclude_keywords(self, rule_name: Optional[str] = None) -> tuple[str, ...]:
        """Suggest exclusion keywords from the recent hit titles of one rule."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        rule = self._find_rule(target_name)
        if rule is None:
            raise KeyError(f"unknown rule: {target_name!r}")
        store = self._store_provider()
        titles = store.list_recent_hit_titles(rule.name, limit=30)
        return suggest_exclude_keywords_from_titles(
            titles,
            include_keywords=rule.include_keywords,
            exclude_keywords=rule.exclude_keywords,
        )

    def auto_clean_selected_rule(self) -> tuple[str, ...]:
        """Merge suggested exclude keywords into the selected rule and save."""
        if self._selected_name is None:
            return ()
        rule = self._draft.to_rule()
        suggestions = self.suggest_exclude_keywords(rule.name)
        if not suggestions:
            return ()
        merged = tuple(dict.fromkeys((*rule.exclude_keywords, *suggestions)))
        if merged == rule.exclude_keywords:
            return ()
        cleaned = replace(rule, exclude_keywords=merged)
        store = self._store_provider()
        store.upsert_rule(cleaned)
        self._selected_name = cleaned.name
        self.reload()
        canonical = self._find_rule(cleaned.name) or cleaned
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return suggestions

    def export_rule_report(self, *, format: str = "md") -> str:
        """Render a full rule feedback report as Markdown or CSV text."""
        summaries = self.rule_summaries(limit=None)
        return export_rule_report_text(summaries, format=format)

    def export_rule_history(
        self,
        rule_name: Optional[str] = None,
        *,
        format: str = "md",
    ) -> str:
        """Render the selected rule's version history as Markdown or CSV text."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return export_rule_version_history_text((), format=format)
        store = self._store_provider()
        versions = tuple(store.list_rule_versions(target_name, limit=50))
        current_rule = self._find_rule(target_name)
        return export_rule_version_history_text(
            versions,
            rule_name=target_name,
            current_rule=current_rule,
            format=format,
        )

    def export_rule_version_comparison(
        self,
        version_id: int,
        *,
        rule_name: Optional[str] = None,
        format: str = "md",
    ) -> str:
        """Render one selected version against the current rule telemetry."""
        target_name = rule_name or self._selected_name
        if not target_name:
            raise KeyError("no rule selected")
        store = self._store_provider()
        versions = tuple(store.list_rule_version_summaries(target_name, limit=50))
        version_summary = next((v for v in versions if v.id == int(version_id)), None)
        if version_summary is None:
            raise KeyError(f"unknown rule version id: {version_id!r}")
        raw_version = next(
            (
                v
                for v in store.list_rule_versions(target_name, limit=50)
                if v.id == int(version_id)
            ),
            None,
        )
        if raw_version is None:
            raise KeyError(f"unknown rule version id: {version_id!r}")
        current_summary = self.rule_summary(target_name)
        current_rule = self._find_rule(target_name)
        return export_rule_version_comparison_text(
            raw_version,
            version_summary,
            current_summary,
            current_rule=current_rule,
            format=format,
        )

    def latest_rule_version_comparison(
        self,
        rule_name: Optional[str] = None,
    ) -> str:
        """Return the latest version-vs-current comparison for one rule."""
        target_name = rule_name or self._selected_name
        if not target_name:
            return "最近对比：请选择规则"
        store = self._store_provider()
        latest_versions = tuple(store.list_rule_version_summaries(target_name, limit=1))
        if not latest_versions:
            return "最近对比：暂无历史版本"
        current_summary = self.rule_summary(target_name)
        return "最近对比：" + summarize_rule_version_comparison(
            latest_versions[0],
            current_summary,
        )

    def rule_version_summaries(
        self,
        rule_name: Optional[str] = None,
        *,
        limit: int = 20,
    ) -> tuple[WatchRuleVersionSummary, ...]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        store = self._store_provider()
        return tuple(store.list_rule_version_summaries(target_name, limit=limit))

    def rule_summary(self, rule_name: Optional[str] = None) -> Optional[WatchRuleSummary]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return None
        for summary in self.rule_summaries(limit=None):
            if summary.rule_name == target_name:
                return summary
        return None

    def current_rule(self) -> Optional[WatchRule]:
        if self._selected_name is None:
            return None
        return self._find_rule(self._selected_name)

    def rule_versions(
        self,
        rule_name: Optional[str] = None,
        *,
        limit: int = 20,
    ) -> tuple[WatchRuleVersion, ...]:
        target_name = rule_name or self._selected_name
        if not target_name:
            return ()
        store = self._store_provider()
        return tuple(store.list_rule_versions(target_name, limit=limit))

    def rollback_rule_version(self, version_id: int) -> WatchRule:
        store = self._store_provider()
        restored = store.rollback_rule_version(version_id)
        self._selected_name = restored.name
        self.reload()
        canonical = self._find_rule(restored.name) or restored
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return canonical

    def select(self, name: str) -> WatchRuleFormDraft:
        """Load an existing rule into the form.

        Replaces the current draft + baseline so :meth:`is_dirty`
        reads false until the user edits a field.
        """
        rule = self._find_rule(name)
        if rule is None:
            raise KeyError(f"unknown rule: {name!r}")
        self._selected_name = name
        self._set_draft(WatchRuleFormDraft.from_rule(rule))
        return self._draft

    def begin_new(self) -> WatchRuleFormDraft:
        """Switch the form into "new rule" mode with empty defaults."""
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        return self._draft

    def update_field(self, field_name: str, value: Any) -> None:
        self._draft = self._draft.update(field_name, value)

    # ----- store round-trips ------------------------------------------

    def save(self) -> WatchRule:
        """Validate the draft and upsert it into the store.

        If the rule name changed (rename), the old rule is deleted first
        to avoid leaving a stale entry. The rule list is reloaded so the
        GUI sees the new ordering.
        """
        rule = self._draft.to_rule()
        store = self._store_provider()
        # Detect rename: selected_name differs from the draft's name
        old_name = self._selected_name
        if old_name and old_name != rule.name:
            # Reject rename if target name already exists (would silently overwrite)
            if store.get_rule_by_name(rule.name) is not None:
                raise ValueError(f"规则名 '{rule.name}' 已存在，无法重命名")
            store.delete_rule(old_name)
        store.upsert_rule(rule)
        self._selected_name = rule.name
        self.reload()
        canonical = self._find_rule(rule.name) or rule
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return canonical

    def delete_selected(self) -> bool:
        """Delete the currently-selected rule, if any.

        Returns ``True`` on a successful delete. The form clears so the
        user is not left staring at a phantom row.
        """
        if self._selected_name is None:
            return False
        store = self._store_provider()
        deleted = store.delete_rule(self._selected_name)
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        self.reload()
        return deleted

    # ----- internals ---------------------------------------------------

    def _find_rule(self, name: str) -> Optional[WatchRule]:
        for rule in self._rules:
            if rule.name == name:
                return rule
        return None

    def _set_draft(self, draft: WatchRuleFormDraft) -> None:
        self._draft = draft
        self._baseline = draft

