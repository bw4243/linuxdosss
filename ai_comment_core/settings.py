"""Unified settings facade over the existing ``Config.from_env()`` loader.

Split by owner so call sites read ``get_settings().ai_reply.enabled`` instead of
reaching into the 100-field legacy ``Config`` blob. Parsing and validation stay
in ``config.py`` to avoid duplicating the env-parsing code; this module is a
typed view + a single-entry cache + the prompt-template dry-run from c96c970.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable, Literal, Mapping, Optional

from .config import (
    AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS,
    AI_REPLY_TEMPLATE_SUPPORTED_PLACEHOLDERS,
    Config,
    cfg as _legacy_cfg,
)

AI_REPLY_REQUIRED_PLACEHOLDERS = AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS
AI_REPLY_SUPPORTED_PLACEHOLDERS = AI_REPLY_TEMPLATE_SUPPORTED_PLACEHOLDERS

ReplyMode = Literal["off", "dry_run", "live"]
LotteryRunMode = Literal["endless", "topics", "time"]
LotteryReplyMode = Literal["dry_run", "review", "live"]
_VALID_MODES = {"off", "dry_run", "live"}
_VALID_LOTTERY_RUN_MODES = {"endless", "topics", "time"}
_VALID_LOTTERY_REPLY_MODES = {"dry_run", "review", "live"}


def _resolve_ai_reply_mode(cfg: Config) -> ReplyMode:
    """Resolve ``AiReplySettings.mode`` from env + legacy toggles (C1).

    Precedence:
      1. ``AI_REPLY_MODE`` explicit (off/dry_run/live) — overrides everything.
      2. Legacy ``AI_REPLY_ENABLED`` set → map via
         ``AI_REPLY_PREVIEW_ONLY``: enabled+preview → dry_run,
         enabled alone → live, disabled → off.
      3. No relevant env set → ``dry_run`` (new-install safe default).
    """
    explicit = os.getenv("AI_REPLY_MODE")
    if explicit is not None and explicit.strip():
        value = explicit.strip().lower()
        if value not in _VALID_MODES:
            raise ValueError(
                f"AI_REPLY_MODE must be one of off/dry_run/live, got: {explicit!r}"
            )
        return value  # type: ignore[return-value]

    if os.getenv("AI_REPLY_ENABLED") is not None:
        if not cfg.ai_reply_enabled:
            return "off"
        return "dry_run" if _env_flag("AI_REPLY_PREVIEW_ONLY", False) else "live"

    return "dry_run"


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _split_csv(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, Iterable):
        items = []
        for item in value:
            if item is None:
                continue
            if isinstance(item, str):
                items.extend(item.split(","))
            else:
                items.append(str(item))
    else:
        items = [str(value)]
    return tuple(part.strip() for part in items if str(part).strip())


def _coerce_choice(value: Any, default: str, choices: set[str]) -> str:
    normalized = str(value or "").strip()
    if normalized in choices:
        return normalized
    return default


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    return default


def _coerce_int(value: Any, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(str(value).strip()))
    except (TypeError, ValueError):
        return max(minimum, default)


def _coerce_float(value: Any, default: float, minimum: float = 0.0) -> float:
    try:
        return max(minimum, float(str(value).strip()))
    except (TypeError, ValueError):
        return max(minimum, default)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def validate_ai_reply_prompt_template(tpl: str) -> None:
    """Fail fast on malformed prompt templates.

    Mirrors the dry-run added in c96c970: substring check for required
    placeholders, then ``.format()`` once to catch stray literal ``{...}``
    (e.g. JSON samples) that would otherwise crash the worker at generate
    time. Raises ``ValueError`` with a human hint.
    """
    missing = [p for p in AI_REPLY_REQUIRED_PLACEHOLDERS if "{" + p + "}" not in tpl]
    if missing:
        raise ValueError(
            f"AI_REPLY_PROMPT_TEMPLATE 缺少占位符 {missing}"
        )
    try:
        tpl.format(**{p: "" for p in AI_REPLY_SUPPORTED_PLACEHOLDERS})
    except (KeyError, IndexError, ValueError) as e:
        raise ValueError(
            f"AI_REPLY_PROMPT_TEMPLATE 存在未转义的 {{...}} "
            f"({type(e).__name__}: {e})；请把字面量花括号写成 {{{{...}}}}"
        )


@dataclass(frozen=True)
class ScraperSettings:
    base_url: str
    user_agent: str
    scrape_interval_minutes: int
    max_new_items_per_run: int
    headless: bool
    user_data_dir: str
    lock_file_path: str
    db_path: str
    nav_timeout_ms: int
    max_retries: int
    base_backoff_seconds: float
    proxy_server: Optional[str]
    proxy_username: Optional[str]
    proxy_password: Optional[str]
    disable_system_proxy: bool
    use_chrome: bool
    use_stealth: bool
    locale: Optional[str]
    timezone_id: Optional[str]
    accept_language: Optional[str]
    force_user_agent: bool
    cdp_endpoint: Optional[str]
    cdp_timeout_ms: int
    cdp_context_index: int


@dataclass(frozen=True)
class AiReplySettings:
    enabled: bool
    mode: ReplyMode
    keywords: str
    interval_minutes: int
    max_per_run: int
    prompt_template: str
    min_existing_replies: int
    min_reply_length: int
    max_reply_length: int
    sample_size: int
    # Number of replies shown to the AI as prompt context (distinct from
    # `sample_size`, which is reserved for style-analysis sub-sampling).
    context_replies: int
    skip_users: str
    skip_user_id_min: int
    skip_user_id_max: int
    ai_backend: str
    ai_api_key: Optional[str]
    ai_base_url: Optional[str]
    ai_timeout_seconds: float
    ai_model_fallbacks: tuple[str, ...]
    google_api_key: Optional[str]
    google_ai_endpoint: Optional[str]
    ai_model_name: str
    ai_temperature: float
    ai_response_mime: Optional[str]
    relevance_threshold: float
    interest_prompt: str
    validate_content: bool
    extract_requirements: bool


@dataclass(frozen=True)
class PublisherSettings:
    wechat_webhook: Optional[str]
    notify_channel: str
    wecom_corp_id: Optional[str]
    wecom_corp_secret: Optional[str]
    wecom_agent_id: Optional[int]
    wecom_to_user: Optional[str]
    wecom_to_party: Optional[str]
    wecom_to_tag: Optional[str]
    wecom_message_type: str
    email_enabled: bool
    smtp_host: Optional[str]
    smtp_port: int
    smtp_username: Optional[str]
    smtp_password: Optional[str]
    smtp_use_tls: bool
    smtp_use_ssl: bool
    email_from_address: Optional[str]
    email_from_name: str
    enable_summary_notification: bool
    notification_thumbnail_url: Optional[str]
    web_ui_domain: str
    web_ui_port: int


@dataclass(frozen=True)
class GuiSettings:
    """GUI-only settings (linux_do_gui.py)."""
    user_data_dir: str  # LINUXDO_USER_DATA_DIR, empty string if unset
    ai_reply_preview_only: bool


@dataclass(frozen=True)
class MonitoringSettings:
    monitor_sources_raw: Optional[str]
    source_intervals_raw: Optional[str]
    linuxdo_scrape_interval_minutes: int
    linuxdo_max_new_items_per_run: int


@dataclass(frozen=True)
class WatchSettings:
    """Content-watch sprint runtime settings (P0-1).

    Read-only forum monitor: scan → rule-filter → dedup → push.
    Lives on its own background loop and never reuses ``_ai_loop`` or
    LinuxDo/linuxdo fetchers (see Plans.md sprint constraints).

    Score weights are surfaced as individual floats rather than a nested
    mapping so call sites stay explicit and the env-var contract stays
    flat. The rule engine (P1-3) reads these directly.
    """
    # Scheduling
    scan_interval_minutes: int
    batch_push_interval_minutes: int
    # Fetch ceilings
    max_replies_per_topic: int
    # Deduplication
    dedup_cooldown_hours: float
    # Score weights (consumed by rule engine in P1-3)
    score_title_weight: float
    score_body_weight: float
    score_reply_weight: float
    score_author_weight: float
    # Collector downgrade gate (Plans.md §7)
    downgrade_failure_threshold: int
    downgrade_retry_minutes: int
    # High-priority instant push gate (P2-4)
    instant_push_score_threshold: float
    # Broad single-keyword tuning (P1-3 follow-up)
    generic_keywords: tuple[str, ...]
    generic_keyword_floor: float
    # LLM semantic judge batching
    llm_batch_size: int
    llm_cache_ttl_hours: float
    llm_daily_token_budget: int
    llm_marginal_only: bool
    llm_marginal_band: float
    judge_system_prompt: str
    judge_user_prompt_template: str
    eval_sample_limit: int


@dataclass(frozen=True)
class LotterySettings:
    run_mode: LotteryRunMode
    topics: int
    time_minutes: int
    reply_mode: LotteryReplyMode
    include_keywords: tuple[str, ...]
    exclude_keywords: tuple[str, ...]
    context_replies: int
    min_existing_replies: int
    max_per_run: int
    recent_window_days: float
    include_existing: bool
    wait_enabled: bool
    wait_min_seconds: float
    wait_max_seconds: float
    proxy: str
    categories: tuple[str, ...]
    state_dir: str


@dataclass(frozen=True)
class AppSettings:
    environment: str
    scraper: ScraperSettings
    ai_reply: AiReplySettings
    publisher: PublisherSettings
    gui: GuiSettings
    monitoring: MonitoringSettings
    lottery: LotterySettings
    watch: WatchSettings
    raw: Config  # escape hatch for the long-tail fields still living on Config


def _default_lottery_settings(cfg: Config) -> LotterySettings:
    resolved_mode = _resolve_ai_reply_mode(cfg)
    reply_mode: LotteryReplyMode = "live" if resolved_mode == "live" else "dry_run"
    proxy = (cfg.proxy_server or "").strip()
    return LotterySettings(
        run_mode="endless",
        topics=20,
        time_minutes=30,
        reply_mode=reply_mode,
        include_keywords=_split_csv(cfg.ai_reply_keywords),
        exclude_keywords=(),
        context_replies=cfg.ai_reply_context_replies,
        min_existing_replies=cfg.ai_reply_min_existing_replies,
        max_per_run=cfg.ai_reply_max_per_run,
        recent_window_days=2.0,
        include_existing=True,
        wait_enabled=True,
        wait_min_seconds=3.0,
        wait_max_seconds=8.0,
        proxy=proxy,
        categories=("/c/welfare/36",),
        state_dir="dev_data",
    )


def build_lottery_settings_from_mapping(
    raw: object,
    defaults: LotterySettings | None = None,
) -> LotterySettings:
    base = defaults or _default_lottery_settings(_legacy_cfg)
    payload = _mapping(raw)
    run = _mapping(payload.get("run"))
    reply = _mapping(payload.get("reply"))
    browse = _mapping(payload.get("browse"))
    wait = _mapping(browse.get("wait"))
    network = _mapping(payload.get("network"))
    state = _mapping(payload.get("state"))

    wait_min = _coerce_float(wait.get("min_seconds"), base.wait_min_seconds, 0.0)
    wait_max = _coerce_float(wait.get("max_seconds"), base.wait_max_seconds, wait_min)
    has_categories = "categories" in payload
    categories = _split_csv(payload.get("categories", base.categories))
    state_dir = str(state.get("dir", base.state_dir) or base.state_dir).strip() or base.state_dir
    proxy = (
        str(network.get("proxy") or "").strip()
        if "proxy" in network
        else base.proxy
    )

    return LotterySettings(
        run_mode=_coerce_choice(run.get("mode"), base.run_mode, _VALID_LOTTERY_RUN_MODES),  # type: ignore[arg-type]
        topics=_coerce_int(run.get("topics"), base.topics, 1),
        time_minutes=_coerce_int(run.get("time_minutes"), base.time_minutes, 1),
        reply_mode=_coerce_choice(reply.get("mode"), base.reply_mode, _VALID_LOTTERY_REPLY_MODES),  # type: ignore[arg-type]
        include_keywords=_split_csv(reply.get("include_keywords", base.include_keywords)),
        exclude_keywords=_split_csv(reply.get("exclude_keywords", base.exclude_keywords)),
        context_replies=_coerce_int(reply.get("context_replies"), base.context_replies, 0),
        min_existing_replies=_coerce_int(
            reply.get("min_existing_replies"),
            base.min_existing_replies,
            0,
        ),
        max_per_run=_coerce_int(reply.get("max_per_run"), base.max_per_run, 1),
        recent_window_days=_coerce_float(
            browse.get("recent_window_days"),
            base.recent_window_days,
            0.0,
        ),
        include_existing=_coerce_bool(
            browse.get("include_existing"),
            base.include_existing,
        ),
        wait_enabled=_coerce_bool(wait.get("enabled"), base.wait_enabled),
        wait_min_seconds=wait_min,
        wait_max_seconds=wait_max,
        proxy=proxy,
        categories=categories if has_categories else base.categories,
        state_dir=state_dir,
    )


def _build(cfg: Config) -> AppSettings:
    if cfg.ai_reply_enabled:
        validate_ai_reply_prompt_template(cfg.ai_reply_prompt_template)

    scraper = ScraperSettings(
        base_url=cfg.base_url,
        user_agent=cfg.user_agent,
        scrape_interval_minutes=cfg.scrape_interval_minutes,
        max_new_items_per_run=cfg.max_new_items_per_run,
        headless=cfg.headless,
        user_data_dir=cfg.user_data_dir,
        lock_file_path=cfg.lock_file_path,
        db_path=cfg.db_path,
        nav_timeout_ms=cfg.nav_timeout_ms,
        max_retries=cfg.max_retries,
        base_backoff_seconds=cfg.base_backoff_seconds,
        proxy_server=cfg.proxy_server,
        proxy_username=cfg.proxy_username,
        proxy_password=cfg.proxy_password,
        disable_system_proxy=cfg.disable_system_proxy,
        use_chrome=cfg.use_chrome,
        use_stealth=cfg.use_stealth,
        locale=cfg.locale,
        timezone_id=cfg.timezone_id,
        accept_language=cfg.accept_language,
        force_user_agent=cfg.force_user_agent,
        cdp_endpoint=cfg.cdp_endpoint,
        cdp_timeout_ms=cfg.cdp_timeout_ms,
        cdp_context_index=cfg.cdp_context_index,
    )
    ai_reply = AiReplySettings(
        enabled=cfg.ai_reply_enabled,
        mode=_resolve_ai_reply_mode(cfg),
        keywords=cfg.ai_reply_keywords,
        interval_minutes=cfg.ai_reply_interval_minutes,
        max_per_run=cfg.ai_reply_max_per_run,
        prompt_template=cfg.ai_reply_prompt_template,
        min_existing_replies=cfg.ai_reply_min_existing_replies,
        min_reply_length=cfg.ai_reply_min_reply_length,
        max_reply_length=cfg.ai_reply_max_reply_length,
        sample_size=cfg.ai_reply_sample_size,
        context_replies=cfg.ai_reply_context_replies,
        skip_users=cfg.ai_reply_skip_users,
        skip_user_id_min=cfg.ai_reply_skip_user_id_min,
        skip_user_id_max=cfg.ai_reply_skip_user_id_max,
        ai_backend=cfg.ai_backend,
        ai_api_key=cfg.ai_api_key,
        ai_base_url=cfg.ai_base_url,
        ai_timeout_seconds=cfg.ai_timeout_seconds,
        ai_model_fallbacks=cfg.ai_model_fallbacks,
        google_api_key=cfg.google_api_key,
        google_ai_endpoint=cfg.google_ai_endpoint,
        ai_model_name=cfg.ai_model_name,
        ai_temperature=cfg.ai_temperature,
        ai_response_mime=cfg.ai_response_mime,
        relevance_threshold=cfg.relevance_threshold,
        interest_prompt=cfg.interest_prompt,
        validate_content=_env_flag("AI_REPLY_VALIDATE_CONTENT", True),
        extract_requirements=_env_flag("AI_REPLY_EXTRACT_REQUIREMENTS", False),
    )
    publisher = PublisherSettings(
        wechat_webhook=cfg.wechat_webhook,
        notify_channel=cfg.notify_channel,
        wecom_corp_id=cfg.wecom_corp_id,
        wecom_corp_secret=cfg.wecom_corp_secret,
        wecom_agent_id=cfg.wecom_agent_id,
        wecom_to_user=cfg.wecom_to_user,
        wecom_to_party=cfg.wecom_to_party,
        wecom_to_tag=cfg.wecom_to_tag,
        wecom_message_type=cfg.wecom_message_type,
        email_enabled=cfg.email_enabled,
        smtp_host=cfg.smtp_host,
        smtp_port=cfg.smtp_port,
        smtp_username=cfg.smtp_username,
        smtp_password=cfg.smtp_password,
        smtp_use_tls=cfg.smtp_use_tls,
        smtp_use_ssl=cfg.smtp_use_ssl,
        email_from_address=cfg.email_from_address,
        email_from_name=cfg.email_from_name,
        enable_summary_notification=cfg.enable_summary_notification,
        notification_thumbnail_url=cfg.notification_thumbnail_url,
        web_ui_domain=cfg.web_ui_domain,
        web_ui_port=cfg.web_ui_port,
    )
    gui = GuiSettings(
        user_data_dir=os.getenv("LINUXDO_USER_DATA_DIR", ""),
        ai_reply_preview_only=_env_flag("AI_REPLY_PREVIEW_ONLY", False),
    )
    monitoring = MonitoringSettings(
        monitor_sources_raw=cfg.monitor_sources_raw,
        source_intervals_raw=cfg.source_intervals_raw,
        linuxdo_scrape_interval_minutes=cfg.linuxdo_scrape_interval_minutes,
        linuxdo_max_new_items_per_run=cfg.linuxdo_max_new_items_per_run,
    )
    lottery = _default_lottery_settings(cfg)
    watch = WatchSettings(
        scan_interval_minutes=cfg.watch_scan_interval_minutes,
        batch_push_interval_minutes=cfg.watch_batch_push_interval_minutes,
        max_replies_per_topic=cfg.watch_max_replies_per_topic,
        dedup_cooldown_hours=cfg.watch_dedup_cooldown_hours,
        score_title_weight=cfg.watch_score_title_weight,
        score_body_weight=cfg.watch_score_body_weight,
        score_reply_weight=cfg.watch_score_reply_weight,
        score_author_weight=cfg.watch_score_author_weight,
        downgrade_failure_threshold=cfg.watch_downgrade_failure_threshold,
        downgrade_retry_minutes=cfg.watch_downgrade_retry_minutes,
        instant_push_score_threshold=cfg.watch_instant_push_score_threshold,
        generic_keywords=_split_csv(cfg.watch_generic_keywords_raw),
        generic_keyword_floor=cfg.watch_generic_keyword_floor,
        llm_batch_size=cfg.watch_llm_batch_size,
        llm_cache_ttl_hours=cfg.watch_llm_cache_ttl_hours,
        llm_daily_token_budget=cfg.watch_llm_daily_token_budget,
        llm_marginal_only=cfg.watch_llm_marginal_only,
        llm_marginal_band=cfg.watch_llm_marginal_band,
        judge_system_prompt=cfg.watch_judge_system_prompt,
        judge_user_prompt_template=cfg.watch_judge_user_prompt_template,
        eval_sample_limit=cfg.watch_eval_sample_limit,
    )
    return AppSettings(
        environment=cfg.environment,
        scraper=scraper,
        ai_reply=ai_reply,
        publisher=publisher,
        gui=gui,
        monitoring=monitoring,
        lottery=lottery,
        watch=watch,
        raw=cfg,
    )


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Single entry point, cached. Reset with :func:`reset_settings_cache`."""
    return _build(_legacy_cfg)


def reset_settings_cache() -> None:
    """Test hook: re-read settings on next ``get_settings()`` call."""
    get_settings.cache_clear()


def build_settings_for_test(cfg: Config) -> AppSettings:
    """Bypass the cache for tests that inject a synthetic Config."""
    return _build(cfg)
