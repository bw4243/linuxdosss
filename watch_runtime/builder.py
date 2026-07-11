"""Low-level watch runtime builder.

Produces the dict of runtime components previously built inside
``linux_do_gui._watch_runtime_get``. The factory is intentionally
decoupled from the GUI: it only needs a :class:`WatchStore` instance
and a pre-loaded settings object, so any entry point (GUI, Web Admin,
CLI smoke-test) can call it.

The returned mapping is the same shape used by
:func:`watch_runtime.ticks.run_scan_tick` / :func:`run_push_tick`.
Keeping it a plain dict (rather than a dataclass) preserves
compatibility with the pre-existing scan/push logic and keeps the
migration patch small.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional, Sequence, TypedDict

from content_watch.store import WatchStore

logger = logging.getLogger(__name__)


class WatchRuntimeComponents(TypedDict, total=False):
    """Shape of the runtime component mapping.

    Typed only for documentation / IDE help; the scan/push tick
    functions treat it as a plain dict for backward compatibility
    with the GUI migration.
    """

    settings: Any
    watch_settings: Any
    sources_raw: str
    parse_sources: Any
    dispatcher: Any
    scanner: Any
    pipeline: Any
    dedup: Any
    notifier: Any
    push_strategy: Any
    api_client: Any
    system_alert_dispatcher: Any
    watch_run_cls: Any
    semantic_judge: Any
    cdkey_claim_executor: Any


def normalize_watch_sources_raw(raw_sources: Optional[str]) -> str:
    """Return watch source config, defaulting blank values to ``latest``.

    Centralized here so GUI and Web Admin apply the same default
    without silently drifting.
    """
    if raw_sources is None:
        return "latest"
    value = str(raw_sources).strip()
    return value or "latest"


def _build_llm_cache(store: WatchStore, watch_settings: Any):
    ttl = float(getattr(watch_settings, "llm_cache_ttl_hours", 0.0) or 0.0)
    if ttl <= 0 or store.db_path == ":memory:":
        return None
    from content_watch.llm_cache import LLMCache

    return LLMCache(store.db_path, ttl_hours=ttl)


def _build_budget_checker(store: WatchStore, watch_settings: Any):
    budget = int(getattr(watch_settings, "llm_daily_token_budget", 0) or 0)
    if budget <= 0 or store.db_path == ":memory:":
        return None

    def _checker() -> bool:
        import sqlite3
        from datetime import datetime, time, timezone

        start = datetime.combine(
            datetime.now(tz=timezone.utc).date(),
            time.min,
            tzinfo=timezone.utc,
        ).isoformat()
        conn = sqlite3.connect(store.db_path)
        try:
            row = conn.execute(
                "SELECT COALESCE(SUM(total_tokens), 0) "
                "FROM web_admin_llm_telemetry WHERE timestamp >= ?",
                (start,),
            ).fetchone()
        finally:
            conn.close()
        used = int(row[0] or 0) if row else 0
        return used >= budget

    return _checker


def _build_cdkey_claim_executor(store: WatchStore, api_client: Any):
    settings = store.get_cdkey_settings()
    if not settings.get("enabled", False):
        return None
    if settings.get("mode") != "auto_claim":
        return None
    if not settings.get("risk_acknowledged", False):
        return None

    from content_watch.cdkey_claim import CDKeyClaimExecutor, build_cdkey_claim_transport

    return CDKeyClaimExecutor(build_cdkey_claim_transport(api_client))


def build_watch_runtime(
    store: WatchStore,
    *,
    settings: Any,
    raw_sources: Optional[str] = None,
    source_profile: Any = None,
    enable_semantic_judge: bool = True,
    telemetry_hook: Optional[Callable[..., None]] = None,
    push_log_hook: Optional[Callable[..., None]] = None,
    audit_hook: Optional[Callable[..., None]] = None,
    extra_notify_channels: Sequence[Any] = (),
    browser_worker_client: Any = None,
) -> dict:
    """Build the full watch runtime component dict.

    Args:
        store: Fully migrated :class:`WatchStore` bound to the target
            database (GUI shares with the AI comment core DB; Web
            Admin uses its own path).
        settings: The application's settings object, typically
            :func:`ai_comment_core.settings.get_settings`. Must expose
            ``watch``, ``monitoring``, ``ai_reply`` and ``publisher``
            attributes as in :class:`LinuxDoSettings`.
        raw_sources: Optional override for the monitor source string;
            defaults to ``settings.monitoring.monitor_sources_raw``.
        source_profile: Optional Web Admin schema-v2 source profile.
            When provided, enabled sources and explicit per-source
            intervals come from the profile.
        enable_semantic_judge: Opt-out for callers that want to skip
            LLM wiring (e.g. pure unit tests). When ``True`` the judge
            is still only instantiated if
            ``settings.ai_reply.relevance_threshold`` is positive.

    Returns:
        Mapping compatible with the GUI scan/push tick callers.

    Raises:
        RuntimeError: If any dependency fails to import or the
            underlying collectors cannot be created. Callers surface
            this in their own error channel (status panel, HTTP
            response, etc.).
    """
    if store is None:
        raise RuntimeError("watch runtime: WatchStore must be provided")
    if settings is None:
        raise RuntimeError("watch runtime: settings must be provided")

    # Imports kept local so optional extras (semantic judge, AI factory)
    # do not pay module import cost when watch is disabled entirely.
    from ai_comment_core.api_scraper import LinuxDoAPIClient
    from ai_comment_core.monitor_source_parser import parse_sources
    from content_watch.collectors import CollectorDispatcher
    from content_watch.collectors.api_collector import ApiCollector
    from content_watch.dedup import Deduplicator
    from content_watch.models import WatchRun
    from content_watch.notifier import Notifier, build_channels_from_settings
    from content_watch.pipeline import EnrichmentPipeline
    from content_watch.push import PushStrategy
    from content_watch.scanner import Scanner
    from content_watch.semantic import (
        ContentSemanticJudge,
        DEFAULT_SYSTEM_PROMPT,
        DEFAULT_USER_PROMPT_TEMPLATE,
    )
    from watch_runtime.source_state import SourceStateStore

    api_client = LinuxDoAPIClient()

    # Startup cookie health check — warn early if cookies are missing/invalid
    # so operators know watch scan will likely fail.
    if not api_client.has_valid_auth_cookies():
        cookie_summary = api_client.cookie_manager.get_cookie_summary()
        logger.warning(
            "watch runtime: cookie health check FAILED at startup — "
            "missing or invalid auth cookies (has_auth=%s, total=%d, path=%s). "
            "Watch scan will likely return fetched=0 until valid cookies are provided.",
            cookie_summary.get("has_auth_cookies", False),
            cookie_summary.get("total_cookies", 0),
            cookie_summary.get("file_path", "unknown"),
        )
    else:
        logger.info("watch runtime: cookie health check passed at startup")

    if browser_worker_client is not None:
        from content_watch.collectors.browser_worker_collector import BrowserWorkerCollector

        api_collector = BrowserWorkerCollector(browser_worker_client)
        logger.info("watch runtime: browser Worker collector is the primary source path")
    else:
        api_collector = ApiCollector(api_client)
    dispatcher = CollectorDispatcher(api_collector)
    watch_settings = settings.watch

    source_intervals: dict[str, int] = {}
    if source_profile is not None:
        normalized_sources = source_profile.enabled_raw()
        source_intervals = source_profile.interval_map()
    else:
        normalized_sources = normalize_watch_sources_raw(
            raw_sources
            if raw_sources is not None
            else getattr(settings.monitoring, "monitor_sources_raw", None)
        )
    if not normalized_sources or normalized_sources == "latest":
        logger.info(
            "watch runtime: monitor sources fall back to 'latest'"
        )

    dedup = Deduplicator(watch_settings)
    notifier = Notifier([
        *build_channels_from_settings(settings.publisher),
        *extra_notify_channels,
    ])

    relevance_threshold = float(
        getattr(settings.ai_reply, "relevance_threshold", 0.0) or 0.0
    )
    semantic_judge = None
    if enable_semantic_judge:
        if relevance_threshold > 0:
            try:
                from ai_comment_core.ai.factory import build_ai_service_from_settings

                semantic_judge = ContentSemanticJudge(
                    build_ai_service_from_settings(settings),
                    relevance_threshold=relevance_threshold,
                    max_replies=watch_settings.max_replies_per_topic,
                    telemetry_hook=telemetry_hook,
                    cache=_build_llm_cache(store, watch_settings),
                    budget_checker=_build_budget_checker(store, watch_settings),
                    system_prompt=getattr(
                        watch_settings,
                        "judge_system_prompt",
                        "",
                    ) or DEFAULT_SYSTEM_PROMPT,
                    user_prompt_template=getattr(
                        watch_settings,
                        "judge_user_prompt_template",
                        "",
                    ) or DEFAULT_USER_PROMPT_TEMPLATE,
                )
                logger.info(
                    "watch runtime: semantic judge enabled (threshold=%.2f)",
                    relevance_threshold,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "watch runtime: semantic judge unavailable: %s", exc
                )

    # Re-hydrate dedup with recent hits so a restart does not replay the
    # same notifications twice. Mirrors the GUI's prior behaviour.
    try:
        seen_since = None
        if watch_settings.dedup_cooldown_hours > 0:
            seen_since = datetime.now(tz=timezone.utc) - timedelta(
                hours=watch_settings.dedup_cooldown_hours
            )
        rehydrated = dedup.rehydrate(
            store.list_dedup_state(seen_since=seen_since)
        )
        logger.info(
            "watch runtime: dedup rehydrated %d recent hit(s)", rehydrated
        )
    except Exception:  # noqa: BLE001
        logger.exception("watch runtime: dedup rehydrate failed")

    return {
        "settings": settings,
        "watch_settings": watch_settings,
        "api_client": api_client,
        "sources_raw": normalized_sources,
        "parse_sources": parse_sources,
        "source_intervals": source_intervals,
        "dispatcher": dispatcher,
        "scanner": Scanner(dispatcher, watch_settings),
        "pipeline": EnrichmentPipeline(dispatcher, watch_settings),
        "dedup": dedup,
        "notifier": notifier,
        "push_strategy": PushStrategy(
            store=store,
            notifier=notifier,
            settings=watch_settings,
            push_log_hook=push_log_hook,
        ),
        "watch_run_cls": WatchRun,
        "system_alert_dispatcher": None,
        "semantic_judge": semantic_judge,
        "cdkey_claim_executor": _build_cdkey_claim_executor(store, api_client),
        "marginal_only": bool(getattr(watch_settings, "llm_marginal_only", False)),
        "marginal_band": float(getattr(watch_settings, "llm_marginal_band", 2.0)),
        "relevance_threshold": relevance_threshold,
        "audit_hook": audit_hook,
        "source_state_store": SourceStateStore(store.db_path),
    }


__all__ = [
    "WatchRuntimeComponents",
    "build_watch_runtime",
    "normalize_watch_sources_raw",
]
