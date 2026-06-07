"""Semi-automatic tuning service for watch eval feedback."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass(frozen=True)
class RuleQualitySummary:
    rule_name: str
    rule_hash: Optional[str]
    source_key: Optional[str]
    feedback_total: int
    relevant: int
    irrelevant: int
    approved_hits_relevant: int
    approved_hits_irrelevant: int
    approved_precision: float
    llm_false_reject_count: int
    unmatched_relevant_count: int
    irrelevant_keyword_hit_count: int
    candidate_count: int
    hit_count: int
    candidate_to_hit_rate: float
    llm_reject_rate: float


@dataclass(frozen=True)
class TuningSuggestion:
    id: int
    created_at: str
    updated_at: str
    rule_name: str
    rule_hash: Optional[str]
    suggestion_type: str
    proposed_change: dict[str, Any]
    evidence_observation_ids: list[int]
    reason: str
    expected_benefit: str
    potential_risk: str
    risk_level: str
    can_apply: bool
    status: str
    validation_summary: Optional[dict[str, Any]] = None
    applied_rule_version_id: Optional[int] = None


class WatchTuningService:
    """Feedback-driven tuning loop for sampled watch eval observations."""

    def __init__(self, db_path: str, settings_service: Any | None = None) -> None:
        self._db_path = db_path
        self._settings = settings_service

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    def _now() -> str:
        return datetime.now(tz=timezone.utc).isoformat()

    @staticmethod
    def _dedup_signature(
        rule_name: str,
        suggestion_type: str,
        proposed_change: dict[str, Any],
    ) -> str:
        payload = json.dumps(
            {
                "rule_name": rule_name,
                "suggestion_type": suggestion_type,
                "proposed_change": proposed_change,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
