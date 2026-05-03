"""Hit explanation rendering (P1-6).

The rule engine (P1-3) already produces a :class:`Reason` list that
is sorted by contribution descending and deduplicated by
``(rule, matcher, field, value)``. This module is the thin surface
layer the GUI status panel (P3-3) and notifier (P2-3 / P2-4) call
to turn those reasons into something human-readable.

Why a separate module?

- Keeps :mod:`content_watch.rules` IO- and presentation-free; the
  rule engine has no opinions about how a hit is shown.
- Centralises the formatting contract so the log line, the GUI
  "why was this matched?" tooltip, and the push body all agree on
  ordering and de-duplication.
- Lets the notifier (P2-4) cap the number of reasons surfaced
  without each notifier re-implementing the slice.

The DoD pins one test for "顺序与去重" — order is preserved from the
rule engine's contribution-descending sort; dedup is preserved across
the (matcher, field, value) tuple. We add a few more tests to lock
the contract for downstream consumers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason

# Default cap for the notifier path. The GUI panel will pass its own
# (larger) cap; the push body needs to stay short.
DEFAULT_REASON_LIMIT: int = 5


@dataclass(frozen=True)
class ExplainedReason:
    """A single Reason rendered into a presentation-friendly shape.

    ``label`` is what the GUI puts in the list; ``description`` is
    the longer one-line explanation suited to a notification body.
    Both are deterministic from the same Reason input — no
    locale-dependent timestamps or random IDs.
    """

    rule_name: str
    matcher: str
    target_field: str
    matched_value: str
    contribution: float
    label: str
    description: str

    @classmethod
    def from_reason(cls, reason: Reason) -> "ExplainedReason":
        return cls(
            rule_name=reason.rule_name,
            matcher=reason.matcher,
            target_field=reason.target_field,
            matched_value=reason.matched_value,
            contribution=reason.contribution,
            label=_format_label(reason),
            description=_format_description(reason),
        )


def _format_label(reason: Reason) -> str:
    """Compact GUI-row label.

    Example: ``[vps] include_keyword/title="vps"``.
    """
    return (
        f"[{reason.rule_name}] {reason.matcher}/"
        f"{reason.target_field}=\"{reason.matched_value}\""
    )


def _format_description(reason: Reason) -> str:
    """One-line description for notification bodies / log lines.

    The description leads with the rule name so push channels with
    their own truncation (wecom, email subject) keep the most
    actionable bit. Contribution rendered with 2 decimals — finer
    than that is noise for the user.
    """
    matcher_label = {
        "include_keyword": "keyword match",
        "regex": "regex match",
        "exclude_keyword": "excluded by keyword",
        "author_blacklist": "blocked author",
    }.get(reason.matcher, reason.matcher)
    return (
        f"{reason.rule_name}: {matcher_label} on {reason.target_field} "
        f"‘{reason.matched_value}’ (+{reason.contribution:.2f})"
    )


def explain_score(
    score: ItemScore,
    *,
    limit: Optional[int] = None,
) -> Tuple[ExplainedReason, ...]:
    """Render an :class:`ItemScore`'s reasons into display rows.

    The reasons are read in the order the rule engine emitted them
    (contribution descending; ties broken by insertion order). We
    apply ``limit`` *after* sorting / dedup so the top reasons
    survive truncation. ``None`` keeps all reasons; ``0`` returns
    an empty tuple — the latter is occasionally useful when the
    caller only wants the matched_rules summary.
    """
    return _render_reasons(score.reasons, limit=limit)


def explain_hit(
    item: WatchItem,
    score: ItemScore,
    *,
    limit: Optional[int] = None,
) -> Tuple[ExplainedReason, ...]:
    """Convenience: identical to :func:`explain_score`.

    Kept as a separate name so call sites that hold both the
    :class:`WatchItem` and the score read fluently. The item is not
    actually needed for rendering today, but the symmetry mirrors
    notifier signatures (``send(item, reasons)``) and lets us add
    item-aware formatting (e.g. truncating long titles in push
    bodies) later without changing the call site.
    """
    return explain_score(score, limit=limit)


def reason_lines(
    score: ItemScore,
    *,
    limit: Optional[int] = None,
) -> List[str]:
    """Render reasons as plain log / notification lines.

    Mirrors the structure of :func:`explain_score` but returns just
    the ``description`` field — handy for ``logger.info(", ".join(
    reason_lines(score)))`` paths.
    """
    return [r.description for r in explain_score(score, limit=limit)]


def reason_summary(
    score: ItemScore,
    *,
    separator: str = "; ",
    limit: Optional[int] = DEFAULT_REASON_LIMIT,
) -> str:
    """One-liner suited to a notification subject / status bar."""
    lines = reason_lines(score, limit=limit)
    return separator.join(lines)


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _render_reasons(
    reasons: Sequence[Reason],
    *,
    limit: Optional[int],
) -> Tuple[ExplainedReason, ...]:
    # Defensive re-dedup + re-sort: the rule engine guarantees both,
    # but if a future caller stitches reasons from multiple ItemScores
    # the contract should hold here too.
    deduped: List[Reason] = []
    seen: set = set()
    for reason in reasons:
        key = reason.dedup_key()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(reason)
    deduped.sort(key=lambda r: r.contribution, reverse=True)
    if limit is not None:
        deduped = deduped[: max(0, limit)]
    return tuple(ExplainedReason.from_reason(r) for r in deduped)


__all__ = [
    "DEFAULT_REASON_LIMIT",
    "ExplainedReason",
    "explain_hit",
    "explain_score",
    "reason_lines",
    "reason_summary",
]
