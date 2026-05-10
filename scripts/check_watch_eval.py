#!/usr/bin/env python3
"""Read-only offline watch rule evaluator.

Loads rules + items from a WatchStore DB, re-scores items against
rules using the live rule engine, and prints a quality summary.

Usage:
    python scripts/check_watch_eval.py --db PATH [--json]

No network, no writes — safe to run against production DB copies.
The harness opens the store with ``ensure_schema=False`` so a missing
DB or missing watch tables fail loudly instead of being silently
bootstrapped.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# Ensure repo root is on sys.path so imports work when run directly.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ai_comment_core.config import Config
from ai_comment_core.settings import WatchSettings, build_settings_for_test

from content_watch.models import WatchItem, WatchRule
from content_watch.rules import ItemScore, score_item
from content_watch.store import WatchStore


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleEvalResult:
    """Offline evaluation result for a single rule."""

    rule_name: str
    enabled: bool
    source_expr: str
    items_scored: int
    items_matched: int
    items_blocked: int
    items_signal_only: int  # near-miss (signal > 0 but below threshold)
    avg_score: float
    max_score: float
    top_reasons: Tuple[str, ...]  # top-3 reason descriptions


@dataclass(frozen=True)
class SourceEvalResult:
    """Aggregated quality metrics for a single source."""

    source_key: str
    items_total: int
    items_matched: int
    items_blocked: int
    match_rate: float
    rules_evaluated: int


@dataclass(frozen=True)
class EvalSummary:
    """Full offline evaluation output."""

    db_path: str
    rules_total: int
    rules_enabled: int
    items_total: int
    items_unique: int
    per_rule: Tuple[RuleEvalResult, ...]
    per_source: Tuple[SourceEvalResult, ...]


# ---------------------------------------------------------------------------
# Core evaluator
# ---------------------------------------------------------------------------


def _reason_label(reason) -> str:
    return f"{reason.matcher}[{reason.target_field}]={reason.matched_value!r} (+{reason.contribution:.1f})"


def _rule_sources(rule: WatchRule) -> frozenset[str]:
    """Return the set of source keys a rule applies to.

    ``source_expr`` reuses the comma-separated MonitorSource syntax
    (``"latest,tag:foo"``); whitespace is tolerated. An empty result
    means the rule will never match any source — the caller should
    handle that by reporting zeros instead of cross-source bleeding.
    """
    return frozenset(
        key
        for key in (token.strip() for token in rule.source_expr.split(","))
        if key
    )


def _format_sqlite_operational_error(db_path: str, exc: sqlite3.OperationalError) -> str:
    """Render a read-only CLI failure without overclaiming the root cause."""
    message = str(exc).strip()
    lowered = message.lower()
    if "no such table:" in lowered and "watch_" in lowered:
        return f"Error: DB at {db_path} is missing watch tables: {exc}"
    return f"Error: failed to read DB at {db_path}: {exc}"


def evaluate_rules(
    store: WatchStore,
    weights: WatchSettings,
) -> EvalSummary:
    """Run offline evaluation against all rules and items in the store.

    This is fully read-only: ``score_item`` is a pure function and
    nothing is persisted back. Each rule is scored only against items
    from sources matching its own ``source_expr`` so the per-rule and
    per-source numbers reflect the dataset the rule actually sees in
    production.
    """
    rules = store.list_rules()
    enabled_rules = [r for r in rules if r.enabled]

    # Collect all sources referenced by any rule.
    seen_sources: set[str] = set()
    for rule in rules:
        seen_sources |= _rule_sources(rule)

    items_by_source: Dict[str, List[WatchItem]] = {}
    for source_key in sorted(seen_sources):
        items = store.list_items_for_source(source_key, limit=500)
        if items:
            items_by_source[source_key] = items

    # Unique items keyed by (source_key, topic_id) so the same topic
    # surfaced under two different sources is NOT collapsed — each
    # source needs to count against its own rules.
    unique_items: Dict[Tuple[str, int], WatchItem] = {}
    for source_key, items in items_by_source.items():
        for item in items:
            unique_items[(source_key, item.topic_id)] = item

    # Per-rule evaluation, scoped to the rule's own sources.
    per_rule_results: List[RuleEvalResult] = []
    for rule in rules:
        rule_sources = _rule_sources(rule)
        scoped_items = [
            item
            for (src, _topic_id), item in unique_items.items()
            if src in rule_sources
        ]

        matched = 0
        blocked = 0
        signal_only = 0
        scores: List[float] = []
        reason_counts: Dict[str, int] = defaultdict(int)

        for item in scoped_items:
            verdict: ItemScore = score_item([rule], item, weights)
            if verdict.blocked_by:
                blocked += 1
            elif verdict.matched_rules:
                matched += 1
                scores.append(verdict.total_score)
            elif verdict.signal_score > 0:
                signal_only += 1
            for reason in verdict.reasons:
                reason_counts[_reason_label(reason)] += 1

        top_reasons = sorted(reason_counts, key=lambda k: reason_counts[k], reverse=True)[:3]
        per_rule_results.append(
            RuleEvalResult(
                rule_name=rule.name,
                enabled=rule.enabled,
                source_expr=rule.source_expr,
                items_scored=len(scoped_items),
                items_matched=matched,
                items_blocked=blocked,
                items_signal_only=signal_only,
                avg_score=(sum(scores) / len(scores)) if scores else 0.0,
                max_score=max(scores) if scores else 0.0,
                top_reasons=tuple(top_reasons),
            )
        )

    # Per-source aggregation: only count rules whose ``source_expr``
    # actually mentions this source.
    per_source_results: List[SourceEvalResult] = []
    for source_key, source_items in items_by_source.items():
        rules_for_source = [
            rule for rule in enabled_rules if source_key in _rule_sources(rule)
        ]
        matched_total = 0
        blocked_total = 0
        for rule in rules_for_source:
            for item in source_items:
                verdict = score_item([rule], item, weights)
                if verdict.blocked_by:
                    blocked_total += 1
                elif verdict.matched_rules:
                    matched_total += 1

        rules_count = len(rules_for_source)
        total_evals = len(source_items) * max(rules_count, 1)
        per_source_results.append(
            SourceEvalResult(
                source_key=source_key,
                items_total=len(source_items),
                items_matched=matched_total,
                items_blocked=blocked_total,
                match_rate=(matched_total / total_evals) if total_evals else 0.0,
                rules_evaluated=rules_count,
            )
        )

    return EvalSummary(
        db_path=store.db_path,
        rules_total=len(rules),
        rules_enabled=len(enabled_rules),
        items_total=sum(len(v) for v in items_by_source.values()),
        items_unique=len(unique_items),
        per_rule=tuple(per_rule_results),
        per_source=tuple(per_source_results),
    )


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def format_text(summary: EvalSummary) -> str:
    lines: List[str] = []
    lines.append("=" * 60)
    lines.append("Watch Offline Evaluation Report")
    lines.append("=" * 60)
    lines.append(f"DB:           {summary.db_path}")
    lines.append(f"Rules:        {summary.rules_total} total, {summary.rules_enabled} enabled")
    lines.append(f"Items:        {summary.items_total} total, {summary.items_unique} unique")
    lines.append("")

    lines.append("-" * 60)
    lines.append("Per-Rule Quality")
    lines.append("-" * 60)
    for r in summary.per_rule:
        status = "ON " if r.enabled else "OFF"
        lines.append(f"  [{status}] {r.rule_name}  (source: {r.source_expr})")
        lines.append(f"       scored={r.items_scored}  matched={r.items_matched}  "
                      f"blocked={r.items_blocked}  signal_only={r.items_signal_only}")
        lines.append(f"       avg_score={r.avg_score:.2f}  max_score={r.max_score:.2f}")
        if r.top_reasons:
            lines.append(f"       top reasons: {', '.join(r.top_reasons)}")
        lines.append("")

    lines.append("-" * 60)
    lines.append("Per-Source Quality")
    lines.append("-" * 60)
    for s in summary.per_source:
        lines.append(f"  {s.source_key}: {s.items_total} items, "
                      f"{s.items_matched} matched, {s.items_blocked} blocked "
                      f"(match_rate={s.match_rate:.1%}, rules={s.rules_evaluated})")
    lines.append("")
    return "\n".join(lines)


def format_json(summary: EvalSummary) -> str:
    data = {
        "db_path": summary.db_path,
        "rules_total": summary.rules_total,
        "rules_enabled": summary.rules_enabled,
        "items_total": summary.items_total,
        "items_unique": summary.items_unique,
        "per_rule": [
            {
                "rule_name": r.rule_name,
                "enabled": r.enabled,
                "source_expr": r.source_expr,
                "items_scored": r.items_scored,
                "items_matched": r.items_matched,
                "items_blocked": r.items_blocked,
                "items_signal_only": r.items_signal_only,
                "avg_score": round(r.avg_score, 3),
                "max_score": round(r.max_score, 3),
                "top_reasons": list(r.top_reasons),
            }
            for r in summary.per_rule
        ],
        "per_source": [
            {
                "source_key": s.source_key,
                "items_total": s.items_total,
                "items_matched": s.items_matched,
                "items_blocked": s.items_blocked,
                "match_rate": round(s.match_rate, 4),
                "rules_evaluated": s.rules_evaluated,
            }
            for s in summary.per_source
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline watch rule evaluator (read-only)")
    parser.add_argument("--db", required=True, help="Path to watch SQLite DB")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args(argv)

    db_path = str(Path(args.db).resolve())
    if not Path(db_path).exists():
        print(f"Error: DB not found: {db_path}", file=sys.stderr)
        return 1

    cfg = Config.from_env()
    app = build_settings_for_test(cfg)
    weights = app.watch

    store = None
    try:
        store = WatchStore(db_path, ensure_schema=False)
        summary = evaluate_rules(store, weights)
    except sqlite3.OperationalError as exc:
        print(_format_sqlite_operational_error(db_path, exc), file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()

    if args.json:
        print(format_json(summary))
    else:
        print(format_text(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
