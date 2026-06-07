"""Pure helpers for sampled watch accuracy observations."""

from __future__ import annotations

import hashlib
from typing import Sequence

from ai_comment_core.api_scraper import TopicContent

from content_watch.eval_models import WatchEvalObservation
from content_watch.models import WatchItem
from content_watch.rules import ItemScore
from content_watch.scanner import ScanCandidate


def _content_preview(
    content: TopicContent | None, limit: int = 500
) -> tuple[str, str | None]:
    if content is None or not (content.content or "").strip():
        return "", None
    text = (content.content or "").strip()
    preview = text[:limit]
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return preview, digest


def observations_for_fetched_items(
    *,
    fetched: Sequence[WatchItem],
    candidates: Sequence[ScanCandidate],
    limit: int,
) -> tuple[WatchEvalObservation, ...]:
    if limit <= 0:
        return ()
    candidate_ids = {candidate.item.topic_id for candidate in candidates}
    observations: list[WatchEvalObservation] = []
    for item in fetched:
        if item.topic_id in candidate_ids:
            continue
        observations.append(
            WatchEvalObservation(
                source_key=item.source_key,
                topic_id=item.topic_id,
                url=item.url,
                title=item.title,
                excerpt=item.excerpt,
                stage="unmatched_sample",
                disposition="unmatched",
            )
        )
        if len(observations) >= limit:
            break
    return tuple(observations)


def observations_for_candidates(
    candidates: Sequence[ScanCandidate],
) -> tuple[WatchEvalObservation, ...]:
    observations: list[WatchEvalObservation] = []
    for candidate in candidates:
        item = candidate.item
        score = candidate.score_card
        observations.append(
            WatchEvalObservation(
                source_key=item.source_key,
                topic_id=item.topic_id,
                url=item.url,
                title=item.title,
                excerpt=item.excerpt,
                stage="first_pass_candidate",
                disposition="candidate",
                first_pass_score=score.signal_score,
                matched_rules=score.matched_rules,
                reasons=tuple(reason.matched_value for reason in score.reasons),
            )
        )
    return tuple(observations)


def observation_for_hit(
    *,
    item: WatchItem,
    score: ItemScore,
    reasons: Sequence[str],
    rule_name: str | None = None,
    rule_hash: str | None = None,
    content: TopicContent | None = None,
    semantic_status: str | None = None,
    semantic_confidence: float | None = None,
    semantic_reason: str | None = None,
    disposition: str = "hit",
) -> WatchEvalObservation:
    preview, digest = _content_preview(content)
    stage = (
        "llm_rejected"
        if disposition == "skipped" and semantic_status == "rejected"
        else "enriched_hit"
    )
    return WatchEvalObservation(
        source_key=item.source_key,
        topic_id=item.topic_id,
        url=item.url,
        title=item.title,
        excerpt=item.excerpt,
        stage=stage,
        disposition=disposition,  # type: ignore[arg-type]
        rule_name=rule_name,
        rule_hash=rule_hash,
        content_preview=preview,
        content_hash=digest,
        second_pass_score=score.total_score,
        matched_rules=score.matched_rules,
        reasons=tuple(reasons),
        semantic_status=semantic_status,
        semantic_confidence=semantic_confidence,
        semantic_reason=semantic_reason,
    )


__all__ = [
    "observation_for_hit",
    "observations_for_candidates",
    "observations_for_fetched_items",
]
