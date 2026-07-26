"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from browser_worker.client import BrowserWorkerClient
from watch_runtime import WatchRuntimeAssembly, WatchRuntimeConfig

from .config import WebAdminConfig, load_config
from .database import init_db
from .middleware.audit import AuditMiddleware
from .routers.admin import router as admin_router
from .routers.auth import router as auth_router
from .routers.autotune import router as autotune_router
from .routers.experiments import router as experiments_router
from .routers.health import router as health_router
from .routers.messages import router as messages_router
from .routers.metrics import router as metrics_router
from .routers.recommendations import router as recommendations_router
from .routers.session import router as session_router
from .routers.watch import router as watch_router
from .routers.watch_tuning import router as watch_tuning_router
from .services.audit_log import AuditLog, AuditLogQueue
from .services.llm_telemetry import LLMTelemetry, TelemetryRecord
from .services.messages import InAppMessageService, SSEBroadcaster
from .services.notifier_service import NotifierService
from .services.push_log import PushLog
from .services.runtime_settings import build_runtime_settings
from .services.settings import SettingsService

logger = logging.getLogger(__name__)

# Cadence of the watch stall check task (R1, 07-26 incident follow-up).
# The alert threshold itself is the hot-reloadable WATCH_STALL_ALERT_MINUTES
# setting; this constant only controls how often it is evaluated.
_STALL_CHECK_INTERVAL_SECONDS = 300


class InAppNotifyChannel:
    """Notifier channel that marks Web Admin in-app delivery as successful.

    The actual DB write/SSE broadcast happens in ``push_log_hook`` after
    ``PushStrategy`` has paired the notifier outcome with concrete hit IDs.
    Keeping this channel no-op avoids coupling ``content_watch`` to Web Admin
    while still allowing in-app notifications to work without webhook/email/IM.
    """

    name = "inapp"

    def is_available(self) -> bool:
        return True

    def send(self, payload) -> None:  # noqa: ANN001 - matches NotifyChannel protocol
        return None


def create_app(config: WebAdminConfig | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    if config is None:
        config = load_config()

    audit_store = AuditLog(db_path=config.db_path)
    audit_log = AuditLogQueue(audit_store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        from ._log_buffer import install_log_handler
        install_log_handler()
        init_db(config)
        audit_log.start()
        # Hot-update settings layer (DB > env > default). Mounted before
        # the watch assembly so subscribers can be wired up below.
        settings_service = SettingsService(db_path=config.db_path)
        app.state.settings = settings_service
        # LLM telemetry recorder (per-call usage / latency / failure mode).
        app.state.llm_telemetry = LLMTelemetry(db_path=config.db_path)
        # Push log + notifier channel manager. Notifier channels are
        # rebuilt on-demand from current settings so credentials can be
        # updated without process restart.
        push_log = PushLog(db_path=config.db_path)
        app.state.push_log = push_log
        notifier_service = NotifierService(settings_service, push_log)
        app.state.notifier_service = notifier_service
        # Audit log surface — middleware enqueues here for every
        # non-readonly request to /admin/* or /watch/*.
        app.state.audit_log = audit_log
        # In-app message center + SSE broadcaster for real-time delivery.
        messages_service = InAppMessageService(db_path=config.db_path)
        sse_broadcaster = SSEBroadcaster()
        app.state.messages = messages_service
        app.state.sse_broadcaster = sse_broadcaster
        # Initialize watch runtime assembly with Web Admin's own profile path.
        # The watch_sources_path enables PUT /watch/sources to persist
        # across restarts; if the file exists, the assembly uses its
        # value and ignores ``sources_raw_override``.
        watch_config = WatchRuntimeConfig(
            db_path=config.db_path,
            watch_profile_path=Path(config.watch_profile_path),
            watch_sources_path=Path(config.watch_sources_path),
            sources_raw_override=config.watch_sources,
            settings_loader=lambda: build_runtime_settings(settings_service),
            enable_semantic_judge=True,
            telemetry_hook=lambda **kw: app.state.llm_telemetry.record(
                TelemetryRecord(**kw)
            ),
            push_log_hook=lambda **kw: _push_log_and_message(
                push_log, messages_service, sse_broadcaster, **kw
            ),
            system_alert_hook=lambda event: _system_alert_message(
                messages_service,
                sse_broadcaster,
                event,
                notifier_service=notifier_service,
            ),
            extra_notify_channels_factory=lambda: [InAppNotifyChannel()],
            audit_hook=lambda **kw: audit_log.record(
                user=kw.pop("user", None),
                role=kw.pop("role", None),
                **kw,
            ),
            browser_worker_client=(
                BrowserWorkerClient(Path(config.browser_worker_socket_path))
                if config.browser_worker_enabled else None
            ),
            browser_worker_socket_path=Path(config.browser_worker_socket_path),
            browser_worker_profile_path=Path(config.browser_worker_profile_path),
        )
        assembly = WatchRuntimeAssembly(watch_config)
        app.state.watch_assembly = assembly
        settings_service.subscribe(
            lambda key, _value: _handle_runtime_setting_change(
                key,
                settings_service=settings_service,
                assembly=assembly,
            )
        )
        # Watch autostart (R3, task 07-26-watch): a web_admin restart used to
        # stop scanning silently until someone hit POST /watch/start.
        await _autostart_watch_service(
            settings_service=settings_service,
            assembly=assembly,
            audit_log=audit_log,
        )
        # Watch stall alerting (R1): an independent lifespan task so the
        # check keeps running even when the watch service itself is the
        # thing that stopped. Startup must never fail because of it.
        stall_task = None
        try:
            stall_task = asyncio.create_task(
                _watch_stall_check_loop(
                    settings_service=settings_service,
                    assembly=assembly,
                    deliver=lambda event: _system_alert_message(
                        messages_service,
                        sse_broadcaster,
                        event,
                        notifier_service=notifier_service,
                    ),
                ),
                name="watch-stall-check",
            )
        except Exception:  # noqa: BLE001 - alerting must not break startup
            logger.warning("watch stall check task failed to start", exc_info=True)
        try:
            yield
        finally:
            if stall_task is not None:
                stall_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await stall_task
            audit_log.shutdown()
            assembly.close()

    app = FastAPI(title="LinuxDo Web Admin", version="0.1.0", lifespan=lifespan)
    app.add_middleware(AuditMiddleware, audit_log=audit_log)
    app.state.config = config
    app.include_router(health_router)
    app.include_router(metrics_router)
    app.include_router(auth_router)
    app.include_router(watch_router)
    app.include_router(watch_tuning_router)
    app.include_router(admin_router)
    app.include_router(autotune_router)
    app.include_router(recommendations_router)
    app.include_router(experiments_router)
    app.include_router(messages_router)
    app.include_router(session_router)

    # --- Frontend static files (production mode) ---
    _mount_frontend(app)

    return app


def _push_log_and_message(
    push_log: PushLog,
    messages_service: "InAppMessageService",
    sse_broadcaster: "SSEBroadcaster",
    **kw,
) -> None:
    """Record push log AND create an in-app message on successful delivery."""
    push_log.record(**kw)
    # Only create in-app message for delivered hits (not test pushes or failures)
    if kw.get("status") == "delivered" and kw.get("hit_id") is not None:
        title = kw.get("payload_title") or "新命中"
        hit_id = kw.get("hit_id")
        link = f"/hits/{hit_id}" if hit_id else None
        if link and messages_service.has_message_for_link(link):
            return
        body = f"命中已推送 (channel: {kw.get('channel', 'unknown')})"
        messages = messages_service.create_broadcast_messages(
            title=title,
            body=body,
            category="hit",
            link=link,
        )
        for username, data in messages.items():
            sse_broadcaster.publish(username, data)


def _system_alert_message(
    messages_service: "InAppMessageService",
    sse_broadcaster: "SSEBroadcaster",
    event,
    notifier_service: "NotifierService | None" = None,
) -> None:
    created = messages_service.create_broadcast_messages(
        title=event.title,
        body=event.body,
        category="system",
        link=None,
    )
    for username, data in created.items():
        sse_broadcaster.publish(username, data)
    # Stall/session-level events additionally fan out to configured external
    # channels. Delivery runs on a daemon thread so the caller (event loop or
    # watch tick) is never blocked; failures are logged and never affect the
    # in-app delivery above.
    if notifier_service is None or not getattr(event, "notify_external", False):
        return

    def _send_external() -> None:
        try:
            notifier_service.send_system_alert(title=event.title, body=event.body)
        except Exception:  # noqa: BLE001 - external notify is best-effort
            logger.warning(
                "system alert external notify failed (title=%r)",
                event.title,
                exc_info=True,
            )

    threading.Thread(
        target=_send_external, name="system-alert-external", daemon=True
    ).start()


async def _autostart_watch_service(
    *,
    settings_service: SettingsService,
    assembly: WatchRuntimeAssembly,
    audit_log: AuditLogQueue,
) -> None:
    """Start the watch scan service on boot when WATCH_AUTOSTART is on (R3).

    Runs after the assembly is ready and before the app starts serving.
    Failures never block startup: ``WatchServiceError`` (e.g. no enabled
    rules) is an expected state and only logged; everything else is logged
    with a traceback.  ``service()`` builds store + runtime with blocking IO,
    hence ``asyncio.to_thread``.  The in-process ``start()`` bypasses
    ``AuditMiddleware`` by design, so a ``user="system"`` audit row is
    recorded explicitly after a successful start.  ``WatchService.start`` is
    idempotent, so racing a manual POST /watch/start is harmless.
    """
    try:
        # Both reads hit sqlite (settings DB / rule store build) — keep the
        # blocking IO off the event loop, same as the start() call below.
        if not bool(await asyncio.to_thread(settings_service.get, "WATCH_AUTOSTART")):
            logger.info("watch autostart disabled (WATCH_AUTOSTART=false)")
            return
        # Mirror WatchService.start's own no-enabled-rules refusal without
        # paying for a full runtime build in empty deployments (store-only
        # check; start() re-validates authoritatively).
        if int(await asyncio.to_thread(assembly.enabled_rule_count) or 0) <= 0:
            logger.info("watch autostart skipped: no enabled rules")
            return
        from content_watch.service import WatchServiceError
    except Exception:  # noqa: BLE001 - startup must never fail because of this
        logger.warning("watch autostart preflight failed", exc_info=True)
        return
    try:
        await asyncio.to_thread(lambda: assembly.service().start())
    except WatchServiceError as exc:
        # Expected refusal states (e.g. rules disabled between checks).
        logger.warning("watch autostart skipped: %s", exc)
        return
    except Exception:  # noqa: BLE001 - startup must never fail because of this
        logger.exception("watch autostart failed; continuing startup")
        return
    audit_log.record(
        user="system",
        role=None,
        method="SYSTEM",
        path="/watch/start",
        target_kind="watch_service",
        target_id=None,
        action="watch.autostart",
        status_code=200,
    )
    logger.info("watch autostart: watch service started")


async def _watch_stall_check_loop(
    *,
    settings_service: SettingsService,
    assembly: WatchRuntimeAssembly,
    deliver,
) -> None:
    """Periodically evaluate watch freshness and raise stall alerts (R1).

    Runs for the whole app lifetime; every round re-reads
    ``WATCH_STALL_ALERT_MINUTES`` so threshold changes (including the
    ``0`` = disable kill switch) apply without restart. The dispatcher
    below owns dedup + cooldown; threshold=1 because the time-based
    stall evaluation is already the threshold.
    """
    try:
        from ai_comment_core.config import cfg
        from watch_runtime.stall_watch import run_stall_check
        from watch_runtime.system_alerts import SystemAlertDispatcher

        dispatcher = SystemAlertDispatcher(
            threshold=1,
            cooldown_seconds=cfg.site_health_alert_cooldown_seconds,
            deliver=deliver,
        )
    except Exception:  # noqa: BLE001 - a dead checker must be loud, not silent
        # Without this guard a prologue failure would kill the task with only
        # a GC-time "exception was never retrieved" note — the exact silent
        # failure mode this checker exists to prevent.
        logger.warning(
            "watch stall check disabled: initialization failed", exc_info=True
        )
        return
    while True:
        try:
            threshold_minutes = int(settings_service.get("WATCH_STALL_ALERT_MINUTES"))
            # First store() call opens SQLite and runs migrations under a
            # threading lock — keep all of that off the event loop.
            store = await asyncio.to_thread(assembly.store)
            await asyncio.to_thread(
                run_stall_check,
                store=store,
                dispatcher=dispatcher,
                threshold_minutes=threshold_minutes,
            )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the loop must survive bad rounds
            logger.warning("watch stall check round failed; retrying", exc_info=True)
        await asyncio.sleep(_STALL_CHECK_INTERVAL_SECONDS)


# Paths that are handled by backend routers and must NOT be served as SPA.
#
# Keep exact "/watch" and "/admin" available for the SPA navigation pages while
# protecting their API subpaths ("/watch/status", "/admin/settings", ...).
# "/api/" is reserved for future backend REST endpoints.
_BACKEND_PATH_PREFIXES = (
    "/auth/",
    "/watch/",
    "/admin/",
    "/health/",
    "/metrics/",
    "/api/",
    "/me/",
)
_BACKEND_EXACT_PATHS = {"/auth", "/health", "/metrics"}
_ADMIN_SPA_PATHS = {
    "/admin/settings",
    "/admin/notifier",
    "/admin/llm",
    "/admin/audit",
    "/admin/autotune",
    "/admin/recommendations",
    "/admin/experiments",
}


def _frontend_dist_path() -> Path:
    return Path(__file__).parent / "frontend" / "dist"


def _is_backend_path(path: str) -> bool:
    return path in _BACKEND_EXACT_PATHS or any(
        path.startswith(prefix) for prefix in _BACKEND_PATH_PREFIXES
    )


def _safe_frontend_file(frontend_dist: Path, url_path: str) -> Path | None:
    """Return a dist file for ``url_path`` without allowing path traversal."""
    relative = url_path.lstrip("/")
    if not relative:
        return None
    root = frontend_dist.resolve()
    candidate = (root / relative).resolve()
    if candidate.is_file() and root in candidate.parents:
        return candidate
    return None


def _mount_frontend(app: FastAPI) -> None:
    """Mount built frontend assets and add SPA history fallback.

    In production the Vite build output lives at web_admin/frontend/dist/.
    If the directory does not exist (dev mode), this is a no-op.
    """
    frontend_dist = _frontend_dist_path()
    if not frontend_dist.is_dir():
        return

    index_html = frontend_dist / "index.html"

    # Mount static assets (JS, CSS, images) under /assets
    assets_dir = frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    # Serve files from dist root (manifest.json, icons, sw.js, etc.)
    @app.get("/manifest.json", include_in_schema=False)
    async def _manifest():
        return FileResponse(frontend_dist / "manifest.json", media_type="application/json")

    @app.get("/sw.js", include_in_schema=False)
    async def _sw():
        return FileResponse(frontend_dist / "sw.js", media_type="application/javascript")

    @app.get("/offline.html", include_in_schema=False)
    async def _offline():
        return FileResponse(frontend_dist / "offline.html", media_type="text/html")

    # Serve icon files
    icons_dir = frontend_dist / "icons"
    if icons_dir.is_dir():
        app.mount("/icons", StaticFiles(directory=str(icons_dir)), name="frontend-icons")

    @app.middleware("http")
    async def _spa_navigation_for_admin_pages(request: Request, call_next):
        """Serve the SPA for browser navigations to admin UI paths.

        Some admin UI routes intentionally share path names with backend API
        endpoints (for example ``/admin/settings``). A direct browser
        navigation sends an HTML Accept header and must bootstrap React instead
        of hitting the JSON API route; fetch/XHR calls keep using the API.
        """
        if request.method == "GET" and request.url.path in _ADMIN_SPA_PATHS:
            accept = request.headers.get("accept", "")
            accepts_html = "text/html" in accept or "application/xhtml+xml" in accept
            if index_html.is_file() and accepts_html:
                return FileResponse(index_html, media_type="text/html")
        return await call_next(request)

    # SPA history fallback via 404 exception handler.
    # This ensures dynamically-added routes (e.g. in tests) are not shadowed.
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(404)
    async def _spa_fallback(request: Request, exc: StarletteHTTPException):
        # Only handle GET requests (not API writes).
        if request.method != "GET":
            return HTMLResponse(status_code=404, content="Not Found")

        path = request.url.path
        # Skip backend API paths.
        if _is_backend_path(path):
            return HTMLResponse(status_code=404, content="Not Found")

        # Serve Vite/PWA root files that are not under /assets or /icons
        # (for example /workbox-*.js and /registerSW.js). Keep this inside
        # the 404 handler so tests or extensions can add routes after app
        # creation without being shadowed by a catch-all route.
        static_file = _safe_frontend_file(frontend_dist, path)
        if static_file is not None:
            return FileResponse(static_file)

        # Check Accept header — only serve SPA for browser navigation.
        accept = request.headers.get("accept", "")
        if "text/html" not in accept and "application/xhtml+xml" not in accept and "*/*" not in accept:
            return HTMLResponse(status_code=404, content="Not Found")
        # Serve index.html for SPA routing
        if index_html.is_file():
            return FileResponse(index_html, media_type="text/html")
        return HTMLResponse(status_code=404, content="Frontend not built")


_SCHEDULE_KEYS = {
    "WATCH_SCAN_INTERVAL_MINUTES",
    "WATCH_BATCH_PUSH_INTERVAL_MINUTES",
}

_RUNTIME_RELOAD_KEYS = {
    "WATCH_MAX_REPLIES_PER_TOPIC",
    "WATCH_DEDUP_COOLDOWN_HOURS",
    "WATCH_SCORE_TITLE_WEIGHT",
    "WATCH_SCORE_BODY_WEIGHT",
    "WATCH_SCORE_REPLY_WEIGHT",
    "WATCH_SCORE_AUTHOR_WEIGHT",
    "WATCH_DOWNGRADE_FAILURE_THRESHOLD",
    "WATCH_DOWNGRADE_RETRY_MINUTES",
    "WATCH_INSTANT_PUSH_SCORE_THRESHOLD",
    "WATCH_GENERIC_KEYWORDS",
    "WATCH_GENERIC_KEYWORD_FLOOR",
    "WATCH_LLM_BATCH_SIZE",
    "WATCH_LLM_CACHE_TTL_HOURS",
    "WATCH_LLM_DAILY_TOKEN_BUDGET",
    "WATCH_LLM_MARGINAL_ONLY",
    "WATCH_LLM_MARGINAL_BAND",
    "WATCH_JUDGE_SYSTEM_PROMPT",
    "WATCH_JUDGE_USER_PROMPT_TEMPLATE",
    "WATCH_EVAL_SAMPLE_LIMIT",
    "AI_BACKEND",
    "AI_MODEL_NAME",
    "AI_TEMPERATURE",
    "AI_TIMEOUT_SECONDS",
    "AI_API_KEY",
    "AI_BASE_URL",
    "GOOGLE_API_KEY",
    "GOOGLE_AI_ENDPOINT",
    "RELEVANCE_THRESHOLD",
    "INTEREST_PROMPT",
    "WECHAT_WEBHOOK",
    "NOTIFY_CHANNEL",
    "WECOM_CORP_ID",
    "WECOM_CORP_SECRET",
    "WECOM_AGENT_ID",
    "WECOM_TO_USER",
    "WECOM_TO_PARTY",
    "WECOM_TO_TAG",
    "WECOM_MESSAGE_TYPE",
    "EMAIL_ENABLED",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_USE_TLS",
    "SMTP_USE_SSL",
    "EMAIL_FROM_ADDRESS",
    "EMAIL_FROM_NAME",
    "ENABLE_SUMMARY_NOTIFICATION",
    "NOTIFICATION_THUMBNAIL_URL",
    "WEB_UI_DOMAIN",
    "WEB_UI_PORT",
}


def _handle_runtime_setting_change(
    key: str,
    *,
    settings_service: SettingsService,
    assembly: WatchRuntimeAssembly,
) -> None:
    if key in _SCHEDULE_KEYS:
        profile = assembly.schedule_load()
        schedule = replace(
            profile.schedule,
            scan_interval_minutes=int(settings_service.get("WATCH_SCAN_INTERVAL_MINUTES")),
            batch_push_interval_minutes=int(
                settings_service.get("WATCH_BATCH_PUSH_INTERVAL_MINUTES")
            ),
        )
        assembly.schedule_save(replace(profile, schedule=schedule))
    if key in _SCHEDULE_KEYS or key in _RUNTIME_RELOAD_KEYS:
        # Update prompt overrides on the config before rebuilding
        if key in {"WATCH_JUDGE_SYSTEM_PROMPT", "WATCH_JUDGE_USER_PROMPT_TEMPLATE"}:
            sys_prompt = str(settings_service.get("WATCH_JUDGE_SYSTEM_PROMPT") or "")
            tpl = str(settings_service.get("WATCH_JUDGE_USER_PROMPT_TEMPLATE") or "")
            assembly._config = replace(
                assembly._config,
                judge_system_prompt=sys_prompt or None,
                judge_user_prompt_template=tpl or None,
            )
        if key in _SCHEDULE_KEYS:
            assembly.reload_runtime()
        else:
            assembly.update_runtime_settings(build_runtime_settings(settings_service))
    # Re-inject experiment service factory after any runtime rebuild (B1)
    _inject_experiment_runtime(assembly, settings_service)


def _inject_experiment_runtime(
    assembly: WatchRuntimeAssembly,
    settings_service: SettingsService,
) -> None:
    """Inject experiment service factory into the runtime dict (B1).

    Called after runtime build/rebuild. The factory is invoked once per
    tick; returns None when WATCH_EXPERIMENTS_ENABLED is off, ensuring
    zero extra DB queries in the disabled path.
    """
    try:
        rt = assembly._runtime
        if rt is None:
            return

        def _factory():
            if not settings_service.get("WATCH_EXPERIMENTS_ENABLED"):
                return None
            from .services.experiments import ExperimentService
            return ExperimentService(db_path=assembly.config.db_path, settings_service=settings_service)

        rt["experiment_service"] = _factory
        rt["experiment_split_seed"] = int(settings_service.get("WATCH_EXPERIMENTS_SPLIT_SEED"))
    except Exception:  # noqa: BLE001
        pass
