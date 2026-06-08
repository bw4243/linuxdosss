from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai_comment_core.settings import PublisherSettings, WatchSettings
from watch_runtime.builder import build_watch_runtime


def _watch_settings() -> WatchSettings:
    return WatchSettings(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=12.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=8.0,
        generic_keywords=(),
        generic_keyword_floor=2.0,
        llm_batch_size=5,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="system",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )


def _publisher() -> PublisherSettings:
    return PublisherSettings(
        wechat_webhook="https://example.com/hook",
        notify_channel="webhook",
        wecom_corp_id=None,
        wecom_corp_secret=None,
        wecom_agent_id=None,
        wecom_to_user=None,
        wecom_to_party=None,
        wecom_to_tag=None,
        wecom_message_type="markdown",
        email_enabled=False,
        smtp_host=None,
        smtp_port=587,
        smtp_username=None,
        smtp_password=None,
        smtp_use_tls=True,
        smtp_use_ssl=False,
        email_from_address=None,
        email_from_name="LinuxDo Monitor",
        enable_summary_notification=True,
        notification_thumbnail_url=None,
        web_ui_domain="http://localhost:8080",
        web_ui_port=8080,
    )


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        watch=_watch_settings(),
        monitoring=SimpleNamespace(monitor_sources_raw="latest"),
        ai_reply=SimpleNamespace(relevance_threshold=0.0),
        publisher=_publisher(),
    )


def _store(cdkey_settings: dict) -> MagicMock:
    store = MagicMock()
    store.db_path = ":memory:"
    store.list_dedup_state.return_value = []
    store.get_cdkey_settings.return_value = cdkey_settings
    return store


def _client() -> MagicMock:
    client = MagicMock()
    client.has_valid_auth_cookies.return_value = True
    client.cookie_manager.get_cookie_summary.return_value = {
        "has_auth_cookies": True,
        "total_cookies": 2,
        "file_path": "/tmp/cookies.json",
    }
    return client


def test_runtime_has_no_cdkey_claim_executor_by_default() -> None:
    store = _store({"enabled": False, "mode": "push_only", "risk_acknowledged": False})

    with patch("ai_comment_core.api_scraper.LinuxDoAPIClient", return_value=_client()):
        runtime = build_watch_runtime(store, settings=_settings(), enable_semantic_judge=False)

    assert runtime.get("cdkey_claim_executor") is None


def test_runtime_builds_cdkey_claim_executor_when_risk_gated() -> None:
    store = _store({"enabled": True, "mode": "auto_claim", "risk_acknowledged": True})

    with patch("ai_comment_core.api_scraper.LinuxDoAPIClient", return_value=_client()):
        runtime = build_watch_runtime(store, settings=_settings(), enable_semantic_judge=False)

    assert runtime["cdkey_claim_executor"] is not None
