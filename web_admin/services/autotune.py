"""Feedback-driven autotune service.

Analyses human feedback (good/bad) and skip signals on watch hits to
generate threshold / keyword suggestions for rules. Suggestions are
stored in ``web_admin_autotune_suggestions`` and can be applied or
rejected through the admin API.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuleStats:
    rule_name: str
    good: int
    bad: int
    skip: int
    support: int
    precision: float
    scores: List[float]
    labels: List[str]  # 'good', 'bad', 'skip' per score


@dataclass(frozen=True)
class Suggestion:
    id: int
    rule_name: str
    action: str
    current_value: str
    suggested_value: str
    evidence_hit_ids: List[int]
    metrics: dict
    created_at: str
    status: str
    resolved_at: Optional[str] = None
    resolved_by: Optional[str] = None
    applied_rule_version_id: Optional[int] = None


@dataclass(frozen=True)
class ImpactEstimate:
    rule_name: str
    current_threshold: float
    new_threshold: float
    kept_good: int
    lost_good: int
    kept_bad: int
    removed_bad: int
    new_precision: float


class AutotuneService:
    """Feedback-driven rule suggestion engine."""

    def __init__(self, db_path: str, settings_service) -> None:
        self._db_path = db_path
        self._settings = settings_service

    def _get_setting(self, key: str):
        return self._settings.get(key)

    def compute_rule_stats(self, rule_name: str, lookback_days: Optional[int] = None) -> RuleStats:
        """Compute feedback stats for a rule within the lookback window."""
        if lookback_days is None:
            lookback_days = int(self._get_setting("WATCH_AUTOTUNE_LOOKBACK_DAYS"))
        skip_weight = float(self._get_setting("WATCH_AUTOTUNE_SKIP_WEIGHT"))
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)).isoformat()

        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            # Get all hits for this rule within lookback window, joined with feedback
            rows = conn.execute(
                """
                SELECT h.id, h.score,
                       f.label,
                       h.status
                  FROM watch_hits h
                  JOIN watch_rules r ON r.rule_hash = h.rule_id
                  LEFT JOIN web_admin_hit_feedback f ON f.hit_id = h.id
                 WHERE r.name = ?
                   AND h.first_seen_at >= ?
                """,
                (rule_name, cutoff),
            ).fetchall()
        finally:
            conn.close()

        good = 0
        bad = 0
        skip = 0
        scores: List[float] = []
        labels: List[str] = []

        for row in rows:
            label = row["label"]
            status = row["status"]
            score = float(row["score"]) if row["score"] is not None else 0.0

            if label == "good":
                good += 1
                scores.append(score)
                labels.append("good")
            elif label == "bad":
                bad += 1
                scores.append(score)
                labels.append("bad")
            elif label is None and status == "skipped":
                # skip only counts if no feedback exists
                skip += 1
                scores.append(score)
                labels.append("skip")

        support = good + bad + skip
        weighted_bad = bad + skip * skip_weight
        precision = good / (good + weighted_bad) if (good + weighted_bad) > 0 else 0.0

        return RuleStats(
            rule_name=rule_name,
            good=good,
            bad=bad,
            skip=skip,
            support=support,
            precision=precision,
            scores=scores,
            labels=labels,
        )

    def generate_suggestions(self, rule_name: Optional[str] = None) -> List[Suggestion]:
        """Generate autotune suggestions for one or all rules."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            if rule_name:
                rule_names = [rule_name]
            else:
                rows = conn.execute("SELECT DISTINCT name FROM watch_rules").fetchall()
                rule_names = [row["name"] for row in rows]
        finally:
            conn.close()

        min_support = int(self._get_setting("WATCH_AUTOTUNE_MIN_SUPPORT"))
        precision_lo = float(self._get_setting("WATCH_AUTOTUNE_PRECISION_LO"))
        precision_hi = float(self._get_setting("WATCH_AUTOTUNE_PRECISION_HI"))
        cooldown_hours = float(self._get_setting("WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS"))
        skip_weight = float(self._get_setting("WATCH_AUTOTUNE_SKIP_WEIGHT"))

        results: List[Suggestion] = []

        for rn in rule_names:
            stats = self.compute_rule_stats(rn)
            if stats.support < min_support:
                continue

            # Get current rule threshold
            conn = sqlite3.connect(self._db_path)
            conn.row_factory = sqlite3.Row
            try:
                rule_row = conn.execute(
                    "SELECT threshold, exclude_keywords FROM watch_rules WHERE name = ?",
                    (rn,),
                ).fetchone()
            finally:
                conn.close()

            if rule_row is None:
                continue

            current_threshold = float(rule_row["threshold"])

            # Check precision and generate threshold suggestions
            if stats.precision < precision_lo:
                new_threshold = self.bisect_threshold_for_target_precision(rn)
                if new_threshold is not None and new_threshold > current_threshold:
                    suggestion = self._maybe_insert_suggestion(
                        rule_name=rn,
                        action="raise_threshold",
                        current_value=json.dumps(current_threshold),
                        suggested_value=json.dumps(new_threshold),
                        stats=stats,
                        cooldown_hours=cooldown_hours,
                    )
                    if suggestion:
                        results.append(suggestion)

            elif stats.precision > precision_hi:
                new_threshold = self.bisect_threshold_for_target_precision(rn)
                if new_threshold is not None and new_threshold < current_threshold:
                    suggestion = self._maybe_insert_suggestion(
                        rule_name=rn,
                        action="lower_threshold",
                        current_value=json.dumps(current_threshold),
                        suggested_value=json.dumps(new_threshold),
                        stats=stats,
                        cooldown_hours=cooldown_hours,
                    )
                    if suggestion:
                        results.append(suggestion)

            # Exclude keyword suggestions
            bad_titles, skip_titles = self._get_negative_titles(rn, stats)
            if bad_titles or skip_titles:
                # Weight-expand: bad titles 1x, skip titles by skip_weight
                expanded_titles: List[str] = list(bad_titles)
                skip_copies = max(1, int(len(skip_titles) * skip_weight))
                expanded_titles.extend(skip_titles[:skip_copies])

                if expanded_titles:
                    from watch_tab_exports import suggest_exclude_keywords_from_titles
                    current_excludes = json.loads(rule_row["exclude_keywords"] or "[]")
                    suggestions_kw = suggest_exclude_keywords_from_titles(
                        expanded_titles,
                        include_keywords=(),
                        exclude_keywords=current_excludes,
                        limit=3,
                    )
                    if suggestions_kw:
                        new_excludes = list(current_excludes) + list(suggestions_kw)
                        suggestion = self._maybe_insert_suggestion(
                            rule_name=rn,
                            action="add_exclude_keyword",
                            current_value=json.dumps(current_excludes),
                            suggested_value=json.dumps(new_excludes),
                            stats=stats,
                            cooldown_hours=cooldown_hours,
                        )
                        if suggestion:
                            results.append(suggestion)

        return results

    def apply_suggestion(self, suggestion_id: int, user: str) -> Suggestion:
        """Apply a pending suggestion, creating a new rule version."""
        from content_watch.store import WatchStore
        from content_watch.models import WatchRule

        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM web_admin_autotune_suggestions WHERE id = ?",
                (suggestion_id,),
            ).fetchone()
        finally:
            conn.close()

        if row is None:
            raise ValueError(f"Suggestion {suggestion_id} not found")
        if row["status"] != "pending":
            raise ValueError(f"Suggestion {suggestion_id} is not pending (status={row['status']})")

        rule_name = row["rule_name"]
        action = row["action"]
        suggested_value = json.loads(row["suggested_value"])

        store = WatchStore(self._db_path)
        rule = store.get_rule_by_name(rule_name)
        if rule is None:
            raise ValueError(f"Rule {rule_name!r} not found")

        # Apply the delta
        if action in ("raise_threshold", "lower_threshold"):
            new_rule = WatchRule(
                name=rule.name,
                enabled=rule.enabled,
                source_expr=rule.source_expr,
                include_keywords=rule.include_keywords,
                exclude_keywords=rule.exclude_keywords,
                regex_patterns=rule.regex_patterns,
                author_blacklist=rule.author_blacklist,
                threshold=float(suggested_value),
                weight=rule.weight,
                notify_channels=rule.notify_channels,
            )
        elif action == "add_exclude_keyword":
            new_rule = WatchRule(
                name=rule.name,
                enabled=rule.enabled,
                source_expr=rule.source_expr,
                include_keywords=rule.include_keywords,
                exclude_keywords=tuple(str(k) for k in suggested_value),
                regex_patterns=rule.regex_patterns,
                author_blacklist=rule.author_blacklist,
                threshold=rule.threshold,
                weight=rule.weight,
                notify_channels=rule.notify_channels,
            )
        else:
            raise ValueError(f"Unknown action: {action}")

        store.upsert_rule(new_rule, event="save")

        # Get the latest version id
        versions = store.list_rule_versions(rule_name, limit=1)
        version_id = versions[0].id if versions else None

        now = datetime.now(tz=timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """UPDATE web_admin_autotune_suggestions
                      SET status = 'applied', resolved_at = ?, resolved_by = ?,
                          applied_rule_version_id = ?
                    WHERE id = ?""",
                (now, user, version_id, suggestion_id),
            )
            conn.commit()
        finally:
            conn.close()

        return self._get_suggestion(suggestion_id)

    def reject_suggestion(self, suggestion_id: int, user: str) -> None:
        """Reject a pending suggestion."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT status FROM web_admin_autotune_suggestions WHERE id = ?",
                (suggestion_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Suggestion {suggestion_id} not found")
            if row["status"] != "pending":
                raise ValueError(f"Suggestion {suggestion_id} is not pending")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                """UPDATE web_admin_autotune_suggestions
                      SET status = 'rejected', resolved_at = ?, resolved_by = ?
                    WHERE id = ?""",
                (now, user, suggestion_id),
            )
            conn.commit()
        finally:
            conn.close()

    def simulate_threshold_impact(self, rule_name: str, new_threshold: float) -> ImpactEstimate:
        """Estimate impact of changing threshold on historical hits."""
        stats = self.compute_rule_stats(rule_name)
        min_support = int(self._get_setting("WATCH_AUTOTUNE_MIN_SUPPORT"))
        if stats.support < min_support:
            raise ValueError(f"support {stats.support} < min {min_support}")

        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            rule_row = conn.execute(
                "SELECT threshold FROM watch_rules WHERE name = ?", (rule_name,)
            ).fetchone()
        finally:
            conn.close()

        current_threshold = float(rule_row["threshold"]) if rule_row else 0.0

        kept_good = 0
        lost_good = 0
        kept_bad = 0
        removed_bad = 0

        for score, label in zip(stats.scores, stats.labels):
            above = score >= new_threshold
            if label == "good":
                if above:
                    kept_good += 1
                else:
                    lost_good += 1
            else:  # bad or skip
                if above:
                    kept_bad += 1
                else:
                    removed_bad += 1

        new_precision = kept_good / (kept_good + kept_bad) if (kept_good + kept_bad) > 0 else 0.0

        return ImpactEstimate(
            rule_name=rule_name,
            current_threshold=current_threshold,
            new_threshold=new_threshold,
            kept_good=kept_good,
            lost_good=lost_good,
            kept_bad=kept_bad,
            removed_bad=removed_bad,
            new_precision=new_precision,
        )

    def bisect_threshold_for_target_precision(self, rule_name: str) -> Optional[float]:
        """Binary search for the minimum threshold achieving target precision."""
        stats = self.compute_rule_stats(rule_name)
        min_support = int(self._get_setting("WATCH_AUTOTUNE_MIN_SUPPORT"))
        if stats.support < min_support:
            raise ValueError(f"support {stats.support} < min {min_support}")

        target = float(self._get_setting("WATCH_AUTOTUNE_PRECISION_TARGET"))

        if not stats.scores:
            return None

        lo = min(stats.scores)
        hi = max(stats.scores)

        for _ in range(50):
            if hi - lo < 0.001:
                break
            mid = (lo + hi) / 2.0
            precision = self._precision_at_threshold(stats, mid)
            if precision < target:
                lo = mid
            else:
                hi = mid

        return round(hi, 3)

    def list_suggestions(
        self,
        *,
        rule_name: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Suggestion]:
        """List suggestions with optional filters."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            sql = "SELECT * FROM web_admin_autotune_suggestions WHERE 1=1"
            params: list = []
            if rule_name:
                sql += " AND rule_name = ?"
                params.append(rule_name)
            if status:
                sql += " AND status = ?"
                params.append(status)
            sql += " ORDER BY created_at DESC"
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        return [self._row_to_suggestion(r) for r in rows]

    # --- private helpers ---

    @staticmethod
    def _precision_at_threshold(stats: RuleStats, threshold: float) -> float:
        good = sum(1 for s, l in zip(stats.scores, stats.labels) if s >= threshold and l == "good")
        bad = sum(1 for s, l in zip(stats.scores, stats.labels) if s >= threshold and l != "good")
        return good / (good + bad) if (good + bad) > 0 else 0.0

    def _get_negative_titles(self, rule_name: str, stats: RuleStats) -> tuple:
        """Get titles of bad-labeled and skipped hits."""
        lookback_days = int(self._get_setting("WATCH_AUTOTUNE_LOOKBACK_DAYS"))
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)).isoformat()

        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT i.title, f.label, h.status
                  FROM watch_hits h
                  JOIN watch_rules r ON r.rule_hash = h.rule_id
                  JOIN watch_items i ON i.id = h.item_id
                  LEFT JOIN web_admin_hit_feedback f ON f.hit_id = h.id
                 WHERE r.name = ?
                   AND h.first_seen_at >= ?
                """,
                (rule_name, cutoff),
            ).fetchall()
        finally:
            conn.close()

        bad_titles: List[str] = []
        skip_titles: List[str] = []
        for row in rows:
            title = str(row["title"] or "")
            if row["label"] == "bad":
                bad_titles.append(title)
            elif row["label"] is None and row["status"] == "skipped":
                skip_titles.append(title)

        return bad_titles, skip_titles

    def _maybe_insert_suggestion(
        self,
        *,
        rule_name: str,
        action: str,
        current_value: str,
        suggested_value: str,
        stats: RuleStats,
        cooldown_hours: float,
    ) -> Optional[Suggestion]:
        """Insert suggestion if no pending duplicate and cooldown passed."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            # Check for existing pending
            existing = conn.execute(
                """SELECT id FROM web_admin_autotune_suggestions
                    WHERE rule_name = ? AND action = ? AND status = 'pending'""",
                (rule_name, action),
            ).fetchone()
            if existing:
                return None

            # Check reject cooldown
            cooldown_cutoff = (
                datetime.now(tz=timezone.utc) - timedelta(hours=cooldown_hours)
            ).isoformat()
            rejected = conn.execute(
                """SELECT id FROM web_admin_autotune_suggestions
                    WHERE rule_name = ? AND action = ? AND status = 'rejected'
                      AND resolved_at > ?""",
                (rule_name, action, cooldown_cutoff),
            ).fetchone()
            if rejected:
                return None

            # Collect evidence hit ids (up to 10)
            evidence_ids = []
            lookback_days = int(self._get_setting("WATCH_AUTOTUNE_LOOKBACK_DAYS"))
            cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)).isoformat()
            hit_rows = conn.execute(
                """SELECT h.id FROM watch_hits h
                     JOIN watch_rules r ON r.rule_hash = h.rule_id
                    WHERE r.name = ? AND h.first_seen_at >= ?
                    LIMIT 10""",
                (rule_name, cutoff),
            ).fetchall()
            evidence_ids = [int(r["id"]) for r in hit_rows]

            now = datetime.now(tz=timezone.utc).isoformat()
            metrics = {
                "precision": round(stats.precision, 4),
                "support": stats.support,
                "good": stats.good,
                "bad": stats.bad,
                "skip": stats.skip,
            }

            cursor = conn.execute(
                """INSERT INTO web_admin_autotune_suggestions
                    (rule_name, action, current_value, suggested_value,
                     evidence_hit_ids, metrics, created_at, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')""",
                (
                    rule_name,
                    action,
                    current_value,
                    suggested_value,
                    json.dumps(evidence_ids),
                    json.dumps(metrics),
                    now,
                ),
            )
            conn.commit()
            return self._get_suggestion_from_conn(conn, cursor.lastrowid)
        finally:
            conn.close()

    def _get_suggestion(self, suggestion_id: int) -> Suggestion:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            return self._get_suggestion_from_conn(conn, suggestion_id)
        finally:
            conn.close()

    @staticmethod
    def _get_suggestion_from_conn(conn: sqlite3.Connection, suggestion_id: int) -> Suggestion:
        row = conn.execute(
            "SELECT * FROM web_admin_autotune_suggestions WHERE id = ?",
            (suggestion_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Suggestion {suggestion_id} not found")
        return AutotuneService._row_to_suggestion(row)

    @staticmethod
    def _row_to_suggestion(row: sqlite3.Row) -> Suggestion:
        return Suggestion(
            id=int(row["id"]),
            rule_name=row["rule_name"],
            action=row["action"],
            current_value=row["current_value"],
            suggested_value=row["suggested_value"],
            evidence_hit_ids=json.loads(row["evidence_hit_ids"]),
            metrics=json.loads(row["metrics"]),
            created_at=row["created_at"],
            status=row["status"],
            resolved_at=row["resolved_at"],
            resolved_by=row["resolved_by"],
            applied_rule_version_id=row["applied_rule_version_id"],
        )
