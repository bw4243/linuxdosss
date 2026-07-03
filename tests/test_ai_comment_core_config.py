from __future__ import annotations

from ai_comment_core.config import Config


def test_site_health_alert_cooldown_seconds_from_env(monkeypatch):
    monkeypatch.setenv("SITE_HEALTH_ALERT_COOLDOWN_SECONDS", "7200")

    config = Config.from_env()

    assert config.site_health_alert_cooldown_seconds == 7200
