"""Dashboard aggregation service."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)


def _experiment_stats(db_path: str, settings_service: Any) -> dict:
    """Return experiment dashboard stats including running cards."""
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments WHERE status = 'running'"
            ).fetchone()
            running = int(row[0]) if row else 0
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments WHERE status = 'draft'"
            ).fetchone()
            drafts = int(row[0]) if row else 0
        finally:
            conn.close()
    except sqlite3.Error:
        return {"running_experiments": 0, "pending_experiments_drafts": 0, "experiments": {"running": []}}

    # Build running experiment cards (max 10)
    running_cards: list = []
    enabled = False
    if settings_service:
        enabled = bool(settings_service.get("WATCH_EXPERIMENTS_ENABLED"))
    if enabled:
        try:
            from .experiments import ExperimentService
            svc = ExperimentService(db_path, settings_service)
            summaries = svc.list_summaries(status="running", limit=10)
            for s in summaries:
                running_cards.append({
                    "id": s.id,
                    "name": s.name,
                    "rule_name": s.rule_name,
                    "variant_a": {
                        "exposures": s.variant_a.exposures,
                        "hits": s.variant_a.hits,
                        "precision": s.variant_a.precision,
                        "hit_rate": s.variant_a.hit_rate,
                    },
                    "variant_b": {
                        "exposures": s.variant_b.exposures,
                        "hits": s.variant_b.hits,
                        "precision": s.variant_b.precision,
                        "hit_rate": s.variant_b.hit_rate,
                    },
                    "sample_size_sufficient": s.sample_size_sufficient,
                    "leading_variant": s.leading_variant,
                    "warnings": s.warnings,
                })
        except Exception as exc:
            logger.warning("Dashboard: experiment cards failed (%s)", exc)

    return {
        "running_experiments": running,
        "pending_experiments_drafts": drafts,
        "experiments": {"running": running_cards},
    }


def _count_pending_autotune(db_path: str) -> int:
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_autotune_suggestions WHERE status = 'pending'"
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()
    except sqlite3.Error:
        return 0


def _recommendation_stats(db_path: str) -> dict:
    """Return recommendation dashboard stats."""
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'pending'"
            ).fetchone()
            pending = int(row[0]) if row else 0

            cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=30)).isoformat()
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'accepted' AND resolved_at >= ?",
                (cutoff,),
            ).fetchone()
            accepted_30d = int(row[0]) if row else 0

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'dismissed' AND resolved_at >= ?",
                (cutoff,),
            ).fetchone()
            dismissed_30d = int(row[0]) if row else 0

            total = accepted_30d + dismissed_30d
            dismiss_rate = (dismissed_30d / total) if total > 0 else 0.0

            return {
                "pending_recommendations": pending,
                "accepted_recommendations_last_30_days": accepted_30d,
                "dismiss_rate": round(dismiss_rate, 4),
            }
        finally:
            conn.close()
    except sqlite3.Error:
        return {"pending_recommendations": 0, "accepted_recommendations_last_30_days": 0, "dismiss_rate": 0.0}


def get_dashboard(
    *,
    db_path: str,
    assembly: Any,
    telemetry: Any,
    settings_service: Any,
) -> dict:
    """Aggregate all KPIs into a single dashboard payload."""
    from watch_runtime.assembly import WatchRuntimeError

    # --- watch state ---
    watch: dict[str, Any] = {"running": False, "uptime_seconds": None, "last_scan_at": None, "last_error": None}
    try:
        service = assembly.service()
        snap = service.snapshot()
        watch["running"] = snap.state == "running"
        if snap.started_at:
            watch["uptime_seconds"] = int((datetime.now(tz=timezone.utc) - snap.started_at).total_seconds())
        watch["last_scan_at"] = snap.last_run_at.isoformat() if snap.last_run_at else None
        watch["last_error"] = snap.last_error
    except WatchRuntimeError as exc:
        watch["last_error"] = assembly.last_error or str(exc)

    # --- rules ---
    rules: dict[str, int] = {"total": 0, "enabled": 0, "disabled": 0, "llm_first_rules_active": 0}
    llm_first_rule_hashes: set[str] = set()
    try:
        store = assembly.store()
        all_rules = store.list_rules()
        rules["total"] = len(all_rules)
        rules["enabled"] = sum(1 for r in all_rules if r.enabled)
        rules["disabled"] = rules["total"] - rules["enabled"]
        rules["llm_first_rules_active"] = sum(
            1 for r in all_rules if r.enabled and r.matching_mode == "llm_first"
        )
        from content_watch.dedup import compute_rule_hash
        llm_first_rule_hashes = {
            compute_rule_hash(r) for r in all_rules if r.matching_mode == "llm_first"
        }
    except Exception:  # noqa: BLE001
        pass

    # --- sources ---
    sources: dict[str, int] = {"total": 0, "enabled": 0, "with_errors": 0}
    try:
        profile = assembly.sources_profile()
        sources["total"] = len(profile.sources)
        sources["enabled"] = sum(1 for s in profile.sources if s.enabled)
    except Exception:  # noqa: BLE001
        pass

    # --- hits & pushes (direct SQL for efficiency) ---
    now = datetime.now(tz=timezone.utc)
    today = now.strftime("%Y-%m-%d")
    week_ago = (now - timedelta(days=7)).isoformat()

    hits = {"today": 0, "this_week": 0, "total": 0}
    pushes = {"today": 0, "this_week": 0, "total": 0, "failed": 0}
    llm_first_hits_today = 0
    llm_first_skipped_due_to_budget_today = 0
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                """SELECT
                    (SELECT COUNT(*) FROM watch_hits) AS total,
                    (SELECT COUNT(*) FROM watch_hits WHERE first_seen_at >= ?) AS today,
                    (SELECT COUNT(*) FROM watch_hits WHERE first_seen_at >= ?) AS week
                """,
                (today, week_ago),
            ).fetchone()
            if row:
                hits["total"] = int(row[0] or 0)
                hits["today"] = int(row[1] or 0)
                hits["this_week"] = int(row[2] or 0)

            # llm_first hits today: hits from llm_first rules
            if llm_first_rule_hashes:
                placeholders = ",".join("?" for _ in llm_first_rule_hashes)
                row = conn.execute(
                    f"SELECT COUNT(*) FROM watch_hits WHERE rule_id IN ({placeholders}) AND first_seen_at >= ?",
                    (*llm_first_rule_hashes, today),
                ).fetchone()
                llm_first_hits_today = int(row[0]) if row else 0

            # llm_first budget skips today: from audit log
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_audit_log WHERE action = 'llm_first_budget_skip' AND timestamp >= ?",
                (today,),
            ).fetchone()
            llm_first_skipped_due_to_budget_today = int(row[0]) if row else 0

            row = conn.execute(
                """SELECT
                    (SELECT COUNT(*) FROM web_admin_push_log) AS total,
                    (SELECT COUNT(*) FROM web_admin_push_log WHERE timestamp >= ?) AS today,
                    (SELECT COUNT(*) FROM web_admin_push_log WHERE timestamp >= ?) AS week,
                    (SELECT COUNT(*) FROM web_admin_push_log WHERE status = 'failed') AS failed
                """,
                (today, week_ago),
            ).fetchone()
            if row:
                pushes["total"] = int(row[0] or 0)
                pushes["today"] = int(row[1] or 0)
                pushes["this_week"] = int(row[2] or 0)
                pushes["failed"] = int(row[3] or 0)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        logger.warning("Dashboard: SQL query failed (%s)", exc)

    # --- LLM ---
    llm: dict[str, Any] = {"calls_today": 0, "tokens_today": 0, "cache_hit_rate": 0.0, "budget_remaining": None}
    try:
        llm["tokens_today"] = telemetry.daily_token_usage()
        # Count calls today
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_llm_telemetry WHERE timestamp >= ?",
                (today,),
            ).fetchone()
            llm["calls_today"] = int(row[0]) if row else 0
        finally:
            conn.close()
        # Budget
        daily_budget = int(settings_service.get("WATCH_LLM_DAILY_TOKEN_BUDGET"))
        llm["budget_remaining"] = telemetry.budget_remaining(daily_budget)
    except Exception:  # noqa: BLE001
        pass

    return {
        "watch": watch,
        "rules": rules,
        "sources": sources,
        "hits": hits,
        "pushes": pushes,
        "llm": llm,
        "llm_first_hits_today": llm_first_hits_today,
        "llm_first_skipped_due_to_budget_today": llm_first_skipped_due_to_budget_today,
        "autotune_pending_suggestions": _count_pending_autotune(db_path),
        **_recommendation_stats(db_path),
        **_experiment_stats(db_path, settings_service),
    }
