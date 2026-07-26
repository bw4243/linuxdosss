"""High-level watch runtime assembly.

Wraps store + runtime components + :class:`WatchService` behind a
single object that both GUI and Web Admin consume. Keeps lazy
construction semantics: the store and runtime are created on first
access so transient import errors surface to the caller instead of
blocking process startup.

Typical usage (Web Admin process)::

    config = WatchRuntimeConfig(
        db_path="/srv/linuxdo/web_admin.db",
        watch_profile_path=Path("/srv/linuxdo/watch_profile.json"),
    )
    assembly = WatchRuntimeAssembly(config)
    service = assembly.service()
    service.start()

GUI keeps its existing façade and delegates the heavy lifting here.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from ai_comment_core.config import cfg

logger = logging.getLogger(__name__)


def _emit_session_alert(runtime: dict, action: Any) -> None:
    """Route session guard outcomes through the system alert dispatcher (R3).

    ``alert_worker`` / ``alert_auth`` used to be logger.warning-only, so a
    dead worker or expired auth was invisible to users. Events reuse the
    runtime's existing :class:`SystemAlertDispatcher` (site_health threshold
    + cooldown) and are marked ``notify_external`` so they also reach the
    configured external channels. A per-category streak dict feeds the
    dispatcher threshold; only a healthy probe (category ``ok``) resets
    streaks and lets the dispatcher emit its recovery events.

    R2 (task 07-26-watch): streaks are kept per category. The old code
    stored a single-entry dict, so alternating ``worker_unavailable`` /
    ``auth_expired`` probes cleared each other's count and the threshold
    was never reached — a permanently degraded session never alerted.
    Non-alert, non-ok outcomes (e.g. ``enqueue_warmup``) leave streaks
    untouched for the same reason.
    """
    dispatcher = runtime.get("system_alert_dispatcher")
    if dispatcher is None:
        return
    from .system_alerts import SystemAlertEvent

    kind = str(getattr(action, "kind", "") or "")
    category = str(getattr(action, "category", "") or "unknown")
    detail = str(getattr(action, "detail", "") or "")
    streaks: dict = dict(runtime.get("_session_alert_streaks") or {})
    if kind in ("alert_worker", "alert_auth"):
        streak = int(streaks.get(category, 0)) + 1
        streaks[category] = streak
        runtime["_session_alert_streaks"] = streaks
        dispatcher.maybe_alert(
            SystemAlertEvent(
                component="session",
                key=category,
                status="degraded",
                category=category,
                detail=detail,
                consecutive_failures=streak,
                notify_external=True,
            )
        )
        return
    if category != "ok":
        return
    if streaks:
        runtime["_session_alert_streaks"] = {}
    for key in ("worker_unavailable", "auth_expired"):
        dispatcher.maybe_alert(
            SystemAlertEvent(
                component="session",
                key=key,
                status="ok",
                category="ok",
                detail="session healthy",
                consecutive_failures=0,
                notify_external=True,
            )
        )


class WatchRuntimeError(RuntimeError):
    """Raised when the runtime fails to initialize.

    The message is user-facing (surfaced in GUI status panel / Web
    Admin error response) so callers do not need to wrap it again.
    """


@dataclass
class WatchRuntimeConfig:
    """Configuration for a :class:`WatchRuntimeAssembly` instance.

    Attributes:
        db_path: SQLite path for the watch tables. GUI points at the
            existing ``ai_comment_core`` DB; Web Admin uses its own
            isolated file.
        watch_profile_path: JSON file that persists the scheduling
            profile (``scan_interval_minutes`` etc.).
        settings_loader: Callable returning the resolved settings
            object. Defaults to
            :func:`ai_comment_core.settings.get_settings`. Tests can
            inject a fake.
        sources_raw_override: Optional override string. When provided,
            it wins over ``settings.monitoring.monitor_sources_raw``.
            Useful for server-side configuration where sources come
            from the Web Admin UI rather than env vars.
        migrations_dir: Passed through to :class:`WatchStore` so a
            caller running from a non-standard working directory can
            still find the migration SQL files.
        debug_titles_provider: Callable returning ``True`` when the
            debug titles log line should fire. GUI wires it to the
            checkbox; Web Admin leaves the default (always False).
        enable_semantic_judge: Set to ``False`` in minimal environments
            (e.g. unit tests, trimmed-down Web Admin containers) to
            skip LLM judge wiring.
        extra_notify_channels_factory: Optional factory for caller-owned
            notification channels. Web Admin uses this to add an in-app
            channel without making ``content_watch`` depend on Web Admin.
        browser_worker_socket_path / browser_worker_profile_path: Optional
            explicit paths for session health and recovery.  Supplying these
            alongside ``browser_worker_client`` keeps collection, Session
            Health, and the recovery guard on the same Worker instance.
    """

    db_path: str
    watch_profile_path: Path
    settings_loader: Optional[Callable[[], Any]] = None
    sources_raw_override: Optional[str] = None
    watch_sources_path: Optional[Path] = None
    migrations_dir: Optional[str] = None
    debug_titles_provider: Callable[[], bool] = field(
        default=lambda: False
    )
    enable_semantic_judge: bool = True
    telemetry_hook: Optional[Callable[..., None]] = None
    push_log_hook: Optional[Callable[..., None]] = None
    audit_hook: Optional[Callable[..., None]] = None
    system_alert_hook: Optional[Callable[[Any], None]] = None
    extra_notify_channels_factory: Optional[Callable[[], list[Any]]] = None
    judge_system_prompt: Optional[str] = None
    judge_user_prompt_template: Optional[str] = None
    browser_worker_client: Optional[Any] = None
    browser_worker_socket_path: Optional[Path] = None
    browser_worker_profile_path: Optional[Path] = None


class WatchRuntimeAssembly:
    """Shared watch runtime assembly object.

    Holds lazy references to the :class:`WatchStore`, the runtime
    component dict, and a :class:`WatchService`. Calling :meth:`close`
    tears everything down cleanly.

    Thread-safety: construction is cheap and never touches IO. The
    lazy accessors guard state with a single lock so simultaneous
    access from (e.g.) the Web Admin HTTP layer and the background
    service thread does not race on first construction.
    """

    def __init__(self, config: WatchRuntimeConfig) -> None:
        if config is None:
            raise WatchRuntimeError("WatchRuntimeConfig is required")
        if not str(config.db_path or "").strip():
            raise WatchRuntimeError(
                "WatchRuntimeConfig.db_path must be a non-empty string"
            )
        if config.watch_profile_path is None:
            raise WatchRuntimeError(
                "WatchRuntimeConfig.watch_profile_path is required"
            )
        # If a persistent sources file is configured and readable, it
        # wins over any constructor-provided override. The Web Admin
        # process relies on this so PUT /watch/sources survives a
        # process restart; the GUI passes ``watch_sources_path=None``
        # and is unaffected.
        if config.watch_sources_path is not None:
            from .sources_store import load_sources_profile

            persisted_profile = load_sources_profile(config.watch_sources_path)
            if persisted_profile is not None:
                from dataclasses import replace as _replace

                config = _replace(
                    config,
                    sources_raw_override=persisted_profile.enabled_raw(),
                )
        self._config = config
        self._lock = threading.Lock()
        self._store: Any = None
        self._runtime: Optional[dict] = None
        self._service: Any = None
        self._last_error: Optional[str] = None
        self._last_reload_at: Optional[str] = None

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    @property
    def config(self) -> WatchRuntimeConfig:
        return self._config

    @property
    def last_error(self) -> Optional[str]:
        """User-facing message describing the most recent init failure."""
        return self._last_error

    def health_snapshot(self) -> dict:
        try:
            runtime = self.runtime()
        except Exception:  # noqa: BLE001
            runtime = {}
        from .ticks import get_watch_health_snapshot

        payload = get_watch_health_snapshot(runtime)
        payload.setdefault("scheduler", {})
        payload["scheduler"]["last_reload_at"] = self._last_reload_at
        return payload

    # ------------------------------------------------------------------
    # Lazy accessors
    # ------------------------------------------------------------------

    def store(self) -> Any:
        """Return the :class:`WatchStore`, creating it on first call."""
        with self._lock:
            if self._store is not None:
                return self._store
            try:
                from content_watch.store import WatchStore
            except Exception as exc:  # noqa: BLE001
                self._last_error = f"content_watch store 导入失败：{exc}"
                raise WatchRuntimeError(self._last_error) from exc
            try:
                store = WatchStore(
                    self._config.db_path,
                    migrations_dir=self._config.migrations_dir,
                )
            except Exception as exc:  # noqa: BLE001
                self._last_error = f"内容监控存储初始化失败：{exc}"
                raise WatchRuntimeError(self._last_error) from exc
            self._store = store
            return store

    def runtime(self) -> dict:
        """Return the runtime component mapping, creating it on first call."""
        with self._lock:
            if self._runtime is not None:
                return self._runtime
        store = self.store()
        settings = self._load_settings()
        sources_profile = self.sources_profile()
        # Build outside the lock: builder uses blocking IO (network
        # imports, dedup rehydrate) that we do not want serialized
        # against snapshot() calls.
        try:
            from .builder import build_watch_runtime

            runtime = build_watch_runtime(
                store,
                settings=settings,
                raw_sources=self._config.sources_raw_override,
                source_profile=sources_profile,
                enable_semantic_judge=self._config.enable_semantic_judge,
                telemetry_hook=self._config.telemetry_hook,
                push_log_hook=self._config.push_log_hook,
                audit_hook=self._config.audit_hook,
                extra_notify_channels=self._extra_notify_channels(),
                browser_worker_client=self._config.browser_worker_client,
            )
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"内容监控运行时初始化失败：{exc}"
            raise WatchRuntimeError(self._last_error) from exc
        if self._config.system_alert_hook is not None:
            from .system_alerts import SystemAlertDispatcher

            runtime["system_alert_dispatcher"] = SystemAlertDispatcher(
                threshold=cfg.site_health_alert_threshold,
                cooldown_seconds=cfg.site_health_alert_cooldown_seconds,
                deliver=self._config.system_alert_hook,
            )
        with self._lock:
            if self._runtime is None:
                self._runtime = runtime
            return self._runtime

    def service(self) -> Any:
        """Return the :class:`WatchService`, creating it on first call.

        The service binds scan/push tick callbacks that route through
        :mod:`watch_runtime.ticks` using the assembly's store and
        runtime. Callers should ``start()`` the returned service;
        construction itself does not spin up any background thread.
        """
        with self._lock:
            if self._service is not None:
                return self._service
        # Pre-build the runtime; errors bubble to caller.
        runtime = self.runtime()
        store = self.store()

        try:
            from content_watch.service import WatchService
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"内容监控服务导入失败：{exc}"
            raise WatchRuntimeError(self._last_error) from exc

        service_ref: dict = {"service": None}

        async def _scan_tick() -> None:
            from .ticks import run_scan_tick

            await run_scan_tick(
                runtime=runtime,
                store=store,
                service_provider=lambda: service_ref["service"],
                debug_titles=self._config.debug_titles_provider,
            )

        async def _cdkey_scan_tick() -> None:
            from .cdkey_tick import run_cdkey_scan_tick

            await run_cdkey_scan_tick(
                runtime=runtime,
                store=store,
            )

        async def _cdkey_claim_tick() -> None:
            from .cdkey_tick import run_cdkey_claim_tick

            await run_cdkey_claim_tick(
                runtime=runtime,
                store=store,
            )

        # Single-flight background CF recovery state (process-local).
        recovery_state = runtime.setdefault(
            "_session_recovery_state",
            __import__("watch_runtime.session_guard", fromlist=["BackgroundRecoveryState"]).BackgroundRecoveryState(),
        )

        async def _run_session_guard_probe() -> None:
            """Build health in a worker thread, then act on the watch loop."""
            try:
                import asyncio
                from pathlib import Path

                from web_admin.services.session_health import SessionHealthService, default_paths
                from .session_guard import (
                    decide_recovery,
                    schedule_background_cf_recovery,
                    should_start_background_recovery,
                )

                root = Path(__file__).resolve().parent.parent
                paths = default_paths(root)
                worker_socket_path = (
                    Path(self._config.browser_worker_socket_path)
                    if self._config.browser_worker_socket_path is not None
                    else paths["worker_socket_path"]
                )
                worker_profile_path = (
                    Path(self._config.browser_worker_profile_path)
                    if self._config.browser_worker_profile_path is not None
                    else paths["worker_profile_path"]
                )
                # ``default_paths`` honors USER_DATA_DIR_PATH and otherwise
                # points to this checkout's dev cookie location.
                api_path = paths["api_cookie_path"]
                def _build_health():
                    return SessionHealthService(
                        api_cookie_path=api_path,
                        browser_cookie_path=paths["browser_cookie_path"],
                        worker_socket_path=worker_socket_path,
                        worker_profile_path=worker_profile_path,
                        include_online_by_default=True,
                    ).build(include_online=True)

                # Worker probe / CF checks may wait tens of seconds.  A watch
                # scan must not be delayed by that diagnostic path.
                health = await asyncio.to_thread(_build_health)
                action = decide_recovery(health)
                runtime["session_health"] = health.to_dict()
                runtime["session_recovery_action"] = {
                    "kind": action.kind,
                    "category": action.category,
                    "detail": action.detail,
                    "background_running": bool(getattr(recovery_state, "running", False)),
                    "last_recovery_result": getattr(recovery_state, "last_result", "") or "",
                    "last_recovery_error": getattr(recovery_state, "last_error", "") or "",
                }
                try:
                    _emit_session_alert(runtime, action)
                except Exception:  # noqa: BLE001 - alerting must not break the probe
                    logger.debug("session guard: alert emission failed", exc_info=True)
                if action.kind == "alert_auth":
                    logger.warning(
                        "session guard: forum auth not ready (%s): %s",
                        action.category,
                        action.detail,
                    )
                elif action.kind == "alert_worker":
                    logger.warning(
                        "session guard: worker unavailable (%s): %s",
                        action.category,
                        action.detail,
                    )
                elif action.kind == "enqueue_warmup":
                    sock = worker_socket_path
                    started = False
                    if sock.exists() and should_start_background_recovery(action, recovery_state):
                        try:
                            loop = asyncio.get_running_loop()
                            started = schedule_background_cf_recovery(
                                loop=loop,
                                state=recovery_state,
                                worker_socket_path=sock,
                                api_cookie_path=api_path,
                            )
                        except Exception:  # noqa: BLE001
                            logger.debug("session guard: schedule recovery failed", exc_info=True)
                    if started:
                        logger.warning(
                            "session guard: CF not ready; scheduled background ensure_cf+export (%s): %s",
                            action.category,
                            action.detail,
                        )
                    else:
                        logger.warning(
                            "session guard: CF not ready; recovery not scheduled "
                            "(running/cooldown/no socket) (%s): %s",
                            action.category,
                            action.detail,
                        )
            except Exception:  # noqa: BLE001 - guard must never break scans
                logger.debug("session guard tick failed", exc_info=True)

        async def _session_guard_tick() -> None:
            """Schedule at most one background health probe and return promptly."""
            import asyncio

            active = runtime.get("_session_guard_probe_task")
            if active is not None and not active.done():
                return

            task = asyncio.create_task(_run_session_guard_probe())
            runtime["_session_guard_probe_task"] = task

            def _clear_finished(completed: asyncio.Task) -> None:
                if runtime.get("_session_guard_probe_task") is completed:
                    runtime.pop("_session_guard_probe_task", None)

            task.add_done_callback(_clear_finished)

        async def _combined_scan_tick() -> None:
            errors = []
            try:
                await _session_guard_tick()
            except Exception:  # noqa: BLE001
                logger.debug("session guard wrapper failed", exc_info=True)
            try:
                await _scan_tick()
            except Exception as exc:  # noqa: BLE001 - keep CDKey task independent
                errors.append(exc)
            try:
                await _cdkey_scan_tick()
            except Exception as exc:  # noqa: BLE001 - surface after both attempts
                errors.append(exc)
            try:
                await _cdkey_claim_tick()
            except Exception as exc:  # noqa: BLE001 - surface after all attempts
                errors.append(exc)
            if errors:
                raise RuntimeError("; ".join(str(exc) for exc in errors)) from errors[0]

        def _push_tick() -> None:
            from .ticks import run_push_tick

            run_push_tick(
                runtime=runtime,
                store=store,
                service_provider=lambda: service_ref["service"],
            )

        service = WatchService(
            schedule_provider=self.schedule_load,
            enabled_rule_count_provider=self.enabled_rule_count,
            scan_callback=_combined_scan_tick,
            push_callback=_push_tick,
        )
        service_ref["service"] = service
        with self._lock:
            if self._service is None:
                self._service = service
                self._last_error = None
            return self._service

    def enabled_rule_count(self) -> int:
        """Return enabled keyword-rule count plus enabled built-in monitors."""
        try:
            store = self.store()
        except WatchRuntimeError:
            return 0
        try:
            rules = store.list_rules()
            normal_count = sum(1 for rule in rules if getattr(rule, "enabled", False))
            cdkey_enabled = bool(store.get_cdkey_settings().get("enabled", False))
            return normal_count + (1 if cdkey_enabled else 0)
        except Exception:  # noqa: BLE001
            return 0

    async def run_dry_run_scan(self) -> dict:
        """Run one isolated keyword scan without starting the scheduler.

        The dry-run path exercises the same collector/rule/pipeline/LLM
        components as a normal keyword scan, but routes persistence and
        push dispatch through in-memory no-op adapters so it cannot
        create pending hits or send notifications.
        """
        runtime = self.runtime()
        store = self.store()
        from .ticks import run_scan_dry_run_tick

        return await run_scan_dry_run_tick(
            runtime=runtime,
            store=store,
            service_provider=lambda: None,
            debug_titles=self._config.debug_titles_provider,
        )

    # ------------------------------------------------------------------
    # Profile / schedule helpers (replace the GUI schedule accessors)
    # ------------------------------------------------------------------

    def schedule_load(self) -> Any:
        """Load the watch profile, returning defaults on any error."""
        try:
            from content_watch.watch_profile import load_watch_profile

            return load_watch_profile(self._config.watch_profile_path)
        except Exception:  # noqa: BLE001
            from content_watch.watch_profile import DEFAULT_PROFILE

            return DEFAULT_PROFILE

    def schedule_save(self, profile: Any) -> Any:
        """Persist the supplied watch profile atomically."""
        from content_watch.watch_profile import save_watch_profile

        return save_watch_profile(profile, self._config.watch_profile_path)

    def sources_profile(self) -> Any:
        """Return normalized source profile for Web Admin-managed sources."""
        if self._config.watch_sources_path is not None:
            from .sources_store import load_sources_profile, profile_from_raw

            persisted = load_sources_profile(self._config.watch_sources_path)
            if persisted is not None:
                return persisted
            return profile_from_raw(self._config.sources_raw_override)
        from .sources_store import profile_from_raw

        return profile_from_raw(self._config.sources_raw_override)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def update_sources(self, raw_sources: str) -> None:
        """Update the sources override and rebuild the runtime.

        If the assembly was constructed with a ``watch_sources_path``,
        the new value is persisted there atomically before the cached
        runtime + service are torn down. Subsequent process restarts
        will pick up the persisted value via :meth:`__init__`.
        """
        from dataclasses import replace as _replace

        if self._config.watch_sources_path is not None:
            from .sources_store import save_sources_config

            save_sources_config(self._config.watch_sources_path, raw_sources)
        self._config = _replace(self._config, sources_raw_override=raw_sources)
        self._rebuild_runtime()

    def update_sources_profile(self, profile: Any) -> None:
        """Persist a schema-v2 source profile and rebuild the runtime."""
        from dataclasses import replace as _replace
        from .sources_store import save_sources_profile

        raw_sources = profile.enabled_raw()
        if self._config.watch_sources_path is not None:
            save_sources_profile(self._config.watch_sources_path, profile)
        self._config = _replace(self._config, sources_raw_override=raw_sources)
        self._rebuild_runtime()

    def _rebuild_runtime(self) -> None:
        """Tear down cached runtime and service so they are rebuilt on next access."""
        with self._lock:
            service = self._service
            self._service = None
            self._runtime = None
        if service is not None:
            try:
                service.stop()
            except Exception:  # noqa: BLE001
                logger.debug("rebuild_runtime: service stop failed (ok)")

    def reload_runtime(self) -> None:
        """Rebuild runtime components and preserve the running state.

        Settings hot-reload calls this after writing a DB override.  If
        watch was running, it is restarted so the new settings are
        reflected in scanner / dedup / push / semantic judge instances.
        """
        try:
            service = self._service
            was_running = bool(service and service.is_running())
        except Exception:  # noqa: BLE001
            was_running = False
        self._rebuild_runtime()
        if was_running:
            self.service().start()
        from datetime import datetime, timezone

        self._last_reload_at = datetime.now(tz=timezone.utc).isoformat()

    def update_runtime_settings(self, settings: Any) -> bool:
        """Apply a settings snapshot to the cached runtime in place.

        Returns ``False`` when the runtime has not been constructed yet;
        the next :meth:`runtime` call will naturally use the new loader
        snapshot.  The running :class:`WatchService` is not stopped, so
        existing tick callbacks keep their runtime dict and see updated
        components on subsequent scans / pushes.
        """
        if settings is None:
            raise WatchRuntimeError("settings snapshot is required")
        with self._lock:
            runtime = self._runtime
        if runtime is None:
            return False
        try:
            self._apply_runtime_settings(runtime, settings)
            self._last_error = None
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"内容监控运行时热更新失败：{exc}"
            raise WatchRuntimeError(self._last_error) from exc
        return True

    def close(self) -> None:
        """Stop the service (if running) and close the store."""
        with self._lock:
            service = self._service
            store = self._store
            self._service = None
            self._runtime = None
            self._store = None
        if service is not None:
            try:
                service.stop()
            except Exception:  # noqa: BLE001
                logger.exception("WatchRuntimeAssembly.close: service stop failed")
        if store is not None:
            try:
                store.close()
            except Exception:  # noqa: BLE001
                logger.exception("WatchRuntimeAssembly.close: store close failed")

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _load_settings(self) -> Any:
        loader = self._config.settings_loader
        if loader is None:
            try:
                from ai_comment_core.settings import get_settings

                loader = get_settings
            except Exception as exc:  # noqa: BLE001
                self._last_error = f"内容监控配置导入失败：{exc}"
                raise WatchRuntimeError(self._last_error) from exc
        try:
            return loader()
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"内容监控配置加载失败：{exc}"
            raise WatchRuntimeError(self._last_error) from exc

    def _apply_runtime_settings(self, runtime: dict, settings: Any) -> None:
        watch_settings = settings.watch

        for key in ("scanner", "pipeline", "dedup"):
            component = runtime.get(key)
            updater = getattr(component, "update_settings", None)
            if callable(updater):
                updater(watch_settings)

        push_strategy = runtime.get("push_strategy")
        updater = getattr(push_strategy, "update_settings", None)
        if callable(updater):
            updater(watch_settings)

        channels = [
            *self._build_notifier_channels(settings),
            *self._extra_notify_channels(),
        ]
        notifier = runtime.get("notifier")
        channel_updater = getattr(notifier, "update_channels", None)
        if callable(channel_updater):
            channel_updater(channels)
        else:
            from content_watch.notifier import Notifier

            notifier = Notifier(channels)
        runtime["notifier"] = notifier
        notifier_updater = getattr(push_strategy, "update_notifier", None)
        if callable(notifier_updater):
            notifier_updater(notifier)

        self._update_semantic_judge(runtime, settings)
        runtime["settings"] = settings
        runtime["watch_settings"] = watch_settings

    @staticmethod
    def _build_notifier_channels(settings: Any) -> Any:
        from content_watch.notifier import build_channels_from_settings

        return build_channels_from_settings(settings.publisher)

    def _extra_notify_channels(self) -> list[Any]:
        factory = self._config.extra_notify_channels_factory
        if factory is None:
            return []
        return list(factory())

    def _update_semantic_judge(self, runtime: dict, settings: Any) -> None:
        threshold = float(
            getattr(settings.ai_reply, "relevance_threshold", 0.0) or 0.0
        )
        runtime["marginal_only"] = bool(
            getattr(settings.watch, "llm_marginal_only", False)
        )
        runtime["marginal_band"] = float(
            getattr(settings.watch, "llm_marginal_band", 2.0)
        )
        runtime["relevance_threshold"] = threshold

        if not self._config.enable_semantic_judge:
            runtime["semantic_judge"] = None
            return

        if threshold <= 0:
            runtime["semantic_judge"] = None
            return

        try:
            from ai_comment_core.ai.factory import build_ai_service_from_settings
            from content_watch.semantic import (
                ContentSemanticJudge,
                DEFAULT_SYSTEM_PROMPT,
                DEFAULT_USER_PROMPT_TEMPLATE,
            )
            from watch_runtime.builder import _build_budget_checker, _build_llm_cache

            ai_service = build_ai_service_from_settings(settings)
        except Exception as exc:  # noqa: BLE001
            logger.warning("watch runtime: semantic judge hot-update unavailable: %s", exc)
            runtime["semantic_judge"] = None
            return

        system_prompt = (
            getattr(settings.watch, "judge_system_prompt", None)
            or DEFAULT_SYSTEM_PROMPT
        )
        user_prompt_template = (
            getattr(settings.watch, "judge_user_prompt_template", None)
            or DEFAULT_USER_PROMPT_TEMPLATE
        )
        store = self.store()
        cache = _build_llm_cache(store, settings.watch)
        budget_checker = _build_budget_checker(store, settings.watch)

        existing = runtime.get("semantic_judge")
        reconfigure = getattr(existing, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(
                ai_service=ai_service,
                relevance_threshold=threshold,
                max_replies=getattr(settings.watch, "max_replies_per_topic", None),
                cache=cache,
                budget_checker=budget_checker,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt_template,
            )
            runtime["semantic_judge"] = existing
            return
        runtime["semantic_judge"] = ContentSemanticJudge(
            ai_service,
            relevance_threshold=threshold,
            max_replies=getattr(settings.watch, "max_replies_per_topic", 3),
            telemetry_hook=self._config.telemetry_hook,
            cache=cache,
            budget_checker=budget_checker,
            system_prompt=system_prompt,
            user_prompt_template=user_prompt_template,
        )


__all__ = [
    "WatchRuntimeAssembly",
    "WatchRuntimeConfig",
    "WatchRuntimeError",
]
