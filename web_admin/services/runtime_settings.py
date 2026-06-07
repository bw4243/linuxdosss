"""Bridge Web Admin hot settings into the shared watch runtime.

``ai_comment_core.settings.get_settings()`` is intentionally cached and
env-backed.  Web Admin needs a runtime view where selected fields come
from ``SettingsService`` (DB > env > default) while the long tail still
uses the existing app settings object.  This adapter keeps that mapping
centralized so routers, runtime assembly and tests do not duplicate
field-by-field replacement logic.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

from ai_comment_core.settings import AppSettings, get_settings

from .settings import SettingsService


def build_runtime_settings(service: SettingsService) -> AppSettings:
    """Return an ``AppSettings`` snapshot with Web Admin overrides applied."""
    base = get_settings()
    ai_reply = replace(
        base.ai_reply,
        ai_backend=_str(
            _value_or_base(service, "AI_BACKEND", base.ai_reply.ai_backend),
            base.ai_reply.ai_backend,
        ),
        ai_api_key=_none_if_blank(_value_or_base(service, "AI_API_KEY", base.ai_reply.ai_api_key)),
        ai_base_url=_none_if_blank(_value_or_base(service, "AI_BASE_URL", base.ai_reply.ai_base_url)),
        ai_timeout_seconds=float(
            _value_or_base(service, "AI_TIMEOUT_SECONDS", base.ai_reply.ai_timeout_seconds)
        ),
        google_api_key=_none_if_blank(
            _value_or_base(service, "GOOGLE_API_KEY", base.ai_reply.google_api_key)
        ),
        google_ai_endpoint=_none_if_blank(
            _value_or_base(service, "GOOGLE_AI_ENDPOINT", base.ai_reply.google_ai_endpoint)
        ),
        ai_model_name=_str(
            _value_or_base(service, "AI_MODEL_NAME", base.ai_reply.ai_model_name),
            base.ai_reply.ai_model_name,
        ),
        ai_temperature=float(
            _value_or_base(service, "AI_TEMPERATURE", base.ai_reply.ai_temperature)
        ),
        relevance_threshold=float(service.get("RELEVANCE_THRESHOLD")),
        interest_prompt=_str(service.get("INTEREST_PROMPT"), base.ai_reply.interest_prompt),
    )
    publisher = replace(
        base.publisher,
        wechat_webhook=_none_if_blank(service.get("WECHAT_WEBHOOK")),
        notify_channel=_str(service.get("NOTIFY_CHANNEL"), base.publisher.notify_channel).lower(),
        wecom_corp_id=_none_if_blank(service.get("WECOM_CORP_ID")),
        wecom_corp_secret=_none_if_blank(service.get("WECOM_CORP_SECRET")),
        wecom_agent_id=_none_if_zero(service.get("WECOM_AGENT_ID")),
        wecom_to_user=_none_if_blank(service.get("WECOM_TO_USER")),
        wecom_to_party=_none_if_blank(service.get("WECOM_TO_PARTY")),
        wecom_to_tag=_none_if_blank(service.get("WECOM_TO_TAG")),
        wecom_message_type=_str(service.get("WECOM_MESSAGE_TYPE"), base.publisher.wecom_message_type).lower(),
        email_enabled=bool(service.get("EMAIL_ENABLED")),
        smtp_host=_none_if_blank(service.get("SMTP_HOST")),
        smtp_port=int(service.get("SMTP_PORT")),
        smtp_username=_none_if_blank(service.get("SMTP_USERNAME")),
        smtp_password=_none_if_blank(service.get("SMTP_PASSWORD")),
        smtp_use_tls=bool(service.get("SMTP_USE_TLS")),
        smtp_use_ssl=bool(service.get("SMTP_USE_SSL")),
        email_from_address=_none_if_blank(service.get("EMAIL_FROM_ADDRESS")),
        email_from_name=_str(service.get("EMAIL_FROM_NAME"), base.publisher.email_from_name),
        enable_summary_notification=bool(service.get("ENABLE_SUMMARY_NOTIFICATION")),
        notification_thumbnail_url=_none_if_blank(service.get("NOTIFICATION_THUMBNAIL_URL")),
        web_ui_domain=_str(service.get("WEB_UI_DOMAIN"), base.publisher.web_ui_domain),
        web_ui_port=int(service.get("WEB_UI_PORT")),
    )
    watch = replace(
        base.watch,
        scan_interval_minutes=int(service.get("WATCH_SCAN_INTERVAL_MINUTES")),
        batch_push_interval_minutes=int(service.get("WATCH_BATCH_PUSH_INTERVAL_MINUTES")),
        max_replies_per_topic=int(service.get("WATCH_MAX_REPLIES_PER_TOPIC")),
        dedup_cooldown_hours=float(service.get("WATCH_DEDUP_COOLDOWN_HOURS")),
        score_title_weight=float(service.get("WATCH_SCORE_TITLE_WEIGHT")),
        score_body_weight=float(service.get("WATCH_SCORE_BODY_WEIGHT")),
        score_reply_weight=float(service.get("WATCH_SCORE_REPLY_WEIGHT")),
        score_author_weight=float(service.get("WATCH_SCORE_AUTHOR_WEIGHT")),
        downgrade_failure_threshold=int(service.get("WATCH_DOWNGRADE_FAILURE_THRESHOLD")),
        downgrade_retry_minutes=int(service.get("WATCH_DOWNGRADE_RETRY_MINUTES")),
        instant_push_score_threshold=float(service.get("WATCH_INSTANT_PUSH_SCORE_THRESHOLD")),
        generic_keywords=_split_csv(service.get("WATCH_GENERIC_KEYWORDS")),
        generic_keyword_floor=float(service.get("WATCH_GENERIC_KEYWORD_FLOOR")),
        llm_batch_size=int(service.get("WATCH_LLM_BATCH_SIZE")),
        llm_cache_ttl_hours=float(service.get("WATCH_LLM_CACHE_TTL_HOURS")),
        llm_daily_token_budget=int(service.get("WATCH_LLM_DAILY_TOKEN_BUDGET")),
        llm_marginal_only=bool(service.get("WATCH_LLM_MARGINAL_ONLY")),
        llm_marginal_band=float(service.get("WATCH_LLM_MARGINAL_BAND")),
        judge_system_prompt=_str(
            service.get("WATCH_JUDGE_SYSTEM_PROMPT"),
            base.watch.judge_system_prompt,
        ),
        judge_user_prompt_template=_str(
            service.get("WATCH_JUDGE_USER_PROMPT_TEMPLATE"),
            base.watch.judge_user_prompt_template,
        ),
        eval_sample_limit=int(service.get("WATCH_EVAL_SAMPLE_LIMIT")),
    )
    return replace(base, ai_reply=ai_reply, publisher=publisher, watch=watch)


def _none_if_blank(value: Any) -> Optional[str]:
    text = "" if value is None else str(value).strip()
    return text or None


def _none_if_zero(value: Any) -> Optional[int]:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number or None


def _str(value: Any, default: str) -> str:
    text = "" if value is None else str(value).strip()
    return text or default


def _split_csv(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    return tuple(part.strip() for part in str(value).split(",") if part.strip())


def _value_or_base(service: SettingsService, key: str, base: Any) -> Any:
    resolved = service.get_resolved(key)
    if resolved.source == "default":
        return base
    return resolved.value


__all__ = ["build_runtime_settings"]
