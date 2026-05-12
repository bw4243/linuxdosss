"""Rule Recommendation service — generates new-rule candidates from feedback."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from content_watch.models import WatchRule

logger = logging.getLogger(__name__)


@dataclass
class RecommendationCandidate:
    """A proposed new watch rule."""

    suggested_name: str
    source_expr: str
    include_keywords: tuple[str, ...]
    exclude_keywords: tuple[str, ...]
    threshold: float
    rationale: str
    evidence: dict


_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")


class RuleRecommender:
    """Generates rule recommendations from positively-labelled hits."""

    def __init__(self, db_path: str, settings_service: Any, runtime_store: Any):
        self._db_path = db_path
        self._settings = settings_service
        self._store = runtime_store

    # ------------------------------------------------------------------
    # Settings helpers
    # ------------------------------------------------------------------

    def _get(self, key: str) -> Any:
        return self._settings.get(key)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def collect_positive_seed(self, lookback_days: int) -> list[dict]:
        """Return hits with 'good' feedback within lookback window."""
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)).isoformat()
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT h.id AS hit_id, i.title, i.topic_id, h.rule_id, h.first_seen_at
                FROM watch_hits h
                JOIN watch_items i ON i.id = h.item_id
                JOIN web_admin_hit_feedback f ON f.hit_id = h.id
                WHERE f.label = 'good' AND f.created_at >= ?
                """,
                (cutoff,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _extract_ngrams(text: str, nmin: int, nmax: int) -> Counter:
        """Extract n-grams from text.

        For CJK tokens, generates character-level n-grams (e.g. "抽奖送会员" →
        "抽奖", "奖送", "送会", "会员", "抽奖送", ...).
        For non-CJK tokens, generates word-level n-grams as before.
        Additionally generates cross-token n-grams from the full token list.
        """
        tokens = re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff\u3040-\u30ff]+", text.lower())
        counter: Counter = Counter()

        # Character-level n-grams for CJK tokens
        for token in tokens:
            if _CJK_RE.search(token) and len(token) >= nmin:
                max_n = min(nmax, len(token))
                for n in range(nmin, max_n + 1):
                    for i in range(len(token) - n + 1):
                        counter[token[i: i + n]] += 1

        # Token-level n-grams (cross-token)
        for n in range(nmin, nmax + 1):
            for i in range(len(tokens) - n + 1):
                gram = " ".join(tokens[i: i + n])
                counter[gram] += 1

        return counter

    def _cluster_by_shared_ngrams(self, hits: list[dict]) -> list[dict]:
        """Cluster hits by top shared n-grams. Returns cluster descriptors."""
        nmin = int(self._get("WATCH_RECOMMENDATION_NGRAM_MIN"))
        nmax = int(self._get("WATCH_RECOMMENDATION_NGRAM_MAX"))
        max_candidates = int(self._get("WATCH_RECOMMENDATION_MAX_CANDIDATES"))

        # Aggregate ngrams across all hit titles
        global_counter: Counter = Counter()
        hit_ngrams: list[tuple[dict, Counter]] = []
        for hit in hits:
            c = self._extract_ngrams(hit["title"], nmin, nmax)
            hit_ngrams.append((hit, c))
            global_counter.update(c)

        # Take top-K ngrams as cluster seeds
        clusters: list[dict] = []
        seen_hit_ids: set[int] = set()
        for ngram, _count in global_counter.most_common(max_candidates * 2):
            if len(clusters) >= max_candidates:
                break
            # Collect hits containing this ngram
            member_hits = [h for h, c in hit_ngrams if c[ngram] > 0]
            member_ids = [h["hit_id"] for h in member_hits]
            # Skip if all members already claimed
            new_ids = [hid for hid in member_ids if hid not in seen_hit_ids]
            if len(new_ids) < int(self._get("WATCH_RECOMMENDATION_MIN_SEED_FEEDBACK")):
                continue
            seen_hit_ids.update(member_ids)
            clusters.append({
                "ngram": ngram,
                "hit_ids": member_ids,
                "titles": [h["title"] for h in member_hits],
                "topic_ids": list({h["topic_id"] for h in member_hits}),
            })
        return clusters

    def generate(self, lookback_days: int | None = None) -> list[RecommendationCandidate]:
        """Generate recommendation candidates (does not write DB)."""
        if lookback_days is None:
            lookback_days = int(self._get("WATCH_RECOMMENDATION_LOOKBACK_DAYS"))

        seeds = self.collect_positive_seed(lookback_days)
        if not seeds:
            return []

        clusters = self._cluster_by_shared_ngrams(seeds)
        candidates: list[RecommendationCandidate] = []
        for cluster in clusters:
            ngram = cluster["ngram"]
            keywords = tuple(ngram.split())
            hits_per_week, precision = self._estimate_metrics(keywords, lookback_days)
            evidence = {
                "topic_ids": cluster["topic_ids"],
                "seed_hit_ids": cluster["hit_ids"],
                "estimated_hits_per_week": hits_per_week,
                "estimated_precision": precision,
            }
            candidates.append(RecommendationCandidate(
                suggested_name=f"rec_{ngram.replace(' ', '_')}",
                source_expr="latest",
                include_keywords=keywords,
                exclude_keywords=(),
                threshold=1.0,
                rationale=f"Cluster of {len(cluster['hit_ids'])} positively-rated hits sharing ngram '{ngram}'",
                evidence=evidence,
            ))
        return candidates

    def persist_candidates(self, candidates: list[RecommendationCandidate]) -> int:
        """Insert candidates as pending recommendations. Returns count persisted."""
        now = datetime.now(tz=timezone.utc).isoformat()
        cooldown_days = float(self._get("WATCH_RECOMMENDATION_DISMISS_COOLDOWN_DAYS"))
        cooldown_cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=cooldown_days)).isoformat()

        conn = sqlite3.connect(self._db_path)
        persisted = 0
        try:
            for c in candidates:
                sig = self._dedup_signature(c.include_keywords, c.source_expr)
                # Check existing pending or recently-dismissed
                row = conn.execute(
                    """
                    SELECT id FROM web_admin_rule_recommendations
                    WHERE dedup_signature = ? AND (
                        status = 'pending'
                        OR (status = 'dismissed' AND resolved_at >= ?)
                    )
                    """,
                    (sig, cooldown_cutoff),
                ).fetchone()
                if row:
                    continue
                payload = {
                    "source_expr": c.source_expr,
                    "include_keywords": list(c.include_keywords),
                    "exclude_keywords": list(c.exclude_keywords),
                    "threshold": c.threshold,
                }
                conn.execute(
                    """
                    INSERT INTO web_admin_rule_recommendations
                        (created_at, suggested_name, payload_json, rationale, status, evidence_json, dedup_signature)
                    VALUES (?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (now, c.suggested_name, json.dumps(payload), c.rationale, json.dumps(c.evidence), sig),
                )
                persisted += 1
            conn.commit()
        finally:
            conn.close()
        return persisted

    def list_recommendations(
        self, status: str | None = None, rule: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[dict]:
        """List recommendations with optional filters."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            clauses = []
            params: list[Any] = []
            if status:
                clauses.append("status = ?")
                params.append(status)
            if rule:
                clauses.append("suggested_name LIKE ?")
                params.append(f"%{rule}%")
            where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            rows = conn.execute(
                f"SELECT * FROM web_admin_rule_recommendations {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def accept(self, rec_id: int, user: str, overrides: Optional[dict] = None) -> WatchRule:
        """Accept a recommendation and create the watch rule."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM web_admin_rule_recommendations WHERE id = ?", (rec_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Recommendation {rec_id} not found")
            if row["status"] != "pending":
                raise ValueError(f"Recommendation {rec_id} is not pending (status={row['status']})")

            payload = json.loads(row["payload_json"])
            if overrides:
                payload.update(overrides)

            rule_name = payload.pop("name", None) or row["suggested_name"]
            rule = WatchRule(
                name=rule_name,
                enabled=True,
                source_expr=payload.get("source_expr", "latest"),
                include_keywords=tuple(payload.get("include_keywords", ())),
                exclude_keywords=tuple(payload.get("exclude_keywords", ())),
                threshold=float(payload.get("threshold", 1.0)),
            )
            self._store.upsert_rule(rule)

            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                """
                UPDATE web_admin_rule_recommendations
                SET status = 'accepted', resolved_at = ?, resolved_by = ?, accepted_rule_name = ?
                WHERE id = ?
                """,
                (now, user, rule_name, rec_id),
            )
            conn.commit()
            return rule
        finally:
            conn.close()

    def dismiss(self, rec_id: int, user: str) -> None:
        """Dismiss a recommendation."""
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT status FROM web_admin_rule_recommendations WHERE id = ?", (rec_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Recommendation {rec_id} not found")
            if row[0] != "pending":
                raise ValueError(f"Recommendation {rec_id} is not pending")
            now = datetime.now(tz=timezone.utc).isoformat()
            conn.execute(
                "UPDATE web_admin_rule_recommendations SET status = 'dismissed', resolved_at = ?, resolved_by = ? WHERE id = ?",
                (now, user, rec_id),
            )
            conn.commit()
        finally:
            conn.close()

    def refresh(self, lookback_days: int | None = None) -> dict:
        """Generate and persist candidates. Returns {generated, persisted}."""
        candidates = self.generate(lookback_days)
        persisted = self.persist_candidates(candidates) if candidates else 0
        return {"generated": len(candidates), "persisted": persisted}

    def uncovered_trend_recent(self, days: int) -> None:
        """NOT IMPLEMENTED — requires watch_uncovered_items table."""
        raise NotImplementedError(
            "watch_uncovered_items table not provisioned; keep WATCH_RECOMMENDATION_UNCOVERED_ENABLED=false"
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _estimate_metrics(self, keywords: tuple[str, ...], lookback_days: int) -> tuple[float, Optional[float]]:
        """Estimate hits_per_week and precision for a keyword set."""
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)).isoformat()
        min_feedback = int(self._get("WATCH_RECOMMENDATION_MIN_SEED_FEEDBACK"))

        conn = sqlite3.connect(self._db_path)
        try:
            # Find hits whose title contains ALL keywords
            like_clauses = " AND ".join(["i.title LIKE ?" for _ in keywords])
            like_params = [f"%{kw}%" for kw in keywords]

            row = conn.execute(
                f"""
                SELECT COUNT(*) FROM watch_hits h
                JOIN watch_items i ON i.id = h.item_id
                WHERE h.first_seen_at >= ? AND {like_clauses}
                """,
                [cutoff] + like_params,
            ).fetchone()
            total_hits = int(row[0]) if row else 0
            hits_per_week = total_hits / max(lookback_days / 7, 1)

            # Precision from feedback
            row = conn.execute(
                f"""
                SELECT
                    SUM(CASE WHEN f.label = 'good' THEN 1 ELSE 0 END) AS good,
                    SUM(CASE WHEN f.label = 'bad' THEN 1 ELSE 0 END) AS bad
                FROM watch_hits h
                JOIN watch_items i ON i.id = h.item_id
                JOIN web_admin_hit_feedback f ON f.hit_id = h.id
                WHERE h.first_seen_at >= ? AND {like_clauses}
                """,
                [cutoff] + like_params,
            ).fetchone()
            good = int(row[0] or 0) if row else 0
            bad = int(row[1] or 0) if row else 0
            if good + bad < min_feedback:
                precision = None
            else:
                precision = good / (good + bad)
            return hits_per_week, precision
        finally:
            conn.close()

    @staticmethod
    def _dedup_signature(include_keywords: tuple[str, ...], source_expr: str) -> str:
        """Compute dedup hash from sorted keywords + source_expr."""
        payload = json.dumps({"kw": sorted(include_keywords), "src": source_expr}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:32]
