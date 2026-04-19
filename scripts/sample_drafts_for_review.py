#!/usr/bin/env python3
"""Export N dry-run drafts as Markdown for D1b manual evaluation.

Goes through ``LinuxDo.linuxdo.ai_reply_storage`` facade only — do not
reach into ``storage.py``'s module-level helpers. D0e established that
invariant; D1a (this script) inherits it.

Usage::

    python3 scripts/sample_drafts_for_review.py --limit 20 > samples.md
    python3 scripts/sample_drafts_for_review.py --limit 20 --since 7d
    python3 scripts/sample_drafts_for_review.py --limit 20 --seed 42

Labeling convention (matches docs/try-run.md and D1b DoD):

* ``A 套话感``: 1 = 非常自然 … 5 = 一眼 AI
* ``B 相关性``: 1 = 完全跑题 … 5 = 切题
* ``C 风险``: 低 / 中 / 高
* "自然" = A ≤ 2 ∧ B ≥ 4 ∧ C = 低
* Pass threshold: ≥18/20 "自然" → unlock live publish
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
LINUXDO_ROOT = REPO_ROOT / "LinuxDo"

# Columns D1b draft export relies on. Metrics-only columns (status/at)
# are NOT required here — this script only reads decision-axis rows.
REQUIRED_COLUMNS_DRAFTS = (
    "ai_reply_decision",
    "ai_reply_decided_at",
    "ai_reply_draft",
)

DraftRow = Tuple[int, Optional[int], str, str, Optional[int]]

_MD_HEADER = (
    "| post_id | topic_id | drafted_at | title | draft "
    "| A_套话(1-5) | B_相关(1-5) | C_风险(低/中/高) | D_备注 |"
)
_MD_SEP = "|---|---|---|---|---|---|---|---|---|"
_EMPTY_ROW = (
    "| _no drafts found — run dry_run longer or relax selector_ "
    "|  |  |  |  |  |  |  |  |"
)


def _md_cell(text: Optional[str], max_len: int) -> str:
    """Escape and truncate a cell value for a Markdown table."""
    if text is None:
        return ""
    t = str(text)
    if len(t) > max_len:
        t = t[: max_len - 1] + "…"
    return t.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").replace("\r", "")


def _fmt_epoch(epoch: Optional[int]) -> str:
    if epoch is None:
        return ""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(epoch)))
    except (ValueError, OverflowError, OSError):
        return str(epoch)


def format_drafts_markdown(rows: Sequence[DraftRow]) -> str:
    """Pure formatter — render draft rows as a Markdown table.

    Empty input returns the header + a single placeholder row so D1b
    reviewers see a consistent shape even before drafts accumulate.
    """
    lines: List[str] = [_MD_HEADER, _MD_SEP]
    if not rows:
        lines.append(_EMPTY_ROW)
        return "\n".join(lines)
    for row in rows:
        post_id, topic_id, title, draft, decided_at = row
        lines.append(
            "| {pid} | {tid} | {when} | {title} | {draft} "
            "|  |  |  |  |".format(
                pid=post_id,
                tid=topic_id if topic_id is not None else "",
                when=_fmt_epoch(decided_at),
                title=_md_cell(title, 60),
                draft=_md_cell(draft, 120),
            )
        )
    return "\n".join(lines)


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


def _filter_since(
    rows: Sequence[DraftRow], since_epoch: Optional[int]
) -> List[DraftRow]:
    if since_epoch is None:
        return list(rows)
    return [r for r in rows if r[4] is not None and int(r[4]) >= since_epoch]


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Export dry-run drafts as Markdown for D1b review",
    )
    p.add_argument("--limit", type=int, default=20, help="max rows to output")
    p.add_argument(
        "--since",
        default=None,
        help="duration window, e.g. '7d' / '24h' / '30m'; default = no filter",
    )
    p.add_argument(
        "--seed",
        type=int,
        default=None,
        help="if set, shuffle rows deterministically before taking --limit",
    )
    p.add_argument(
        "--allow-partial",
        action="store_true",
        default=False,
        help=(
            "export all available drafts even when fewer than --limit exist. "
            "NOT valid for D1b evaluation — the default refuses to produce "
            "a partial sample so 6/11/17-row exports can't masquerade as "
            "D1b completion."
        ),
    )
    return p.parse_args(argv)


def _load_facade():
    """Add LinuxDo/ to sys.path and import the facade (lazy, for testability)."""
    sys.path.insert(0, str(LINUXDO_ROOT))
    from linuxdo.ai_reply_storage import list_drafts  # type: ignore[import-not-found]

    return list_drafts


def _load_verify_schema():
    """Hook for D1x-a preflight — separate from ``_load_facade`` so smoke
    tests can stub each side independently."""
    sys.path.insert(0, str(LINUXDO_ROOT))
    from linuxdo.ai_reply_storage import verify_schema  # type: ignore[import-not-found]

    return verify_schema


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if args.limit <= 0:
        print("# --limit must be positive", file=sys.stderr)
        return 2

    since_seconds: Optional[int] = None
    if args.since is not None:
        try:
            since_seconds = parse_since(args.since)
        except ValueError as exc:
            print(f"# bad --since: {exc}", file=sys.stderr)
            return 2

    verify_schema = _load_verify_schema()
    probe = verify_schema(REQUIRED_COLUMNS_DRAFTS)
    if not probe.ok:
        print(f"# preflight failed: {probe.error}", file=sys.stderr)
        return 3

    list_drafts = _load_facade()

    # Over-fetch so the --since filter has room to drop stale rows before
    # we sub-sample to --limit. D1 scale (<100 drafts/week) fits easily.
    fetch_limit = max(args.limit * 10, 200) if since_seconds is not None else args.limit
    rows: List[DraftRow] = list(list_drafts(limit=fetch_limit))

    if since_seconds is not None:
        cutoff = int(time.time()) - since_seconds
        rows = _filter_since(rows, cutoff)

    available = len(rows)

    # D1x-b sample quantity guard — refuse to produce a partial sample by
    # default. A 6/11/17-row export being treated as "D1b done" was the
    # original D1x-b motivation; --allow-partial is an explicit escape
    # hatch for exploration / debugging only.
    if available < args.limit and not args.allow_partial:
        print(
            f"# sample guard: only {available} draft(s) available "
            f"(need --limit={args.limit}). "
            "Run the dry-run longer, relax --since, or pass --allow-partial "
            "to export what exists (NOT valid for D1b).",
            file=sys.stderr,
        )
        return 4

    if args.seed is not None:
        random.Random(args.seed).shuffle(rows)

    rows = rows[: args.limit]

    print(format_drafts_markdown(rows))
    print(
        f"<!-- exported {len(rows)} draft(s); "
        f"limit={args.limit} seed={args.seed} since={args.since} "
        f"allow_partial={args.allow_partial} -->"
    )
    if args.allow_partial and available < args.limit:
        print(
            f"# WARNING: exported {available}/{args.limit} draft(s) with "
            "--allow-partial; NOT valid for D1b evaluation (need full sample).",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
