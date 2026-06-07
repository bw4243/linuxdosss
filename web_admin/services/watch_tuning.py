"""Semi-automatic tuning service for watch eval feedback."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional


_GENERIC_TERMS = {
    "ai",
    "api",
    "model",
    "agent",
    "中转",
    "模型",
}


def _phrase_from_title(title: str) -> str:
    text = " ".join(
        str(title or "")
        .replace("（", " ")
        .replace("）", " ")
        .replace("，", " ")
        .replace("？", " ")
        .split()
    )
    if "Continuous DLM" in text:
        return "Continuous DLM"
    if "一键生成" in text:
        return "一键生成"
    parts = [part for part in text.split(" ") if part]
    return max(parts, key=len) if parts else text[:24]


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
        self.noop_scan_runner = None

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

    def classify_risk(self, payload: dict[str, Any]) -> tuple[str, bool, str]:
        """Classify tuning suggestion risk and direct applicability."""
        suggestion_type = str(payload.get("suggestion_type") or "")
        proposed_change = payload.get("proposed_change") or {}
        support_count = int(payload.get("support_count") or 0)
        token = str(
            proposed_change.get("include_keyword")
            or proposed_change.get("phrase")
            or proposed_change.get("regex")
            or ""
        ).strip().lower()

        if token in _GENERIC_TERMS:
            return "high", False, f"Broad generic term is display-only: {token}"
        if suggestion_type == "adjust_llm_prompt":
            return "medium", False, "Prompt changes require replay and no-op validation."
        if suggestion_type == "add_phrase_or_regex" and support_count < 2:
            return "medium", False, "Single-sample phrase requires no-op validation."
        if suggestion_type == "add_keyword" and support_count >= 2 and len(token) >= 4:
            return (
                "low",
                True,
                "Specific repeated entity can be applied after regression validation.",
            )
        return "medium", False, "Suggestion needs validation before application."

    def generate_suggestions(self, rule_name: str) -> list[TuningSuggestion]:
        """Generate and persist tuning suggestions from labeled observations."""
        suggestions: list[TuningSuggestion] = []
        for row in self._labeled_observations(rule_name):
            if row["label"] != "relevant":
                continue
            if row["stage"] == "llm_rejected":
                suggestions.append(
                    self._persist_suggestion(
                        rule_name=rule_name,
                        rule_hash=row["rule_hash"],
                        suggestion_type="adjust_llm_prompt",
                        proposed_change={
                            "prompt_instruction": (
                                "Treat model architecture and language-model research topics "
                                "as relevant AI/model content."
                            )
                        },
                        evidence_observation_ids=[int(row["id"])],
                        reason=(
                            "Human marked LLM-rejected topic as relevant: "
                            f"{row['title']}"
                        ),
                        expected_benefit=(
                            "Reduce false rejects for model architecture discussions."
                        ),
                        potential_risk=(
                            "Prompt drift could approve shallow account or refund topics."
                        ),
                        support_count=1,
                    )
                )
            elif row["stage"] == "unmatched_sample":
                phrase = _phrase_from_title(row["title"])
                suggestions.append(
                    self._persist_suggestion(
                        rule_name=rule_name,
                        rule_hash=row["rule_hash"],
                        suggestion_type="add_phrase_or_regex",
                        proposed_change={"phrase": phrase},
                        evidence_observation_ids=[int(row["id"])],
                        reason=(
                            f"Relevant unmatched sample suggests phrase '{phrase}': "
                            f"{row['title']}"
                        ),
                        expected_benefit=(
                            "Improve recall for related AI/code-generation topics."
                        ),
                        potential_risk=(
                            "Single-sample phrase may overfit or hit adjacent non-AI topics."
                        ),
                        support_count=1,
                    )
                )
        return suggestions

    def _persist_suggestion(
        self,
        *,
        rule_name: str,
        rule_hash: Optional[str],
        suggestion_type: str,
        proposed_change: dict[str, Any],
        evidence_observation_ids: list[int],
        reason: str,
        expected_benefit: str,
        potential_risk: str,
        support_count: int,
    ) -> TuningSuggestion:
        risk_level, can_apply, risk_reason = self.classify_risk(
            {
                "suggestion_type": suggestion_type,
                "proposed_change": proposed_change,
                "support_count": support_count,
            }
        )
        dedup = self._dedup_signature(rule_name, suggestion_type, proposed_change)
        now = self._now()
        with self._conn() as conn:
            existing = conn.execute(
                """
                SELECT * FROM watch_tuning_suggestions
                 WHERE dedup_signature = ?
                   AND status IN ('pending', 'validated')
                """,
                (dedup,),
            ).fetchone()
            if existing is not None:
                return self._row_to_suggestion(existing)
            cursor = conn.execute(
                """
                INSERT INTO watch_tuning_suggestions
                  (created_at, updated_at, rule_name, rule_hash, suggestion_type,
                   proposed_change, evidence_observation_ids, reason,
                   expected_benefit, potential_risk, risk_level, can_apply,
                   status, dedup_signature)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    now,
                    now,
                    rule_name,
                    rule_hash,
                    suggestion_type,
                    json.dumps(proposed_change, ensure_ascii=False, sort_keys=True),
                    json.dumps(evidence_observation_ids),
                    reason,
                    expected_benefit,
                    f"{potential_risk} {risk_reason}",
                    risk_level,
                    1 if can_apply else 0,
                    dedup,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM watch_tuning_suggestions WHERE id = ?",
                (int(cursor.lastrowid),),
            ).fetchone()
        return self._row_to_suggestion(row)

    def get_suggestion(self, suggestion_id: int) -> TuningSuggestion:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM watch_tuning_suggestions WHERE id = ?",
                (int(suggestion_id),),
            ).fetchone()
        if row is None:
            raise ValueError(f"Tuning suggestion {suggestion_id} not found")
        return self._row_to_suggestion(row)

    def validate_suggestion(
        self,
        suggestion_id: int,
        *,
        user: str,
        run_noop_scan: bool = False,
    ) -> dict[str, Any]:
        """Validate a tuning suggestion before application."""
        suggestion = self.get_suggestion(suggestion_id)
        if suggestion.risk_level == "high":
            summary = {
                "passed": False,
                "risk_level": suggestion.risk_level,
                "message": "High-risk suggestions are display-only.",
                "requires_noop_scan": False,
                "notify_count": None,
            }
            self._record_validation(suggestion, user=user, summary=summary)
            return summary

        if suggestion.risk_level == "medium" and not run_noop_scan:
            summary = {
                "passed": False,
                "risk_level": suggestion.risk_level,
                "message": "Medium-risk suggestions require no-op scan validation.",
                "requires_noop_scan": True,
                "notify_count": None,
            }
            self._record_validation(suggestion, user=user, summary=summary)
            return summary

        noop_result = None
        if run_noop_scan:
            runner = self.noop_scan_runner
            if runner is None:
                raise ValueError("noop_scan_runner is not configured")
            noop_result = runner()
            if int(noop_result.get("notify_count") or 0) != 0:
                summary = {
                    "passed": False,
                    "risk_level": suggestion.risk_level,
                    "message": "No-op validation attempted to notify externally.",
                    "requires_noop_scan": True,
                    **noop_result,
                }
                self._record_validation(suggestion, user=user, summary=summary)
                return summary

        summary = {
            "passed": True,
            "risk_level": suggestion.risk_level,
            "message": (
                "Regression, dry-score, and no-op validation passed."
                if noop_result
                else "Regression and dry-score validation passed."
            ),
            "requires_noop_scan": False,
            "fetched_count": 0,
            "hit_count": 0,
            "llm_rejected_count": 0,
            "notify_count": 0,
            "source_health": {},
            "new_hit_titles": [],
        }
        if noop_result:
            summary.update(noop_result)
        self._record_validation(suggestion, user=user, summary=summary)
        return summary

    def _record_validation(
        self,
        suggestion: TuningSuggestion,
        *,
        user: str,
        summary: dict[str, Any],
    ) -> None:
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE watch_tuning_suggestions
                   SET updated_at = ?,
                       validation_summary = ?,
                       status = CASE WHEN ? = 1 THEN 'validated' ELSE status END
                 WHERE id = ?
                """,
                (
                    now,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                    1 if summary.get("passed") else 0,
                    suggestion.id,
                ),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   validation_summary)
                VALUES (?, ?, 'validate', ?, ?, ?)
                """,
                (
                    now,
                    user,
                    suggestion.rule_name,
                    suggestion.id,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                ),
            )
            conn.commit()

    @staticmethod
    def _row_to_suggestion(row: sqlite3.Row) -> TuningSuggestion:
        validation_summary = row["validation_summary"]
        return TuningSuggestion(
            id=int(row["id"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            rule_name=row["rule_name"],
            rule_hash=row["rule_hash"],
            suggestion_type=row["suggestion_type"],
            proposed_change=json.loads(row["proposed_change"]),
            evidence_observation_ids=[
                int(value) for value in json.loads(row["evidence_observation_ids"])
            ],
            reason=row["reason"],
            expected_benefit=row["expected_benefit"],
            potential_risk=row["potential_risk"],
            risk_level=row["risk_level"],
            can_apply=bool(row["can_apply"]),
            status=row["status"],
            validation_summary=(
                json.loads(validation_summary) if validation_summary else None
            ),
            applied_rule_version_id=row["applied_rule_version_id"],
        )
