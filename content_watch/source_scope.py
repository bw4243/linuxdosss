"""Shared source scoping helpers for watch rules."""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from ai_comment_core.monitor_source_parser import parse_sources

from content_watch.models import WatchRule


def source_key(value: Any) -> str:
    """Return the source key for a MonitorSource-like object or string."""
    if isinstance(value, str):
        return value.strip()
    return str(getattr(value, "key", "") or "").strip()


def rule_applies_to_source(rule: WatchRule, source: Any) -> bool:
    """Return True when ``rule.source_expr`` includes ``source``."""
    key = source_key(source)
    if not key:
        return False
    try:
        allowed_sources = parse_sources(rule.source_expr)
    except Exception:
        return False
    return any(source_key(candidate) == key for candidate in allowed_sources)


def filter_rules_for_source(
    rules: Sequence[WatchRule] | Iterable[WatchRule],
    source: Any,
) -> list[WatchRule]:
    """Return rules whose source expression includes ``source``."""
    return [rule for rule in rules if rule_applies_to_source(rule, source)]


__all__ = ["filter_rules_for_source", "rule_applies_to_source", "source_key"]
