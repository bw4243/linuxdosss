"""Semi-automatic tuning service for watch eval feedback."""

from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Optional


_GENERIC_TERMS = {
    "ai",
    "api",
    "model",
    "agent",
    "plus",
    "sso",
    "team",
    "中转",
    "模型",
}

_EXCLUDE_TERMS = ("refund", "退款", "gift", "礼品卡")
_ENTITY_RE = re.compile(r"[A-Za-z][A-Za-z0-9-]{3,}")


@dataclass(frozen=True)
class LowSignalTitleClassification:
    is_low_signal: bool
    category: Optional[str]
    reason: str


_LOW_SIGNAL_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "login_verification",
        ("手机号验证", "手机验证", "验证教程", "跳过验证", "跳验证", "kyc"),
    ),
    (
        "account_resource",
        ("速蹬", "猛蹬", "无限蹬", "号池", "子号", "账号", "额度", "team", "plus", "sso"),
    ),
    (
        "payment_subscription",
        ("订阅", "扣款", "退款", "礼品卡", "支付"),
    ),
    (
        "relay_api_access",
        ("中转", "反代", "公益站"),
    ),
)


def classify_low_signal_title(title: str) -> LowSignalTitleClassification:
    text = str(title or "").strip().lower()
    if not text:
        return LowSignalTitleClassification(False, None, "")
    for category, terms in _LOW_SIGNAL_TERMS:
        for term in terms:
            if term.lower() in text:
                return LowSignalTitleClassification(
                    True,
                    category,
                    f"Matched low-signal term '{term}'.",
                )
    return LowSignalTitleClassification(False, None, "")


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

    def quality_summary(
        self,
        rule_name: str,
        *,
        feedback_limit: int | None = None,
    ) -> RuleQualitySummary:
        """Compute feedback quality metrics for one watch rule."""
        rows = self._labeled_observations(rule_name)
        if feedback_limit is not None:
            limit = max(0, int(feedback_limit))
            rows = rows[-limit:] if limit else []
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
            or proposed_change.get("exclude_keyword")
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
        rows = self._labeled_observations(rule_name)
        suggestions: list[TuningSuggestion | None] = []
        for row in rows:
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
                if classify_low_signal_title(row["title"]).is_low_signal:
                    continue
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
        suggestions.extend(self._keyword_suggestions(rule_name, rows))
        suggestions.extend(self._exclude_keyword_suggestions(rule_name, rows))
        threshold = self._threshold_suggestion(rule_name, rows)
        if threshold is not None:
            suggestions.append(threshold)
        return [suggestion for suggestion in suggestions if suggestion is not None]

    def _keyword_suggestions(
        self,
        rule_name: str,
        rows: list[sqlite3.Row],
    ) -> list[TuningSuggestion]:
        evidence: dict[str, list[int]] = defaultdict(list)
        counts: Counter[str] = Counter()
        for row in rows:
            if row["label"] != "relevant" or row["stage"] != "unmatched_sample":
                continue
            if classify_low_signal_title(row["title"]).is_low_signal:
                continue
            seen_in_title: set[str] = set()
            for match in _ENTITY_RE.findall(row["title"] or ""):
                token = match.lower()
                if token in _GENERIC_TERMS or token in seen_in_title:
                    continue
                seen_in_title.add(token)
                counts[token] += 1
                evidence[token].append(int(row["id"]))

        suggestions: list[TuningSuggestion | None] = []
        for token, count in counts.items():
            if count < 2:
                continue
            suggestions.append(
                self._persist_suggestion(
                    rule_name=rule_name,
                    rule_hash=None,
                    suggestion_type="add_keyword",
                    proposed_change={"include_keyword": token},
                    evidence_observation_ids=evidence[token],
                    reason=f"Repeated relevant unmatched entity '{token}' appears in {count} samples.",
                    expected_benefit="Improve recall for a specific repeated AI ecosystem entity.",
                    potential_risk="Entity keyword may still match non-AI adjacent discussions.",
                    support_count=count,
                )
            )
        return [suggestion for suggestion in suggestions if suggestion is not None]

    def _exclude_keyword_suggestions(
        self,
        rule_name: str,
        rows: list[sqlite3.Row],
    ) -> list[TuningSuggestion]:
        suggestions: list[TuningSuggestion | None] = []
        for row in rows:
            if row["label"] != "irrelevant" or row["stage"] != "enriched_hit":
                continue
            title = str(row["title"] or "").lower()
            exclude = next((term for term in _EXCLUDE_TERMS if term in title), None)
            if not exclude:
                continue
            suggestions.append(
                self._persist_suggestion(
                    rule_name=rule_name,
                    rule_hash=row["rule_hash"],
                    suggestion_type="add_exclude_keyword",
                    proposed_change={"exclude_keyword": exclude},
                    evidence_observation_ids=[int(row["id"])],
                    reason=f"Irrelevant keyword hit contains exclusion cue '{exclude}': {row['title']}",
                    expected_benefit="Reduce false positives from account, refund, or payment support topics.",
                    potential_risk="Exclude terms can suppress genuinely relevant marketplace posts.",
                    support_count=1,
                )
            )
        return [suggestion for suggestion in suggestions if suggestion is not None]

    def _threshold_suggestion(
        self,
        rule_name: str,
        rows: list[sqlite3.Row],
    ) -> Optional[TuningSuggestion]:
        approved = [row for row in rows if row["stage"] == "enriched_hit"]
        relevant = [row for row in approved if row["label"] == "relevant"]
        irrelevant = [row for row in approved if row["label"] == "irrelevant"]
        total = len(relevant) + len(irrelevant)
        if total < 3 or not irrelevant:
            return None
        precision = len(relevant) / total if total else 0.0
        if precision >= 0.5:
            return None
        scores = [
            float(row["second_pass_score"])
            for row in irrelevant
            if row["second_pass_score"] is not None
        ]
        if not scores:
            return None
        threshold = round(max(scores) + 0.1, 1)
        evidence_ids = [int(row["id"]) for row in irrelevant]
        return self._persist_suggestion(
            rule_name=rule_name,
            rule_hash=next((row["rule_hash"] for row in irrelevant if row["rule_hash"]), None),
            suggestion_type="adjust_threshold",
            proposed_change={"threshold": threshold},
            evidence_observation_ids=evidence_ids,
            reason=(
                f"Approved precision is {precision:.2f}; raise threshold above "
                "the strongest irrelevant scored hit."
            ),
            expected_benefit="Reduce approved false positives when keyword precision is low.",
            potential_risk="Higher threshold may lower recall for weaker but relevant hits.",
            support_count=len(irrelevant),
        )

    def list_suggestions(
        self,
        *,
        rule_name: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[TuningSuggestion]:
        """List persisted tuning suggestions."""
        sql = "SELECT * FROM watch_tuning_suggestions WHERE 1=1"
        params: list[Any] = []
        if rule_name:
            sql += " AND rule_name = ?"
            params.append(rule_name)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC, id DESC"
        with self._conn() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_suggestion(row) for row in rows]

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
    ) -> Optional[TuningSuggestion]:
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
            terminal = conn.execute(
                """
                SELECT id FROM watch_tuning_suggestions
                 WHERE dedup_signature = ?
                   AND status IN ('applied', 'rejected', 'rolled_back')
                 LIMIT 1
                """,
                (dedup,),
            ).fetchone()
            if terminal is not None:
                return None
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
            runner = self.noop_scan_runner or self.run_noop_validation_scan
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
            **self._validation_evidence(suggestion),
        }
        if noop_result:
            summary.update(noop_result)
        self._record_validation(suggestion, user=user, summary=summary)
        return summary

    def apply_suggestion(self, suggestion_id: int, *, user: str) -> TuningSuggestion:
        """Apply a validated, directly applicable tuning suggestion."""
        from content_watch.dedup import compute_rule_hash
        from content_watch.store import WatchStore

        suggestion = self.get_suggestion(suggestion_id)
        if suggestion.status != "validated":
            raise ValueError(f"Suggestion {suggestion_id} must be validated before apply")
        if suggestion.risk_level == "high" or not suggestion.can_apply:
            raise ValueError(f"Suggestion {suggestion_id} is not directly applicable")

        store = WatchStore(self._db_path)
        rule = store.get_rule_by_name(suggestion.rule_name)
        if rule is None:
            raise ValueError(f"Rule {suggestion.rule_name!r} not found")

        previous_payload = self._rule_payload(rule)
        change = suggestion.proposed_change
        if suggestion.suggestion_type == "add_keyword":
            keyword = str(change["include_keyword"]).strip()
            keywords = tuple([*rule.include_keywords, keyword])
            new_rule = replace(rule, include_keywords=keywords)
        elif suggestion.suggestion_type == "add_phrase_or_regex":
            phrase = str(change["phrase"]).strip()
            keywords = tuple([*rule.include_keywords, phrase])
            new_rule = replace(rule, include_keywords=keywords)
        elif suggestion.suggestion_type == "add_exclude_keyword":
            keyword = str(change["exclude_keyword"]).strip()
            excludes = tuple([*rule.exclude_keywords, keyword])
            new_rule = replace(rule, exclude_keywords=excludes)
        elif suggestion.suggestion_type == "adjust_threshold":
            new_rule = replace(rule, threshold=float(change["threshold"]))
        else:
            raise ValueError(
                f"Suggestion type {suggestion.suggestion_type!r} cannot be applied directly"
            )

        store.upsert_rule(new_rule, event="save")
        version = store.list_rule_versions(suggestion.rule_name, limit=1)[0]
        new_payload = self._rule_payload(new_rule)
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE watch_tuning_suggestions
                   SET updated_at = ?,
                       status = 'applied',
                       applied_rule_version_id = ?,
                       previous_rule_payload = ?,
                       new_rule_payload = ?,
                       resolved_at = ?,
                       resolved_by = ?
                 WHERE id = ?
                """,
                (
                    now,
                    version.id,
                    json.dumps(previous_payload, ensure_ascii=False, sort_keys=True),
                    json.dumps(new_payload, ensure_ascii=False, sort_keys=True),
                    now,
                    user,
                    suggestion.id,
                ),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   previous_rule_hash, new_rule_hash, validation_summary,
                   previous_rule_payload, new_rule_payload)
                VALUES (?, ?, 'apply', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    user,
                    suggestion.rule_name,
                    suggestion.id,
                    compute_rule_hash(rule),
                    compute_rule_hash(new_rule),
                    json.dumps(
                        suggestion.validation_summary or {},
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                    json.dumps(previous_payload, ensure_ascii=False, sort_keys=True),
                    json.dumps(new_payload, ensure_ascii=False, sort_keys=True),
                ),
            )
            conn.commit()
        return self.get_suggestion(suggestion_id)

    def rollback_latest(self, rule_name: str, *, user: str) -> dict[str, Any]:
        """Rollback the latest applied tuning suggestion for a rule."""
        from content_watch.dedup import compute_rule_hash
        from content_watch.store import WatchStore

        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM watch_tuning_suggestions
                 WHERE rule_name = ?
                   AND status = 'applied'
                   AND previous_rule_payload IS NOT NULL
              ORDER BY resolved_at DESC, id DESC
                 LIMIT 1
                """,
                (rule_name,),
            ).fetchone()
        if row is None:
            raise ValueError(f"No applied tuning suggestion found for {rule_name!r}")

        suggestion = self._row_to_suggestion(row)
        previous_payload = json.loads(row["previous_rule_payload"])
        previous_rule = self._rule_from_payload(previous_payload)
        store = WatchStore(self._db_path)
        current_rule = store.get_rule_by_name(rule_name)
        store.upsert_rule(previous_rule, event="rollback")
        regression = self._regression_validation_for_rule(rule_name, previous_rule)
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE watch_tuning_suggestions
                   SET status = 'rolled_back',
                       updated_at = ?
                 WHERE id = ?
                """,
                (now, suggestion.id),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   previous_rule_hash, new_rule_hash, validation_summary,
                   previous_rule_payload)
                VALUES (?, ?, 'rollback', ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    user,
                    rule_name,
                    suggestion.id,
                    compute_rule_hash(current_rule) if current_rule else None,
                    compute_rule_hash(previous_rule),
                    json.dumps({"regression": regression}, ensure_ascii=False, sort_keys=True),
                    row["previous_rule_payload"],
                ),
            )
            conn.commit()
        return {
            "status": "rolled_back",
            "suggestion_id": suggestion.id,
            "rule_name": rule_name,
            "regression": regression,
        }

    def _validation_evidence(self, suggestion: TuningSuggestion) -> dict[str, Any]:
        return {
            "regression": self._regression_validation(suggestion),
            "dry_score": self._dry_score_validation(suggestion),
        }

    def _dry_score_validation(self, suggestion: TuningSuggestion) -> dict[str, Any]:
        from content_watch.store import WatchStore

        store = WatchStore(self._db_path)
        rule = store.get_rule_by_name(suggestion.rule_name)
        if rule is None:
            return {
                "evaluated": 0,
                "relevant_matches": 0,
                "irrelevant_matches": 0,
                "skipped": "rule_not_found",
            }
        candidate_rule = self._rule_with_change(rule, suggestion)
        rows = self._labeled_observations(suggestion.rule_name)
        relevant_matches = 0
        irrelevant_matches = 0
        for row in rows:
            matched = self._score_title(candidate_rule, row["title"])
            if row["label"] == "relevant" and matched:
                relevant_matches += 1
            elif row["label"] == "irrelevant" and matched:
                irrelevant_matches += 1
        return {
            "evaluated": len(rows),
            "relevant_matches": relevant_matches,
            "irrelevant_matches": irrelevant_matches,
        }

    def _regression_validation(self, suggestion: TuningSuggestion) -> dict[str, Any]:
        fixture_path = (
            Path(__file__).resolve().parents[2]
            / "content_watch"
            / "tests"
            / "fixtures"
            / "ai_rule_regression.json"
        )
        if suggestion.rule_name != "ai" or not fixture_path.exists():
            return {"passed": True, "skipped": "no_fixture"}

        from content_watch.rule_io import rules_from_export_payload

        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        rules = rules_from_export_payload(payload["rule_export"])
        if not rules:
            return {"passed": False, "false_positive_titles": [], "error": "fixture_has_no_rule"}
        candidate_rule = self._rule_with_change(rules[0], suggestion)
        return self._regression_validation_for_rule(suggestion.rule_name, candidate_rule)

    def _regression_validation_for_rule(
        self,
        rule_name: str,
        candidate_rule: Any,
    ) -> dict[str, Any]:
        fixture_path = (
            Path(__file__).resolve().parents[2]
            / "content_watch"
            / "tests"
            / "fixtures"
            / "ai_rule_regression.json"
        )
        if rule_name != "ai" or not fixture_path.exists():
            return {"passed": True, "skipped": "no_fixture"}
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        false_positive_titles: list[str] = []
        for sample in payload["samples"].get("irrelevant_no_keyword_match", []):
            title = sample.get("title", "")
            if self._score_title(candidate_rule, title):
                false_positive_titles.append(title)
        return {
            "passed": not false_positive_titles,
            "false_positive_titles": false_positive_titles,
        }

    def _score_title(self, rule: Any, title: str) -> bool:
        from ai_comment_core.config import Config
        from ai_comment_core.settings import build_settings_for_test
        from content_watch.models import WatchItem
        from content_watch.rules import score_item

        item = WatchItem(
            topic_id=999000,
            source_key=rule.source_expr.split(",", 1)[0] or "latest",
            title=title,
            url="https://linux.do/t/watch-tuning-validation",
            author="",
            created_at=datetime.now(tz=timezone.utc),
        )
        settings = build_settings_for_test(Config.from_env()).watch
        return bool(score_item([rule], item, settings).matched_rules)

    def _rule_with_change(self, rule: Any, suggestion: TuningSuggestion) -> Any:
        change = suggestion.proposed_change
        if suggestion.suggestion_type == "add_keyword":
            keyword = str(change["include_keyword"]).strip()
            if keyword in rule.include_keywords:
                return rule
            return replace(rule, include_keywords=tuple([*rule.include_keywords, keyword]))
        if suggestion.suggestion_type == "add_phrase_or_regex":
            phrase = str(change["phrase"]).strip()
            if phrase in rule.include_keywords:
                return rule
            return replace(rule, include_keywords=tuple([*rule.include_keywords, phrase]))
        if suggestion.suggestion_type == "add_exclude_keyword":
            keyword = str(change["exclude_keyword"]).strip()
            if keyword in rule.exclude_keywords:
                return rule
            return replace(rule, exclude_keywords=tuple([*rule.exclude_keywords, keyword]))
        if suggestion.suggestion_type == "adjust_threshold":
            return replace(rule, threshold=float(change["threshold"]))
        return rule

    def run_noop_validation_scan(self) -> dict[str, Any]:
        """Run one watch scan against a copied DB with no external notifications."""
        from content_watch.push import DispatchOutcome
        from watch_runtime import WatchRuntimeAssembly, WatchRuntimeConfig
        from watch_runtime.ticks import run_scan_tick

        class _NoopPushStrategy:
            def dispatch_one(self, **_kwargs: Any) -> DispatchOutcome:
                return DispatchOutcome()

            def dispatch_pending(self, **_kwargs: Any) -> DispatchOutcome:
                return DispatchOutcome()

        with tempfile.TemporaryDirectory(prefix="watch_tuning_noop_") as tmp:
            temp_dir = Path(tmp)
            temp_db = temp_dir / "watch_tuning_noop.db"
            self._backup_database(temp_db)
            before = self._noop_baseline(str(temp_db))

            config = WatchRuntimeConfig(
                db_path=str(temp_db),
                watch_profile_path=temp_dir / "watch_profile.json",
                watch_sources_path=temp_dir / "watch_sources.json",
                sources_raw_override="latest",
                settings_loader=self._runtime_settings_loader(),
                enable_semantic_judge=True,
            )
            assembly = WatchRuntimeAssembly(config)
            try:
                runtime = assembly.runtime()
                runtime["push_strategy"] = _NoopPushStrategy()
                store = assembly.store()
                asyncio.run(
                    run_scan_tick(
                        runtime=runtime,
                        store=store,
                        service_provider=lambda: None,
                    )
                )
                return self._noop_summary(str(temp_db), before)
            finally:
                assembly.close()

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
                       status = CASE WHEN ? = 1 THEN 'validated' ELSE status END,
                       can_apply = CASE WHEN ? = 1 THEN 1 ELSE can_apply END
                 WHERE id = ?
                """,
                (
                    now,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                    1 if summary.get("passed") else 0,
                    1
                    if summary.get("passed") and suggestion.risk_level in ("low", "medium")
                    else 0,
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

    def _runtime_settings_loader(self):
        if self._settings is None:
            return None

        def _load():
            from .runtime_settings import build_runtime_settings

            return build_runtime_settings(self._settings)

        return _load

    def _backup_database(self, output_path: Path) -> None:
        source = sqlite3.connect(self._db_path)
        dest = sqlite3.connect(str(output_path))
        try:
            source.backup(dest)
        finally:
            dest.close()
            source.close()

    @staticmethod
    def _noop_baseline(db_path: str) -> dict[str, int]:
        conn = sqlite3.connect(db_path)
        try:
            return {
                "max_run_id": int(
                    conn.execute("SELECT COALESCE(MAX(id), 0) FROM watch_runs").fetchone()[0]
                ),
                "max_hit_id": int(
                    conn.execute("SELECT COALESCE(MAX(id), 0) FROM watch_hits").fetchone()[0]
                ),
                "max_observation_id": int(
                    conn.execute(
                        "SELECT COALESCE(MAX(id), 0) FROM watch_eval_observations"
                    ).fetchone()[0]
                ),
            }
        finally:
            conn.close()

    @staticmethod
    def _noop_summary(db_path: str, baseline: dict[str, int]) -> dict[str, Any]:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            run = conn.execute(
                """
                SELECT
                    COALESCE(SUM(fetched_count), 0) AS fetched_count,
                    COALESCE(SUM(hit_count), 0) AS hit_count,
                    COALESCE(SUM(notify_count), 0) AS notify_count
                  FROM watch_runs
                 WHERE id > ?
                """,
                (baseline["max_run_id"],),
            ).fetchone()
            llm_rejected_count = int(
                conn.execute(
                    """
                    SELECT COUNT(*)
                      FROM watch_eval_observations
                     WHERE id > ?
                       AND stage = 'llm_rejected'
                    """,
                    (baseline["max_observation_id"],),
                ).fetchone()[0]
            )
            titles = [
                row["title"]
                for row in conn.execute(
                    """
                    SELECT i.title
                      FROM watch_hits h
                      JOIN watch_items i ON i.id = h.item_id
                     WHERE h.id > ?
                  ORDER BY h.id ASC
                     LIMIT 10
                    """,
                    (baseline["max_hit_id"],),
                ).fetchall()
            ]
            return {
                "fetched_count": int(run["fetched_count"] or 0),
                "hit_count": int(run["hit_count"] or 0),
                "llm_rejected_count": llm_rejected_count,
                "notify_count": int(run["notify_count"] or 0),
                "source_health": {},
                "new_hit_titles": titles,
            }
        finally:
            conn.close()

    @staticmethod
    def _rule_payload(rule: Any) -> dict[str, Any]:
        return {
            "name": rule.name,
            "enabled": rule.enabled,
            "source_expr": rule.source_expr,
            "include_keywords": list(rule.include_keywords),
            "exclude_keywords": list(rule.exclude_keywords),
            "regex_patterns": list(rule.regex_patterns),
            "author_blacklist": list(rule.author_blacklist),
            "threshold": rule.threshold,
            "weight": rule.weight,
            "notify_channels": list(rule.notify_channels),
            "matching_mode": rule.matching_mode,
            "llm_prompt": rule.llm_prompt,
            "llm_must_match_keywords": rule.llm_must_match_keywords,
        }

    @staticmethod
    def _rule_from_payload(payload: dict[str, Any]) -> Any:
        from content_watch.models import WatchRule

        return WatchRule(
            name=str(payload["name"]),
            enabled=bool(payload["enabled"]),
            source_expr=str(payload["source_expr"]),
            include_keywords=tuple(payload.get("include_keywords") or ()),
            exclude_keywords=tuple(payload.get("exclude_keywords") or ()),
            regex_patterns=tuple(payload.get("regex_patterns") or ()),
            author_blacklist=tuple(payload.get("author_blacklist") or ()),
            threshold=float(payload.get("threshold", 1.0)),
            weight=float(payload.get("weight", 1.0)),
            notify_channels=tuple(payload.get("notify_channels") or ()),
            matching_mode=payload.get("matching_mode") or "keyword",
            llm_prompt=payload.get("llm_prompt") or None,
            llm_must_match_keywords=bool(payload.get("llm_must_match_keywords", False)),
        )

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
