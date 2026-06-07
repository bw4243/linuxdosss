"""Evaluation observation models for watch accuracy measurement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

EvalStage = Literal[
    "fetched",
    "first_pass_candidate",
    "unmatched_sample",
    "enriched_hit",
    "llm_rejected",
    "content_unavailable",
]
EvalDisposition = Literal[
    "unmatched",
    "candidate",
    "hit",
    "notified",
    "skipped",
    "suppressed",
]
EvalFeedbackLabel = Literal["relevant", "irrelevant"]

_VALID_STAGES = {
    "fetched",
    "first_pass_candidate",
    "unmatched_sample",
    "enriched_hit",
    "llm_rejected",
    "content_unavailable",
}
_VALID_DISPOSITIONS = {
    "unmatched",
    "candidate",
    "hit",
    "notified",
    "skipped",
    "suppressed",
}
_VALID_FEEDBACK = {"relevant", "irrelevant"}


@dataclass(frozen=True)
class WatchEvalObservation:
    source_key: str
    topic_id: int
    url: str
    title: str
    stage: EvalStage
    disposition: EvalDisposition
    rule_name: Optional[str] = None
    rule_hash: Optional[str] = None
    excerpt: str = ""
    content_preview: str = ""
    content_hash: Optional[str] = None
    first_pass_score: Optional[float] = None
    second_pass_score: Optional[float] = None
    matched_rules: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    semantic_status: Optional[str] = None
    semantic_confidence: Optional[float] = None
    semantic_reason: Optional[str] = None

    def __post_init__(self) -> None:
        if not str(self.source_key).strip():
            raise ValueError("WatchEvalObservation.source_key must be non-empty")
        if not isinstance(self.topic_id, int) or self.topic_id < 0:
            raise ValueError("WatchEvalObservation.topic_id must be a non-negative int")
        if not str(self.url).strip():
            raise ValueError("WatchEvalObservation.url must be non-empty")
        if not str(self.title).strip():
            raise ValueError("WatchEvalObservation.title must be non-empty")
        if self.stage not in _VALID_STAGES:
            raise ValueError(f"invalid eval stage: {self.stage!r}")
        if self.disposition not in _VALID_DISPOSITIONS:
            raise ValueError(f"invalid eval disposition: {self.disposition!r}")
        if not isinstance(self.matched_rules, tuple):
            raise ValueError("WatchEvalObservation.matched_rules must be a tuple")
        if not isinstance(self.reasons, tuple):
            raise ValueError("WatchEvalObservation.reasons must be a tuple")


def validate_feedback_label(label: str) -> EvalFeedbackLabel:
    value = str(label or "").strip().lower()
    if value not in _VALID_FEEDBACK:
        raise ValueError("label must be 'relevant' or 'irrelevant'")
    return value  # type: ignore[return-value]


__all__ = [
    "EvalDisposition",
    "EvalFeedbackLabel",
    "EvalStage",
    "WatchEvalObservation",
    "validate_feedback_label",
]
