"""A/B Testing service for watch rules."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class VariantMetrics:
    exposures: int = 0
    hits: int = 0
    feedback_good: int = 0
    feedback_bad: int = 0
    feedback_skip: int = 0
    precision: float = 0.0
    hit_rate: float = 0.0


@dataclass
class ExperimentMetrics:
    variant_a: VariantMetrics
    variant_b: VariantMetrics
    sample_size_sufficient: bool = False


@dataclass
class ExperimentRecord:
    id: int
    name: str
    rule_name: str
    variant_a_payload: str
    variant_b_payload: str
    traffic_split: float
    status: str
    created_at: str
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    winner: Optional[str] = None
    adopted_rule_name: Optional[str] = None
    notes: Optional[str] = None


def parse_variant_payload(
    payload_json: str,
    rule_name: str,
    live_rule: "Any | None" = None,
) -> "Any":
    """Parse a variant payload JSON into a WatchRule, inheriting stable fields from live_rule.

    Shared between ExperimentService.adopt() and watch_runtime _build_experiment_plan()
    to ensure identical parsing semantics.

    - Forces name = rule_name (never trusts payload).
    - Converts list fields to tuples.
    - Inherits enabled/source_expr/notify_channels from live_rule when missing.
    """
    from content_watch.models import WatchRule

    data = json.loads(payload_json)
    # Ensure tuple fields
    for field in ("include_keywords", "exclude_keywords", "regex_patterns",
                  "author_blacklist", "notify_channels"):
        if field in data and isinstance(data[field], list):
            data[field] = tuple(data[field])
    # Force rule identity
    data["name"] = rule_name
    # Inherit stable fields from live rule when missing
    if live_rule is not None:
        data.setdefault("enabled", live_rule.enabled)
        data.setdefault("source_expr", live_rule.source_expr)
        data.setdefault("notify_channels", live_rule.notify_channels)
    return WatchRule(**data)


@dataclass
class ExperimentSummary:
    id: int
    name: str
    rule_name: str
    status: str
    traffic_split: float
    started_at: Optional[str]
    ended_at: Optional[str]
    winner: Optional[str]
    notes: Optional[str]
    variant_a: VariantMetrics
    variant_b: VariantMetrics
    sample_size_sufficient: bool
    leading_variant: Optional[str]
    lead_reason: str
    precision_delta: float
    hit_rate_delta: float
    warnings: List[str]


@dataclass
class AdoptPreview:
    summary: ExperimentSummary
    selected_variant: str
    selected_payload_parsed: dict
    live_rule_name: str
    fields_that_will_change: dict
    warnings: List[str]


class ExperimentService:
    """Service layer for A/B testing experiments on watch rules."""

    def __init__(self, db_path: str, settings_service: Any) -> None:
        self._db_path = db_path
        self._settings = settings_service

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _get_setting(self, key: str) -> Any:
        return self._settings.get(key)

    @staticmethod
    def pick_variant(
        exp_id: int,
        traffic_split: float,
        topic_id: int,
        source_key: str,
        *,
        seed: int = 0,
    ) -> str:
        """Deterministic variant assignment using blake2s hash."""
        data = f"{exp_id}:{topic_id}:{source_key}:{seed}".encode()
        digest = hashlib.blake2s(data, digest_size=4).digest()
        value = int.from_bytes(digest, "big") % 10000
        return "a" if value < int(traffic_split * 10000) else "b"

    def create(
        self,
        name: str,
        rule_name: str,
        variant_a_payload: str,
        variant_b_payload: str,
        traffic_split: float = 0.5,
        notes: Optional[str] = None,
    ) -> ExperimentRecord:
        now = datetime.now(tz=timezone.utc).isoformat()
        conn = self._conn()
        try:
            cur = conn.execute(
                """INSERT INTO web_admin_experiments
                   (name, rule_name, variant_a_payload, variant_b_payload,
                    traffic_split, status, created_at, notes)
                   VALUES (?, ?, ?, ?, ?, 'draft', ?, ?)""",
                (name, rule_name, variant_a_payload, variant_b_payload,
                 traffic_split, now, notes),
            )
            conn.commit()
            return ExperimentRecord(
                id=cur.lastrowid,
                name=name,
                rule_name=rule_name,
                variant_a_payload=variant_a_payload,
                variant_b_payload=variant_b_payload,
                traffic_split=traffic_split,
                status="draft",
                created_at=now,
                notes=notes,
            )
        finally:
            conn.close()

    def start(self, exp_id: int) -> ExperimentRecord:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT status, rule_name FROM web_admin_experiments WHERE id = ?",
                (exp_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Experiment {exp_id} not found")
            if row[0] != "draft":
                raise ValueError(f"Can only start draft experiments, current status: {row[0]}")
            rule_name = row[1]
            max_per_rule = int(self._get_setting("WATCH_EXPERIMENTS_MAX_PER_RULE"))
            running_count = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments WHERE rule_name = ? AND status = 'running'",
                (rule_name,),
            ).fetchone()[0]
            if running_count >= max_per_rule:
                raise ValueError(f"Max running experiments ({max_per_rule}) reached for rule '{rule_name}'")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                "UPDATE web_admin_experiments SET status = 'running', started_at = ? WHERE id = ?",
                (now, exp_id),
            )
            conn.commit()
            return self.get(exp_id)
        finally:
            conn.close()

    def stop(self, exp_id: int) -> ExperimentRecord:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT status FROM web_admin_experiments WHERE id = ?",
                (exp_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Experiment {exp_id} not found")
            if row[0] != "running":
                raise ValueError(f"Can only stop running experiments, current status: {row[0]}")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                "UPDATE web_admin_experiments SET status = 'stopped', ended_at = ? WHERE id = ?",
                (now, exp_id),
            )
            conn.commit()
            return self.get(exp_id)
        finally:
            conn.close()

    def adopt(self, exp_id: int, variant: str, user: str) -> ExperimentRecord:
        if variant not in ("a", "b"):
            raise ValueError(f"variant must be 'a' or 'b', got {variant!r}")
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT status, variant_a_payload, variant_b_payload, rule_name FROM web_admin_experiments WHERE id = ?",
                (exp_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Experiment {exp_id} not found")
            if row[0] not in ("running", "stopped"):
                raise ValueError(f"Can only adopt running/stopped experiments, current: {row[0]}")
            payload = row[1] if variant == "a" else row[2]
            rule_name = row[3]
            # Fetch live rule for stable field inheritance
            from content_watch.store import WatchStore
            store = WatchStore(self._db_path, ensure_schema=False)
            live_rule = store.get_rule_by_name(rule_name)
            rule = parse_variant_payload(payload, rule_name, live_rule=live_rule)
            store.upsert_rule(rule, event="save")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                """UPDATE web_admin_experiments
                   SET status = ?, winner = ?, ended_at = ?, adopted_rule_name = ?
                   WHERE id = ?""",
                (f"adopted_{variant}", variant, now, rule_name, exp_id),
            )
            conn.commit()
            return self.get(exp_id)
        finally:
            conn.close()

    def discard(self, exp_id: int, user: str) -> ExperimentRecord:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT status FROM web_admin_experiments WHERE id = ?",
                (exp_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Experiment {exp_id} not found")
            if row[0] not in ("running", "stopped", "draft"):
                raise ValueError(f"Cannot discard experiment with status: {row[0]}")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                "UPDATE web_admin_experiments SET status = 'discarded', ended_at = ? WHERE id = ?",
                (now, exp_id),
            )
            conn.commit()
            return self.get(exp_id)
        finally:
            conn.close()

    def list(
        self,
        status: Optional[str] = None,
        rule_name: Optional[str] = None,
        limit: int = 100,
    ) -> List[ExperimentRecord]:
        conn = self._conn()
        try:
            sql = "SELECT * FROM web_admin_experiments WHERE 1=1"
            params: list = []
            if status:
                sql += " AND status = ?"
                params.append(status)
            if rule_name:
                sql += " AND rule_name = ?"
                params.append(rule_name)
            sql += " ORDER BY id DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_record(r) for r in rows]
        finally:
            conn.close()

    def get(self, exp_id: int) -> ExperimentRecord:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM web_admin_experiments WHERE id = ?",
                (exp_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Experiment {exp_id} not found")
            return self._row_to_record(row)
        finally:
            conn.close()

    def metrics(self, exp_id: int) -> ExperimentMetrics:
        min_hits = int(self._get_setting("WATCH_EXPERIMENTS_MIN_HITS"))
        conn = self._conn()
        try:
            va = self._variant_metrics(conn, exp_id, "a")
            vb = self._variant_metrics(conn, exp_id, "b")
            sufficient = va.hits >= min_hits and vb.hits >= min_hits
            return ExperimentMetrics(
                variant_a=va,
                variant_b=vb,
                sample_size_sufficient=sufficient,
            )
        finally:
            conn.close()

    def summary(self, exp_id: int) -> ExperimentSummary:
        rec = self.get(exp_id)
        m = self.metrics(exp_id)
        return self._build_summary(rec, m)

    def list_summaries(
        self,
        status: Optional[str] = None,
        rule_name: Optional[str] = None,
        limit: int = 100,
    ) -> List[ExperimentSummary]:
        records = self.list(status=status, rule_name=rule_name, limit=limit)
        results: List[ExperimentSummary] = []
        for rec in records:
            try:
                m = self.metrics(rec.id)
                results.append(self._build_summary(rec, m))
            except Exception:
                # If metrics fail for one experiment, include with warnings
                empty = VariantMetrics()
                results.append(self._build_summary(
                    rec,
                    ExperimentMetrics(variant_a=empty, variant_b=empty, sample_size_sufficient=False),
                    extra_warnings=["metrics_unavailable"],
                ))
        # Sort: running > draft > stopped > adopted/discarded; within same: newest first
        status_order = {"running": 0, "draft": 1, "stopped": 2}
        results.sort(key=lambda s: (status_order.get(s.status, 3), -s.id))
        return results

    def adopt_preview(self, exp_id: int, variant: str) -> AdoptPreview:
        if variant not in ("a", "b"):
            raise ValueError(f"variant must be 'a' or 'b', got {variant!r}")
        rec = self.get(exp_id)
        s = self.summary(exp_id)
        payload = rec.variant_a_payload if variant == "a" else rec.variant_b_payload
        parsed = json.loads(payload)

        from content_watch.store import WatchStore
        store = WatchStore(self._db_path, ensure_schema=False)
        live_rule = store.get_rule_by_name(rec.rule_name)

        changeable = (
            "include_keywords", "exclude_keywords", "regex_patterns",
            "author_blacklist", "threshold", "weight", "notify_channels", "matching_mode",
        )
        changes: dict = {}
        for field in changeable:
            new_val = parsed.get(field)
            if new_val is not None:
                old_val = getattr(live_rule, field, None) if live_rule else None
                if isinstance(old_val, tuple):
                    old_val = list(old_val)
                if old_val != new_val:
                    changes[field] = {"from": old_val, "to": new_val}

        warnings = list(s.warnings)
        if not s.sample_size_sufficient:
            if "insufficient_sample" not in warnings:
                warnings.append("insufficient_sample")

        return AdoptPreview(
            summary=s,
            selected_variant=variant,
            selected_payload_parsed=parsed,
            live_rule_name=rec.rule_name,
            fields_that_will_change=changes,
            warnings=warnings,
        )

    @staticmethod
    def _build_summary(
        rec: ExperimentRecord,
        m: ExperimentMetrics,
        extra_warnings: Optional[List[str]] = None,
    ) -> ExperimentSummary:
        warnings: List[str] = list(extra_warnings or [])
        has_feedback = (
            m.variant_a.feedback_good + m.variant_a.feedback_bad +
            m.variant_b.feedback_good + m.variant_b.feedback_bad
        ) > 0
        if not has_feedback:
            warnings.append("no_feedback")
        if not m.sample_size_sufficient:
            warnings.append("insufficient_sample")
        if m.variant_a.exposures == 0 and m.variant_b.exposures == 0:
            warnings.append("zero_exposure")
        elif m.variant_a.exposures > 0 and m.variant_b.exposures > 0:
            ratio = min(m.variant_a.exposures, m.variant_b.exposures) / max(m.variant_a.exposures, m.variant_b.exposures)
            if ratio < 0.3:
                warnings.append("imbalanced_exposure")

        precision_delta = round(m.variant_a.precision - m.variant_b.precision, 4)
        hit_rate_delta = round(m.variant_a.hit_rate - m.variant_b.hit_rate, 4)

        if not m.sample_size_sufficient:
            leading_variant = None
            lead_reason = "insufficient_sample"
        elif not has_feedback:
            leading_variant = None
            lead_reason = "no_feedback"
        elif precision_delta > 0:
            leading_variant = "a"
            lead_reason = "precision"
        elif precision_delta < 0:
            leading_variant = "b"
            lead_reason = "precision"
        elif hit_rate_delta > 0:
            leading_variant = "a"
            lead_reason = "hit_rate"
        elif hit_rate_delta < 0:
            leading_variant = "b"
            lead_reason = "hit_rate"
        else:
            leading_variant = None
            lead_reason = "tie"

        return ExperimentSummary(
            id=rec.id,
            name=rec.name,
            rule_name=rec.rule_name,
            status=rec.status,
            traffic_split=rec.traffic_split,
            started_at=rec.started_at,
            ended_at=rec.ended_at,
            winner=rec.winner,
            notes=rec.notes,
            variant_a=m.variant_a,
            variant_b=m.variant_b,
            sample_size_sufficient=m.sample_size_sufficient,
            leading_variant=leading_variant,
            lead_reason=lead_reason,
            precision_delta=precision_delta,
            hit_rate_delta=hit_rate_delta,
            warnings=warnings,
        )

    def _variant_metrics(self, conn: sqlite3.Connection, exp_id: int, variant: str) -> VariantMetrics:
        exposures = conn.execute(
            "SELECT COUNT(*) FROM web_admin_experiment_exposures WHERE experiment_id = ? AND variant = ?",
            (exp_id, variant),
        ).fetchone()[0]
        hits = conn.execute(
            "SELECT COUNT(*) FROM watch_hits_experiment WHERE experiment_id = ? AND variant = ?",
            (exp_id, variant),
        ).fetchone()[0]
        # Feedback: good/bad from web_admin_hit_feedback joined on hit_id
        good = 0
        bad = 0
        skip = 0
        if self._table_exists(conn, "web_admin_hit_feedback"):
            good = conn.execute(
                """SELECT COUNT(*) FROM web_admin_hit_feedback f
                   JOIN watch_hits_experiment e ON f.hit_id = e.hit_id
                   WHERE e.experiment_id = ? AND e.variant = ? AND f.label = 'good'""",
                (exp_id, variant),
            ).fetchone()[0]
            bad = conn.execute(
                """SELECT COUNT(*) FROM web_admin_hit_feedback f
                   JOIN watch_hits_experiment e ON f.hit_id = e.hit_id
                   WHERE e.experiment_id = ? AND e.variant = ? AND f.label = 'bad'""",
                (exp_id, variant),
            ).fetchone()[0]
            # Skip = hits with status='skipped' that have no feedback
            skip = conn.execute(
                """SELECT COUNT(*) FROM watch_hits_experiment e
                   JOIN watch_hits h ON e.hit_id = h.id
                   WHERE e.experiment_id = ? AND e.variant = ? AND h.status = 'skipped'
                   AND e.hit_id NOT IN (
                       SELECT hit_id FROM web_admin_hit_feedback
                       WHERE hit_id IN (SELECT hit_id FROM watch_hits_experiment WHERE experiment_id = ? AND variant = ?)
                   )""",
                (exp_id, variant, exp_id, variant),
            ).fetchone()[0]
        else:
            logger.debug("_variant_metrics: web_admin_hit_feedback table not found; skipping feedback stats")
        precision = (good / (good + bad)) if (good + bad) > 0 else 0.0
        hit_rate = (hits / exposures) if exposures > 0 else 0.0
        return VariantMetrics(
            exposures=exposures,
            hits=hits,
            feedback_good=good,
            feedback_bad=bad,
            feedback_skip=skip,
            precision=round(precision, 4),
            hit_rate=round(hit_rate, 4),
        )

    @staticmethod
    def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        return row is not None

    def record_exposure(
        self, exp_id: int, variant: str, topic_id: int, source_key: str
    ) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        conn = self._conn()
        try:
            conn.execute(
                """INSERT OR IGNORE INTO web_admin_experiment_exposures
                   (experiment_id, variant, topic_id, source_key, exposed_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (exp_id, variant, topic_id, source_key, now),
            )
            conn.commit()
        finally:
            conn.close()

    def record_hit_variant(self, hit_id: int, exp_id: int, variant: str) -> None:
        conn = self._conn()
        try:
            conn.execute(
                """INSERT OR IGNORE INTO watch_hits_experiment
                   (hit_id, experiment_id, variant) VALUES (?, ?, ?)""",
                (hit_id, exp_id, variant),
            )
            conn.commit()
        finally:
            conn.close()

    def active_for_rule(self, rule_name: str) -> List[ExperimentRecord]:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM web_admin_experiments WHERE rule_name = ? AND status = 'running' ORDER BY id ASC",
                (rule_name,),
            ).fetchall()
            return [self._row_to_record(r) for r in rows]
        finally:
            conn.close()

    def snapshot_running_rules(self) -> dict:
        """Return {rule_name: [ExperimentRecord]} for all running experiments."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM web_admin_experiments WHERE status = 'running' ORDER BY id ASC"
            ).fetchall()
            result: dict = {}
            for row in rows:
                rec = self._row_to_record(row)
                result.setdefault(rec.rule_name, []).append(rec)
            return result
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row) -> ExperimentRecord:
        return ExperimentRecord(
            id=row[0],
            name=row[1],
            rule_name=row[2],
            variant_a_payload=row[3],
            variant_b_payload=row[4],
            traffic_split=row[5],
            status=row[6],
            created_at=row[7],
            started_at=row[8],
            ended_at=row[9],
            winner=row[10],
            adopted_rule_name=row[11],
            notes=row[12],
        )
