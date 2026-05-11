"""Structured field-level diff for :class:`WatchRule`.

Used by Web Admin (``GET /watch/rules/{name}/versions/{id}/diff``) and
GUI version-history dialog (Phase 2 follow-up). Kept in
``content_watch/`` so neither layer has to reach across the other.

The output schema is intentionally narrow:

* ``changed_fields`` — list of scalar field names whose values differ
  (``threshold``, ``weight``, ``source_expr``, ``enabled``).
* ``added_keywords`` / ``removed_keywords`` — per tuple-valued field
  (``include_keywords``, ``exclude_keywords``, ``regex_patterns``,
  ``author_blacklist``) the elements present in one side but not the
  other. Order-insensitive so a reorder does not look like a change.
* ``before`` / ``after`` — snapshots of the relevant fields for client
  display (full :class:`WatchRule` is left to the caller).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple

from .models import WatchRule

_SCALAR_FIELDS: Tuple[str, ...] = (
    "name",
    "enabled",
    "source_expr",
    "threshold",
    "weight",
)
_TUPLE_FIELDS: Tuple[str, ...] = (
    "include_keywords",
    "exclude_keywords",
    "regex_patterns",
    "author_blacklist",
)


@dataclass(frozen=True)
class TupleFieldDelta:
    added: Tuple[str, ...]
    removed: Tuple[str, ...]


@dataclass(frozen=True)
class RuleDiff:
    changed_fields: Tuple[str, ...]
    tuple_changes: Dict[str, TupleFieldDelta]
    before: Dict[str, object]
    after: Dict[str, object]

    def to_dict(self) -> dict:
        return {
            "changed_fields": list(self.changed_fields),
            "tuple_changes": {
                name: {"added": list(delta.added), "removed": list(delta.removed)}
                for name, delta in self.tuple_changes.items()
            },
            "added_keywords": list(
                self.tuple_changes.get(
                    "include_keywords", TupleFieldDelta((), ())
                ).added
            ),
            "removed_keywords": list(
                self.tuple_changes.get(
                    "include_keywords", TupleFieldDelta((), ())
                ).removed
            ),
            "before": dict(self.before),
            "after": dict(self.after),
        }


def diff_rules(before: WatchRule, after: WatchRule) -> RuleDiff:
    """Return a :class:`RuleDiff` comparing two snapshots."""
    changed: List[str] = []
    for field in _SCALAR_FIELDS:
        if getattr(before, field) != getattr(after, field):
            changed.append(field)

    tuple_changes: Dict[str, TupleFieldDelta] = {}
    for field in _TUPLE_FIELDS:
        before_set = set(getattr(before, field))
        after_set = set(getattr(after, field))
        added = tuple(sorted(after_set - before_set))
        removed = tuple(sorted(before_set - after_set))
        if added or removed:
            tuple_changes[field] = TupleFieldDelta(added=added, removed=removed)
            if field not in changed:
                changed.append(field)

    return RuleDiff(
        changed_fields=tuple(changed),
        tuple_changes=tuple_changes,
        before=_rule_snapshot(before),
        after=_rule_snapshot(after),
    )


def _rule_snapshot(rule: WatchRule) -> dict:
    data = asdict(rule)
    # asdict turns tuples into lists; keep lists for JSON-friendliness.
    return data


__all__ = ["RuleDiff", "TupleFieldDelta", "diff_rules"]
