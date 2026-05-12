"""Prometheus-compatible metrics endpoint (no prometheus_client dep)."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(request: Request):
    assembly = getattr(request.app.state, "watch_assembly", None)
    db_path = request.app.state.config.db_path

    running = 0
    enabled_count = 0
    sources_enabled = 0
    hits_total = 0
    pushes_total = 0
    calls_total = 0
    tokens_total = 0

    if assembly is not None:
        try:
            from watch_runtime.assembly import WatchRuntimeError
            try:
                snap = assembly.service().snapshot()
                running = 1 if snap.state == "running" else 0
            except WatchRuntimeError:
                pass
            rules = assembly.store().list_rules()
            enabled_count = sum(1 for r in rules if r.enabled)
            profile = assembly.sources_profile()
            sources_enabled = sum(1 for s in profile.sources if s.enabled)
        except Exception:  # noqa: BLE001
            pass

    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute("SELECT COUNT(*) FROM watch_hits").fetchone()
            hits_total = int(row[0]) if row else 0
            row = conn.execute("SELECT COUNT(*) FROM web_admin_push_log").fetchone()
            pushes_total = int(row[0]) if row else 0
            row = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(total_tokens), 0) FROM web_admin_llm_telemetry"
            ).fetchone()
            if row:
                calls_total = int(row[0] or 0)
                tokens_total = int(row[1] or 0)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        logger.warning("Metrics: SQL query failed (%s)", exc)

    lines = [
        f"watch_rules_enabled {enabled_count}",
        f"watch_sources_enabled {sources_enabled}",
        f"watch_running {running}",
        f"watch_hits_total {hits_total}",
        f"watch_pushes_total {pushes_total}",
        f"llm_calls_total {calls_total}",
        f"llm_tokens_total {tokens_total}",
    ]

    # Session metrics
    from ..auth.sessions import SessionStore
    from ..auth import session_metrics as sm

    sessions_active = 0
    try:
        store = SessionStore(db_path)
        sessions_active = store.count_active()
    except Exception:  # noqa: BLE001
        pass

    lines.append(f"web_admin_sessions_active {sessions_active}")
    lines.append(f"web_admin_sessions_created_total {sm.get_sessions_created_total()}")

    for reason, count in sm.get_sessions_revoked_total().items():
        lines.append(f'web_admin_sessions_revoked_total{{reason="{reason}"}} {count}')

    for result, count in sm.get_refresh_attempts_total().items():
        lines.append(f'web_admin_refresh_attempts_total{{result="{result}"}} {count}')

    # Autotune metrics
    try:
        conn = sqlite3.connect(db_path)
        try:
            # Pending gauge
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_autotune_suggestions WHERE status = 'pending'"
            ).fetchone()
            lines.append(f"web_admin_autotune_pending {int(row[0]) if row else 0}")

            # Total by action
            for action_row in conn.execute(
                "SELECT action, COUNT(*) FROM web_admin_autotune_suggestions GROUP BY action"
            ).fetchall():
                lines.append(
                    f'web_admin_autotune_suggestions_total{{action="{action_row[0]}"}} {action_row[1]}'
                )

            # Applied by action
            for action_row in conn.execute(
                "SELECT action, COUNT(*) FROM web_admin_autotune_suggestions WHERE status='applied' GROUP BY action"
            ).fetchall():
                lines.append(
                    f'web_admin_autotune_applied_total{{action="{action_row[0]}"}} {action_row[1]}'
                )

            # Rejected by action
            for action_row in conn.execute(
                "SELECT action, COUNT(*) FROM web_admin_autotune_suggestions WHERE status='rejected' GROUP BY action"
            ).fetchall():
                lines.append(
                    f'web_admin_autotune_rejected_total{{action="{action_row[0]}"}} {action_row[1]}'
                )
        finally:
            conn.close()
    except sqlite3.Error:
        lines.append("web_admin_autotune_pending 0")

    # Recommendation metrics
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'pending'"
            ).fetchone()
            lines.append(f"web_admin_recommendations_pending {int(row[0]) if row else 0}")

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations"
            ).fetchone()
            lines.append(f"web_admin_recommendations_generated_total {int(row[0]) if row else 0}")

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'accepted'"
            ).fetchone()
            lines.append(f"web_admin_recommendations_accepted_total {int(row[0]) if row else 0}")

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_rule_recommendations WHERE status = 'dismissed'"
            ).fetchone()
            lines.append(f"web_admin_recommendations_dismissed_total {int(row[0]) if row else 0}")
        finally:
            conn.close()
    except sqlite3.Error:
        lines.append("web_admin_recommendations_pending 0")
        lines.append("web_admin_recommendations_generated_total 0")
        lines.append("web_admin_recommendations_accepted_total 0")
        lines.append("web_admin_recommendations_dismissed_total 0")

    # Experiment metrics
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments WHERE status = 'running'"
            ).fetchone()
            lines.append(f"web_admin_experiments_running {int(row[0]) if row else 0}")

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments"
            ).fetchone()
            lines.append(f"web_admin_experiments_created_total {int(row[0]) if row else 0}")

            for variant in ("a", "b"):
                row = conn.execute(
                    "SELECT COUNT(*) FROM web_admin_experiments WHERE status = ?",
                    (f"adopted_{variant}",),
                ).fetchone()
                lines.append(f'web_admin_experiments_adopted_total{{variant="{variant}"}} {int(row[0]) if row else 0}')

            row = conn.execute(
                "SELECT COUNT(*) FROM web_admin_experiments WHERE status = 'discarded'"
            ).fetchone()
            lines.append(f"web_admin_experiments_discarded_total {int(row[0]) if row else 0}")

            for variant in ("a", "b"):
                row = conn.execute(
                    "SELECT COUNT(*) FROM web_admin_experiment_exposures WHERE variant = ?",
                    (variant,),
                ).fetchone()
                lines.append(f'web_admin_experiment_exposures_total{{variant="{variant}"}} {int(row[0]) if row else 0}')

            for variant in ("a", "b"):
                row = conn.execute(
                    "SELECT COUNT(*) FROM watch_hits_experiment WHERE variant = ?",
                    (variant,),
                ).fetchone()
                lines.append(f'web_admin_experiment_hits_total{{variant="{variant}"}} {int(row[0]) if row else 0}')
        finally:
            conn.close()
    except sqlite3.Error:
        lines.append("web_admin_experiments_running 0")
        lines.append("web_admin_experiments_created_total 0")
        lines.append('web_admin_experiments_adopted_total{variant="a"} 0')
        lines.append('web_admin_experiments_adopted_total{variant="b"} 0')
        lines.append("web_admin_experiments_discarded_total 0")
        lines.append('web_admin_experiment_exposures_total{variant="a"} 0')
        lines.append('web_admin_experiment_exposures_total{variant="b"} 0')
        lines.append('web_admin_experiment_hits_total{variant="a"} 0')
        lines.append('web_admin_experiment_hits_total{variant="b"} 0')

    return "\n".join(lines) + "\n"
