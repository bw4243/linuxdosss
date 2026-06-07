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

    def quality_summary(self, rule_name: str) -> RuleQualitySummary:
        """Compute feedback quality metrics for one watch rule."""
        rows = self._labeled_observations(rule_name)
        if not rows:
            return RuleQualitySummary(
                rule_name=rule_name,
                rule_hash=None,
                source_key=None,
                feedback_total=0,
                relevant=0,
                irrelevant=0,
                approved_hits_relevant=0,
                approved_hits_irrelevant=0,
                approved_precision=0.0,
                llm_false_reject_count=0,
                unmatched_relevant_count=0,
                irrelevant_keyword_hit_count=0,
                candidate_count=0,
                hit_count=0,
                candidate_to_hit_rate=0.0,
                llm_reject_rate=0.0,
            )

        feedback_total = len(rows)
        relevant = sum(1 for row in rows if row["label"] == "relevant")
        irrelevant = sum(1 for row in rows if row["label"] == "irrelevant")
        approved_hits = [row for row in rows if row["stage"] == "enriched_hit"]
        approved_hits_relevant = sum(
            1 for row in approved_hits if row["label"] == "relevant"
        )
        approved_hits_irrelevant = sum(
            1 for row in approved_hits if row["label"] == "irrelevant"
        )
        approved_total = approved_hits_relevant + approved_hits_irrelevant
        candidate_rows = [
            row
            for row in rows
            if row["stage"] in ("first_pass_candidate", "enriched_hit", "llm_rejected")
        ]
        hit_count = len(approved_hits)
        candidate_count = len(candidate_rows)
        llm_rejected_count = sum(1 for row in rows if row["stage"] == "llm_rejected")

        return RuleQualitySummary(
            rule_name=rule_name,
            rule_hash=next((row["rule_hash"] for row in rows if row["rule_hash"]), None),
            source_key=next((row["source_key"] for row in rows if row["source_key"]), None),
            feedback_total=feedback_total,
            relevant=relevant,
            irrelevant=irrelevant,
            approved_hits_relevant=approved_hits_relevant,
            approved_hits_irrelevant=approved_hits_irrelevant,
            approved_precision=(
                approved_hits_relevant / approved_total if approved_total else 0.0
            ),
            llm_false_reject_count=sum(
                1
                for row in rows
                if row["stage"] == "llm_rejected" and row["label"] == "relevant"
            ),
            unmatched_relevant_count=sum(
                1
                for row in rows
                if row["stage"] == "unmatched_sample" and row["label"] == "relevant"
            ),
            irrelevant_keyword_hit_count=approved_hits_irrelevant,
            candidate_count=candidate_count,
            hit_count=hit_count,
            candidate_to_hit_rate=hit_count / candidate_count if candidate_count else 0.0,
            llm_reject_rate=(
                llm_rejected_count / candidate_count if candidate_count else 0.0
            ),
        )

    def _labeled_observations(self, rule_name: str) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                """
                SELECT
                    o.id,
                    o.source_key,
                    o.topic_id,
                    o.title,
                    o.stage,
                    o.disposition,
                    o.rule_name,
                    o.rule_hash,
                    o.first_pass_score,
                    o.second_pass_score,
                    f.label,
                    f.note
                  FROM watch_eval_observations o
                  JOIN watch_eval_feedback f ON f.observation_id = o.id
                 WHERE COALESCE(o.rule_name, ?) = ?
                    OR o.stage = 'unmatched_sample'
              ORDER BY o.created_at ASC, o.id ASC
                """,
                (rule_name, rule_name),
            ).fetchall()
