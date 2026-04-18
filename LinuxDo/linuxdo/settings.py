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
from typing import Literal, Optional

from .config import Config, cfg as _legacy_cfg


AI_REPLY_REQUIRED_PLACEHOLDERS = ("title", "content", "style_analysis", "max_length")

ReplyMode = Literal["off", "dry_run", "live"]
_VALID_MODES = {"off", "dry_run", "live"}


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
        tpl.format(**{p: "" for p in AI_REPLY_REQUIRED_PLACEHOLDERS})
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
    max_reply_length: int
    sample_size: int
    # Number of replies shown to the AI as prompt context (distinct from
    # `sample_size`, which is reserved for style-analysis sub-sampling).
    context_replies: int
    skip_users: str
    skip_user_id_min: int
    skip_user_id_max: int
    google_api_key: Optional[str]
    google_ai_endpoint: Optional[str]
    ai_model_name: str
    ai_temperature: float
    ai_response_mime: Optional[str]
    relevance_threshold: float
    interest_prompt: str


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
    zuanke8_enabled: bool
    zuanke8_base_url: str
    zuanke8_target_forum: str
    zuanke8_max_posts_per_run: int
    zuanke8_ai_keywords: str
    zuanke8_interest_prompt: str
    zuanke8_cookie_file: str
    zuanke8_login_check_url: str
    zuanke8_request_delay_min: float
    zuanke8_request_delay_max: float


@dataclass(frozen=True)
class AppSettings:
    environment: str
    scraper: ScraperSettings
    ai_reply: AiReplySettings
    publisher: PublisherSettings
    gui: GuiSettings
    monitoring: MonitoringSettings
    raw: Config  # escape hatch for the long-tail fields still living on Config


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
        max_reply_length=cfg.ai_reply_max_reply_length,
        sample_size=cfg.ai_reply_sample_size,
        context_replies=cfg.ai_reply_context_replies,
        skip_users=cfg.ai_reply_skip_users,
        skip_user_id_min=cfg.ai_reply_skip_user_id_min,
        skip_user_id_max=cfg.ai_reply_skip_user_id_max,
        google_api_key=cfg.google_api_key,
        google_ai_endpoint=cfg.google_ai_endpoint,
        ai_model_name=cfg.ai_model_name,
        ai_temperature=cfg.ai_temperature,
        ai_response_mime=cfg.ai_response_mime,
        relevance_threshold=cfg.relevance_threshold,
        interest_prompt=cfg.interest_prompt,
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
        zuanke8_enabled=cfg.zuanke8_enabled,
        zuanke8_base_url=cfg.zuanke8_base_url,
        zuanke8_target_forum=cfg.zuanke8_target_forum,
        zuanke8_max_posts_per_run=cfg.zuanke8_max_posts_per_run,
        zuanke8_ai_keywords=cfg.zuanke8_ai_keywords,
        zuanke8_interest_prompt=cfg.zuanke8_interest_prompt,
        zuanke8_cookie_file=cfg.zuanke8_cookie_file,
        zuanke8_login_check_url=cfg.zuanke8_login_check_url,
        zuanke8_request_delay_min=cfg.zuanke8_request_delay_min,
        zuanke8_request_delay_max=cfg.zuanke8_request_delay_max,
    )
    return AppSettings(
        environment=cfg.environment,
        scraper=scraper,
        ai_reply=ai_reply,
        publisher=publisher,
        gui=gui,
        monitoring=monitoring,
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
