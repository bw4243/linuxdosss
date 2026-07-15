"""Periodic session probe policy for watch runtime (non-blocking)."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Default cooldown between background CF recovery attempts.
DEFAULT_RECOVERY_COOLDOWN_SECONDS = 300
DEFAULT_CF_RECOVERY_DEADLINE_MS = 600_000


@dataclass(frozen=True)
class RecoveryAction:
    kind: str  # none|enqueue_warmup|alert_auth|alert_worker
    category: str
    detail: str


@dataclass
class BackgroundRecoveryState:
    running: bool = False
    last_started: float = 0.0
    last_finished: float = 0.0
    last_result: str = ""
    last_error: str = ""


def decide_recovery(health: Any) -> RecoveryAction:
    """Map SessionHealth-like object/dict to a recovery action.

    Does not perform I/O. Runtime wires actions with short timeouts.
    """
    if isinstance(health, dict):
        online = health.get("online") or {}
        worker = health.get("worker") or {}
        category = str(online.get("category") or "unknown")
        detail = str(online.get("detail") or "")
        socket_ok = bool(worker.get("socket_ok"))
        forum_auth = bool(online.get("forum_auth_ready"))
        cf_ready = bool(online.get("cf_ready"))
    else:
        online = getattr(health, "online", None)
        worker = getattr(health, "worker", None)
        category = str(getattr(online, "category", "unknown"))
        detail = str(getattr(online, "detail", "") or "")
        socket_ok = bool(getattr(worker, "socket_ok", False))
        forum_auth = bool(getattr(online, "forum_auth_ready", False))
        cf_ready = bool(getattr(online, "cf_ready", False))

    if not socket_ok or category == "worker_unavailable":
        return RecoveryAction(
            kind="alert_worker",
            category="worker_unavailable",
            detail=detail or "browser worker unavailable",
        )
    if category == "challenge_required" or (not cf_ready and not forum_auth):
        return RecoveryAction(
            kind="enqueue_warmup",
            category="challenge_required",
            detail=detail or "cf not ready",
        )
    if category == "auth_expired" or not forum_auth:
        return RecoveryAction(
            kind="alert_auth",
            category="auth_expired",
            detail=detail or "forum auth expired",
        )
    if category == "ok" and forum_auth:
        return RecoveryAction(kind="none", category="ok", detail="healthy")
    return RecoveryAction(kind="none", category=category, detail=detail or category)


def should_start_background_recovery(
    action: RecoveryAction,
    state: BackgroundRecoveryState,
    *,
    now: Optional[float] = None,
    cooldown_seconds: float = DEFAULT_RECOVERY_COOLDOWN_SECONDS,
) -> bool:
    """Whether to spawn a non-blocking CF recovery task."""
    if action.kind != "enqueue_warmup":
        return False
    if state.running:
        return False
    ts = time.time() if now is None else now
    if state.last_started and (ts - state.last_started) < float(cooldown_seconds):
        return False
    return True


async def run_cf_recovery(
    *,
    worker_socket_path: Path,
    api_cookie_path: Path,
    deadline_ms: int = DEFAULT_CF_RECOVERY_DEADLINE_MS,
) -> dict[str, Any]:
    """Call worker ensure_cf then export cookies into API cookies.json.

    Safe to run as a background task. Never logs cookie values.
    """
    from browser_worker.client import BrowserWorkerClient
    from browser_worker.models import WorkerRequest
    from web_admin.services.cookie_store import atomic_write_cookies

    client = BrowserWorkerClient(Path(worker_socket_path))
    ensure = await client.call(
        WorkerRequest(
            id=str(uuid.uuid4()),
            method="ensure_cf",
            deadline_ms=deadline_ms,
            payload={},
        )
    )
    if not ensure.ok:
        detail = ensure.error.detail if ensure.error else "ensure_cf failed"
        category = ensure.error.category.value if ensure.error else "challenge_required"
        logger.warning("cf recovery: ensure_cf failed category=%s detail=%s", category, detail)
        return {
            "success": False,
            "stage": "ensure_cf",
            "category": category,
            "detail": detail,
        }

    export = await client.call(
        WorkerRequest(
            id=str(uuid.uuid4()),
            method="export_cookies",
            deadline_ms=min(deadline_ms, 30_000),
            payload={},
        )
    )
    if not export.ok or not export.result:
        detail = export.error.detail if export.error else "export_cookies failed"
        category = export.error.category.value if export.error else "worker_unavailable"
        logger.warning("cf recovery: export failed category=%s detail=%s", category, detail)
        return {
            "success": False,
            "stage": "export_cookies",
            "category": category,
            "detail": detail,
            "ensure": dict(ensure.result or {}),
        }

    cookies = export.result.get("cookies") or {}
    if not isinstance(cookies, dict) or not cookies:
        return {
            "success": False,
            "stage": "export_cookies",
            "category": "internal",
            "detail": "export returned empty cookies",
        }

    has_cf = bool(cookies.get("cf_clearance"))
    has_auth = bool(cookies.get("_t") and cookies.get("_forum_session"))
    if not has_cf:
        logger.warning(
            "cf recovery: Worker export missing cf_clearance count=%s has_auth=%s",
            len(cookies),
            has_auth,
        )
        return {
            "success": False,
            "stage": "export_cookies",
            "category": "challenge_required",
            "detail": "worker export missing cf_clearance",
            "cookie_names": sorted(str(name) for name in cookies),
            "has_cf": False,
            "has_auth": has_auth,
            "ensure": {
                "cf_ready": bool((ensure.result or {}).get("cf_ready")),
                "cookie_names": list((ensure.result or {}).get("cookie_names") or []),
            },
        }

    names = atomic_write_cookies(Path(api_cookie_path), cookies)
    logger.info(
        "cf recovery: exported cookies count=%s has_cf=%s has_auth=%s",
        len(names),
        has_cf,
        has_auth,
    )
    return {
        "success": True,
        "stage": "done",
        "category": "ok",
        "detail": "cf ready and cookies exported",
        "cookie_names": names,
        "has_cf": has_cf,
        "has_auth": has_auth,
        "ensure": {
            "cf_ready": bool((ensure.result or {}).get("cf_ready")),
            "cookie_names": list((ensure.result or {}).get("cookie_names") or []),
        },
    }


def schedule_background_cf_recovery(
    *,
    loop: asyncio.AbstractEventLoop,
    state: BackgroundRecoveryState,
    worker_socket_path: Path,
    api_cookie_path: Path,
    cooldown_seconds: float = DEFAULT_RECOVERY_COOLDOWN_SECONDS,
) -> bool:
    """Schedule run_cf_recovery if cooldown allows. Returns True if scheduled."""
    action = RecoveryAction(
        kind="enqueue_warmup",
        category="challenge_required",
        detail="scheduled",
    )
    if not should_start_background_recovery(
        action, state, cooldown_seconds=cooldown_seconds
    ):
        return False

    state.running = True
    state.last_started = time.time()
    state.last_error = ""

    async def _runner() -> None:
        try:
            result = await run_cf_recovery(
                worker_socket_path=worker_socket_path,
                api_cookie_path=api_cookie_path,
            )
            state.last_result = str(result.get("detail") or result.get("stage") or "")
            if not result.get("success"):
                state.last_error = state.last_result
        except Exception as exc:  # noqa: BLE001
            state.last_error = f"{type(exc).__name__}"
            logger.exception("cf recovery background task failed")
        finally:
            state.running = False
            state.last_finished = time.time()

    loop.create_task(_runner())
    return True
