"""Tests for web_admin.config."""

import os

import pytest


def test_default_config():
    from web_admin.config import WebAdminConfig

    config = WebAdminConfig()
    assert config.db_path == "user_data/web_admin.db"
    assert config.host == "127.0.0.1"
    assert config.port == 8100
    assert config.secret_key == ""  # No weak default
    assert config.watch_profile_path == "user_data/web_admin_watch_profile.json"
    assert config.browser_worker_profile_path.endswith("browser_profile")
    assert "ai_comment_core" in config.migrations_dir


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("WEB_ADMIN_DB_PATH", "/tmp/test.db")
    monkeypatch.setenv("WEB_ADMIN_PORT", "9000")
    monkeypatch.setenv("WEB_ADMIN_SECRET_KEY", "my-secret-key-with-at-least-32-bytes")

    from web_admin.config import load_config

    config = load_config()
    assert config.db_path == "/tmp/test.db"
    assert config.port == 9000
    assert config.secret_key == "my-secret-key-with-at-least-32-bytes"


def test_config_validate_rejects_empty_secret():
    from web_admin.config import WebAdminConfig, ConfigError

    config = WebAdminConfig(secret_key="", dev_mode=False)
    with pytest.raises(ConfigError, match="WEB_ADMIN_SECRET_KEY"):
        config.validate()


def test_config_validate_rejects_short_production_secret():
    from web_admin.config import ConfigError, WebAdminConfig

    config = WebAdminConfig(secret_key="short-key", dev_mode=False)
    with pytest.raises(ConfigError, match="at least 32 bytes"):
        config.validate()


def test_config_validate_allows_dev_mode():
    from web_admin.config import WebAdminConfig

    config = WebAdminConfig(secret_key="", dev_mode=True)
    config.validate()  # Should not raise
