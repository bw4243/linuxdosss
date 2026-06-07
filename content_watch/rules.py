"""Watch rule engine — pure-function scoring (P1-3).

Two evaluation modes share the same code path:

- **first pass** (cheap): the dispatcher (P1-1) fetches just topic
  headers via the collector, so only ``title`` and ``author`` are
  available. Rules with body / reply matchers contribute zero this
  pass.
- **second pass** (full): once a candidate clears the threshold the
  scanner (P1-2 / P1-4) fetches body + replies via
  ``fetch_topic_content``; the same rules are re-evaluated against
  the richer payload and scores rise accordingly.

Design constraints (Plans.md §3 / §6 / §7):

- IO-free. The engine reads dataclasses, returns dataclasses. The
  scanner / dispatcher own all network and storage.
- Exclude keywords and author blacklist short-circuit to a blocked
  verdict — once a rule says "no", we don't keep adding positive
  reasons that might mislead the GUI status panel.
- First-pass scan keeps "signal only" near-misses alive so the second
  pass can enrich them with body / reply context. That lets broader
  keyword sets stay recall-friendly without turning title-only generic
  matches into guaranteed notifications.
- Scores compose by sum across matchers and by sum across rules. The
  per-rule ``weight`` multiplies the rule's contribution, so a rule
  that matters more (say, "RCE / 0day") can be tuned without
  rewriting individual matchers.
- Reasons are de-duplicated (same matcher / field / value never
  produces two rows) and sorted by contribution descending so the
  notification template can show the strongest reason first.

The :class:`Reason` and :class:`ItemScore` dataclasses are part of the
engine's public contract — the notifier (P2-3 / P2-4) reads
``reasons[*].matched_value`` to render push payloads, and the dedup
layer (P1-5) feeds ``rule_hash`` from the (sorted) reason set.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from ai_comment_core.api_scraper import TopicContent
from ai_comment_core.settings import WatchSettings

from content_watch.models import WatchItem, WatchRule

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Reason:
    """A single contribution to a rule's score.

    ``contribution`` is already weighted (rule.weight × field weight)
    so summing reasons gives the rule's total score. Stored as a
    frozen dataclass so reasons can land in tuple-of-Reason fields on
    other frozen models without copy gymnastics.
    """

    rule_name: str
    matcher: str  # "include_keyword" | "regex" | "exclude_keyword" | "author_blacklist"
    target_field: str  # "title" | "body" | "reply" | "author"
    matched_value: str
    contribution: float

    def dedup_key(self) -> Tuple[str, str, str, str]:
        """Tuple identifying a Reason for deduplication.

        Two reasons with the same (rule, matcher, field, value) are
        the same finding even if their contribution differs slightly
        across passes.
        """
        return (self.rule_name, self.matcher, self.target_field, self.matched_value)


@dataclass(frozen=True)
class RuleScore:
    """One rule's verdict on one item."""

    rule_name: str
    score: float
    matched: bool  # score >= rule.threshold and not blocked
    blocked: bool  # exclude / author-blacklist short-circuited the rule
    reasons: Tuple[Reason, ...]
    signal_score: float = 0.0


@dataclass(frozen=True)
class ItemScore:
    """Aggregate verdict across all rules on one item.

    ``matched_rules`` is the list of rule names that fired (score
    >= threshold AND not blocked). ``blocked_by`` carries the first
    rule that produced an exclude / blacklist verdict, surfaced so
    GUI / notifier code can explain "why did we suppress this".
    ``signal_score`` keeps non-blocked near-misses alive for the
    enrichment pipeline even if they did not yet clear the final
    threshold.
    """

    total_score: float
    matched_rules: Tuple[str, ...]
    reasons: Tuple[Reason, ...]
    blocked_by: Optional[str] = None
    signal_score: float = 0.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    """Case-fold for matching; keeps non-ASCII (CJK) intact.

    The forum mixes Chinese / English titles; ``str.casefold`` covers
    Unicode case mapping where ``str.lower`` would miss e.g.
    German / Greek letters.
    """
    return (text or "").casefold()


def _find_keyword(haystack_norm: str, needle: str) -> Optional[str]:
    """Return the original needle if it appears in normalized text."""
    if not needle:
        return None
    if needle.casefold() in haystack_norm:
        return needle
    return None


def _compile_pattern(pattern: str) -> Optional[re.Pattern]:
    """Best-effort regex compile; bad patterns log + return None.

    Rules can come from user input (GUI rule editor in P3-1) so we
    cannot crash on a malformed regex. The dispatcher logs the rule
    name; the engine logs the pattern.
    """
    try:
        return re.compile(pattern, re.IGNORECASE | re.MULTILINE)
    except re.error as exc:
        logger.warning("rules: skipping invalid regex %r: %s", pattern, exc)
        return None


def _field_weight(field: str, weights: WatchSettings) -> float:
    if field == "title":
        return weights.score_title_weight
    if field == "body":
        return weights.score_body_weight
    if field == "reply":
        return weights.score_reply_weight
    if field == "author":
        return weights.score_author_weight
    return 0.0


def _is_generic_keyword(keyword: str, weights: WatchSettings) -> bool:
    normalized = _normalize(keyword).strip()
    if not normalized:
        return False
    return normalized in {
        _normalize(configured).strip()
        for configured in weights.generic_keywords
        if configured and str(configured).strip()
    }

def _rule_threshold_floor(rule: WatchRule, weights: WatchSettings) -> float:
    """Heuristic floor for broad generic-keyword-only rules.

    Rules made only of low-specificity terms are useful for recall, but
    they are too noisy if a small number of title hits can satisfy the
    threshold. We keep the authored threshold untouched for precise
    phrases and only raise the floor for rules whose entire keyword set
    consists of generic terms.

    A lone generic term (for example just ``gpt``) is noisier than a
    small generic phrase set, so we require it to clear at least the
    same bar as an instant-push-worthy hit. Two or more distinct generic
    keywords still combine cheaply in short titles, so we scale the floor
    by the distinct-keyword count — effectively forcing generic-only rules
    to earn a non-generic signal (regex or non-generic keyword) before
    they can match.
    """
    floor = max(0.0, float(weights.generic_keyword_floor))
    keywords = [kw.strip() for kw in rule.include_keywords if kw and kw.strip()]
    if floor <= 0 or not keywords or rule.regex_patterns:
        return 0.0
    if all(_is_generic_keyword(keyword, weights) for keyword in keywords):
        distinct_keywords = {
            _normalize(keyword).strip()
            for keyword in keywords
            if _normalize(keyword).strip()
        }
        if len(distinct_keywords) == 1:
            return max(floor, float(weights.instant_push_score_threshold))
        # Two or more distinct generic keywords still combine cheaply in
        # short titles.  Scale the floor by the count so that purely
        # generic rules must earn a non-generic signal (regex or a
        # non-generic keyword) before they can match.
        return floor * len(distinct_keywords)
    return 0.0


def _author_candidates(
    item: WatchItem,
    content: Optional[TopicContent],
) -> Tuple[str, ...]:
    """Return normalized author identifiers for blacklist matching.

    ``WatchItem.author`` is the first-pass identity carried by the
    collector: today the API list path provides the OP ``user_id`` as a
    string, while the GUI list path may have no author at all. On the
    second pass, :class:`TopicContent` enriches this with
    ``main_author_id`` and ``main_author_username`` so the rule engine
    can match either representation without the scanner having to
    special-case collector origin.
    """
    raw: List[str] = []
    if item.author:
        raw.append(item.author)
    if content is not None:
        if content.main_author_username:
            raw.append(content.main_author_username)
        if content.main_author_id:
            raw.append(str(content.main_author_id))
    deduped: List[str] = []
    seen: set[str] = set()
    for value in raw:
        normalized = value.strip()
        if not normalized:
            continue
        folded = normalized.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        deduped.append(normalized)
    return tuple(deduped)


# ---------------------------------------------------------------------------
# Field iteration
# ---------------------------------------------------------------------------


def _iter_fields(
    item: WatchItem,
    content: Optional[TopicContent],
) -> Iterable[Tuple[str, str]]:
    """Yield (field_name, text) pairs the matchers should scan.

    First pass: only ``title`` (and excerpt if provided). Second
    pass: title + body + each reply. ``author`` is handled separately
    by the blacklist matcher and is not yielded here.
    """
    yield "title", item.title
    if item.excerpt:
        yield "title", item.excerpt
    if content is not None:
        if content.title and content.title != item.title:
            # Discourse may rewrite titles; match against both shapes.
            yield "title", content.title
        if content.content:
            yield "body", content.content
        for reply in content.replies:
            if reply.content:
                yield "reply", reply.content


# ---------------------------------------------------------------------------
# Rule evaluation
# ---------------------------------------------------------------------------


def _check_blacklist(
    rule: WatchRule,
    item: WatchItem,
    content: Optional[TopicContent],
) -> Optional[Reason]:
    """Return a Reason if the author is blacklisted, else None."""
    if not rule.author_blacklist:
        return None
    norm_candidates = {
        candidate.casefold() for candidate in _author_candidates(item, content)
    }
    for blocked in rule.author_blacklist:
        if not blocked:
            continue
        if blocked.casefold() in norm_candidates:
            return Reason(
                rule_name=rule.name,
                matcher="author_blacklist",
                target_field="author",
                matched_value=blocked,
                # Author blacklist contribution is informational; the
                # rule is short-circuited regardless of the number.
                contribution=0.0,
            )
    return None


def _check_exclude(
    rule: WatchRule,
    item: WatchItem,
    content: Optional[TopicContent],
) -> Optional[Reason]:
    """Return a Reason if any exclude keyword matches."""
    if not rule.exclude_keywords:
        return None
    for field, text in _iter_fields(item, content):
        norm = _normalize(text)
        for kw in rule.exclude_keywords:
            hit = _find_keyword(norm, kw)
            if hit is not None:
                return Reason(
                    rule_name=rule.name,
                    matcher="exclude_keyword",
                    target_field=field,
                    matched_value=hit,
                    contribution=0.0,
                )
    return None


def _gather_positive_reasons(
    rule: WatchRule,
    item: WatchItem,
    content: Optional[TopicContent],
    weights: WatchSettings,
) -> List[Reason]:
    """Run include-keyword + regex matchers; return scored reasons."""
    reasons: List[Reason] = []
    compiled_patterns = [
        pattern
        for pattern in (_compile_pattern(p) for p in rule.regex_patterns)
        if pattern is not None
    ]

    for field, text in _iter_fields(item, content):
        if not text:
            continue
        norm = _normalize(text)
        weight = _field_weight(field, weights) * rule.weight

        for kw in rule.include_keywords:
            hit = _find_keyword(norm, kw)
            if hit is not None:
                reasons.append(
                    Reason(
                        rule_name=rule.name,
                        matcher="include_keyword",
                        target_field=field,
                        matched_value=hit,
                        contribution=weight,
                    )
                )

        for pattern in compiled_patterns:
            match = pattern.search(text)
            if match is not None:
                reasons.append(
                    Reason(
                        rule_name=rule.name,
                        matcher="regex",
                        target_field=field,
                        matched_value=match.group(0),
                        contribution=weight,
                    )
                )

    return reasons


def evaluate_rule(
    rule: WatchRule,
    item: WatchItem,
    weights: WatchSettings,
    content: Optional[TopicContent] = None,
) -> RuleScore:
    """Score one rule against one item.

    A disabled rule short-circuits to a non-matched, zero-score
    verdict; the dispatcher should still receive ``RuleScore`` so the
    audit log knows the rule was considered.
    """
    if not rule.enabled:
        return RuleScore(
            rule_name=rule.name,
            score=0.0,
            matched=False,
            blocked=False,
            reasons=(),
            signal_score=0.0,
        )

    blacklist_hit = _check_blacklist(rule, item, content)
    if blacklist_hit is not None:
        return RuleScore(
            rule_name=rule.name,
            score=0.0,
            matched=False,
            blocked=True,
            reasons=(blacklist_hit,),
            signal_score=0.0,
        )

    exclude_hit = _check_exclude(rule, item, content)
    if exclude_hit is not None:
        return RuleScore(
            rule_name=rule.name,
            score=0.0,
            matched=False,
            blocked=True,
            reasons=(exclude_hit,),
            signal_score=0.0,
        )

    raw_reasons = _gather_positive_reasons(rule, item, content, weights)
    deduped = _dedup_reasons(raw_reasons)
    score = sum(reason.contribution for reason in deduped)
    effective_threshold = max(rule.threshold, _rule_threshold_floor(rule, weights))
    has_positive_signal = bool(deduped) and score > 0
    return RuleScore(
        rule_name=rule.name,
        score=score,
        matched=has_positive_signal and score >= effective_threshold,
        blocked=False,
        reasons=tuple(deduped),
        signal_score=score if has_positive_signal else 0.0,
    )


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def _dedup_reasons(reasons: Sequence[Reason]) -> List[Reason]:
    """Drop duplicates (keeping highest contribution) and sort desc."""
    by_key: dict = {}
    for reason in reasons:
        key = reason.dedup_key()
        if key not in by_key or reason.contribution > by_key[key].contribution:
            by_key[key] = reason
    return sorted(by_key.values(), key=lambda r: r.contribution, reverse=True)


def score_item(
    rules: Sequence[WatchRule],
    item: WatchItem,
    weights: WatchSettings,
    content: Optional[TopicContent] = None,
) -> ItemScore:
    """Run every rule against ``item`` and aggregate the verdict.

    The first rule that blocks (exclude / author blacklist) flags the
    whole item as ``blocked_by`` — we still evaluate the rest of the
    rules so reasons across them surface in the audit log, but
    ``matched_rules`` will be empty and the dispatcher should skip
    the item.
    """
    matched: List[str] = []
    all_reasons: List[Reason] = []
    blocked_by: Optional[str] = None
    total = 0.0
    signal_total = 0.0

    for rule in rules:
        verdict = evaluate_rule(rule, item, weights, content=content)
        all_reasons.extend(verdict.reasons)
        if verdict.signal_score > 0:
            signal_total += verdict.signal_score
        if verdict.blocked and blocked_by is None:
            blocked_by = rule.name
        if verdict.matched:
            matched.append(rule.name)
            total += verdict.score

    deduped = _dedup_reasons(all_reasons)
    if blocked_by is not None:
        # Suppress positive matched_rules / total when blocked; reasons
        # remain so the audit log can explain the suppression.
        return ItemScore(
            total_score=0.0,
            matched_rules=(),
            reasons=tuple(deduped),
            blocked_by=blocked_by,
            signal_score=0.0,
        )

    return ItemScore(
        total_score=total,
        matched_rules=tuple(matched),
        reasons=tuple(deduped),
        blocked_by=None,
        signal_score=signal_total,
    )


__all__ = [
    "Reason",
    "RuleScore",
    "ItemScore",
    "evaluate_rule",
    "score_item",
]
