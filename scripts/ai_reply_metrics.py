#!/usr/bin/env python3
"""Aggregate AI reply metrics for the D1 observation period.

Reads counts through ``LinuxDo.linuxdo.ai_reply_storage`` facade only
(no direct ``storage.fetch_*`` imports — D0e boundary).

Usage::

    python3 scripts/ai_reply_metrics.py --since 7d
    python3 scripts/ai_reply_metrics.py --since 24h

Output is JSON on stdout. Empty DB → ``{"runs": 0, ...}`` so downstream
pipelines / reports can key off ``runs`` without special-casing.

What is measurable from the current schema:

* ``decision_counts`` — posts with ``ai_reply_decision`` set in period
* ``status_counts``   — posts with ``ai_reply_status`` set in period
* ``derived_rates``   — publish / failure / skip ratios

What is NOT measurable from the current schema (noted in ``notes``):

* Gemini timeout rate — requires log parsing or a new column
* Generation latency p50/p95 — no timing column on posts today
* Author-filter false-positive rate — requires human labeling
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
LINUXDO_ROOT = REPO_ROOT / "LinuxDo"

# Columns this script's aggregation relies on (A2 decision axis + legacy
# status axis). Preflight rejects DBs missing any of these so "empty
# results" always means "schema is fine, no rows yet", never "schema is
# broken and we silently returned runs=0".
REQUIRED_COLUMNS_METRICS = (
    "ai_reply_decision",
    "ai_reply_decided_at",
    "ai_reply_draft",
    "ai_reply_status",
    "ai_reply_at",
)


def parse_since(spec: str) -> int:
    """Parse a duration like ``7d`` / ``24h`` / ``30m`` into seconds."""
    if not spec:
        raise ValueError("since spec must not be empty")
    unit_map = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    unit = spec[-1].lower()
    if unit not in unit_map:
        raise ValueError(f"unknown unit in {spec!r} (expected d/h/m/s)")
    try:
        n = int(spec[:-1])
    except ValueError as exc:
        raise ValueError(f"bad duration magnitude in {spec!r}") from exc
    if n < 0:
        raise ValueError(f"since must be non-negative: {spec!r}")
    return n * unit_map[unit]


def _rate(numerator: int, denominator: int) -> Optional[float]:
    """Return a rounded ratio or None when the denominator is zero."""
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def build_metrics(
    counts: Mapping[str, Mapping[str, int]],
    *,
    period: str,
    end_epoch: int,
    duration_seconds: int,
) -> Dict[str, Any]:
    """Pure assembler — shape the JSON output. No I/O."""
    decisions = dict(counts.get("decisions", {}) or {})
    statuses = dict(counts.get("statuses", {}) or {})

    drafted = int(decisions.get("drafted", 0))
    published = int(decisions.get("published", 0))
    skipped = int(decisions.get("skipped", 0))
    replied = int(statuses.get("replied", 0))
    failed = int(statuses.get("failed", 0))

    runs = drafted + published + skipped

    return {
        "period": period,
        "period_start_epoch": max(0, end_epoch - duration_seconds),
        "period_end_epoch": end_epoch,
        "runs": runs,
        "decision_counts": {
            "drafted": drafted,
            "published": published,
            "skipped": skipped,
        },
        "status_counts": statuses,
        "derived_rates": {
            "publish_rate": _rate(published, runs),
            "skip_rate": _rate(skipped, runs),
            "failure_rate": _rate(failed, replied + failed),
        },
        "notes": [
            "timeout_rate: not derivable from storage (requires log parsing)",
            "generation_latency_p50_p95: not tracked in storage (needs timing column)",
            "author_filter_false_positive_rate: requires human labeling of filtered posts",
        ],
    }


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Emit AI reply dry-run metrics as JSON for the D1 observation period",
    )
    p.add_argument(
        "--since",
        default="7d",
        help="duration window, e.g. '7d' / '24h' / '30m' (default: 7d)",
    )
    return p.parse_args(argv)


def _load_facade():
    """Add LinuxDo/ to sys.path and import the facade (lazy for testability)."""
    sys.path.insert(0, str(LINUXDO_ROOT))
    from linuxdo.ai_reply_storage import get_metrics_since  # type: ignore[import-not-found]

    return get_metrics_since


def _load_verify_schema():
    """Hook for D1x-a preflight — kept separate so smoke tests can stub it
    independently of ``_load_facade`` (the facade data path)."""
    sys.path.insert(0, str(LINUXDO_ROOT))
    from linuxdo.ai_reply_storage import verify_schema  # type: ignore[import-not-found]

    return verify_schema


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    try:
        duration_s = parse_since(args.since)
    except ValueError as exc:
        print(f"# bad --since: {exc}", file=sys.stderr)
        return 2

    verify_schema = _load_verify_schema()
    probe = verify_schema(REQUIRED_COLUMNS_METRICS)
    if not probe.ok:
        print(f"# preflight failed: {probe.error}", file=sys.stderr)
        return 3

    end_epoch = int(time.time())
    start_epoch = max(0, end_epoch - duration_s)

    get_metrics_since = _load_facade()
    counts = get_metrics_since(start_epoch) or {}

    metrics = build_metrics(
        counts,
        period=args.since,
        end_epoch=end_epoch,
        duration_seconds=duration_s,
    )

    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
