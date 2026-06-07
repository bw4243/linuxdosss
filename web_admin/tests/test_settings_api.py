"""Tests for /admin/settings API + SettingsService."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import _handle_runtime_setting_change, create_app
from web_admin.config import WebAdminConfig
from web_admin.services.settings import (
    REGISTRY,
    SettingsError,
    SettingsKeyError,
    SettingsService,
    coerce_value,
    encode_value,
    mask_value,
)


# ---------------------------------------------------------------------------
# Service-level unit tests
# ---------------------------------------------------------------------------


def _make_service(tmp_path) -> SettingsService:
    """Build a SettingsService against an isolated DB with the table created."""
    db_path = str(tmp_path / "settings.db")
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE web_admin_setting (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL,
          value_type TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          updated_by TEXT
        )
    """)
    conn.commit()
    conn.close()
    return SettingsService(db_path=db_path)


class TestCoerce:
    def test_int(self):
        assert coerce_value("42", "int") == 42
        with pytest.raises(ValueError):
            coerce_value(True, "int")

    def test_float(self):
        assert coerce_value("3.5", "float") == 3.5

    def test_bool_truthy(self):
        for raw in ("1", "true", "Yes", " y ", True, 1):
            assert coerce_value(raw, "bool") is True

    def test_bool_falsy(self):
        for raw in ("0", "false", "no", "", False, 0):
            assert coerce_value(raw, "bool") is False

    def test_bool_garbage(self):
        with pytest.raises(ValueError):
            coerce_value("maybe", "bool")

    def test_str_none(self):
        assert coerce_value(None, "str") == ""

    def test_json(self):
        assert coerce_value('["a","b"]', "json") == ["a", "b"]
        assert coerce_value({"x": 1}, "json") == {"x": 1}


class TestEncode:
    def test_bool(self):
        assert encode_value(True, "bool") == "1"
        assert encode_value(False, "bool") == "0"

    def test_json(self):
        assert "ascii" not in encode_value({"中文": 1}, "json")


class TestMask:
    def test_short(self):
        assert mask_value("abc") == "****"

    def test_long(self):
        assert mask_value("abcdefghij") == "****ghij"

    def test_empty(self):
        assert mask_value("") == ""


class TestSettingsService:
    def test_unknown_key_raises(self, tmp_path):
        svc = _make_service(tmp_path)
        with pytest.raises(SettingsKeyError):
            svc.get("DOES_NOT_EXIST")

    def test_default_when_no_db_no_env(self, tmp_path, monkeypatch):
        monkeypatch.delenv("WATCH_SCAN_INTERVAL_MINUTES", raising=False)
        svc = _make_service(tmp_path)
        resolved = svc.get_resolved("WATCH_SCAN_INTERVAL_MINUTES")
        assert resolved.source == "default"
        assert resolved.value == REGISTRY["WATCH_SCAN_INTERVAL_MINUTES"].default

    def test_env_overrides_default(self, tmp_path, monkeypatch):
        monkeypatch.setenv("WATCH_SCAN_INTERVAL_MINUTES", "7")
        svc = _make_service(tmp_path)
        resolved = svc.get_resolved("WATCH_SCAN_INTERVAL_MINUTES")
        assert resolved.source == "env"
        assert resolved.value == 7

    def test_db_overrides_env(self, tmp_path, monkeypatch):
        monkeypatch.setenv("WATCH_SCAN_INTERVAL_MINUTES", "7")
        svc = _make_service(tmp_path)
        svc.set("WATCH_SCAN_INTERVAL_MINUTES", 11, user="tester")
        resolved = svc.get_resolved("WATCH_SCAN_INTERVAL_MINUTES")
        assert resolved.source == "db"
        assert resolved.value == 11

    def test_reset_falls_back_to_env(self, tmp_path, monkeypatch):
        monkeypatch.setenv("WATCH_SCAN_INTERVAL_MINUTES", "7")
        svc = _make_service(tmp_path)
        svc.set("WATCH_SCAN_INTERVAL_MINUTES", 11, user="tester")
        svc.reset("WATCH_SCAN_INTERVAL_MINUTES")
        resolved = svc.get_resolved("WATCH_SCAN_INTERVAL_MINUTES")
        assert resolved.source == "env"

    def test_persistent_across_instances(self, tmp_path, monkeypatch):
        monkeypatch.delenv("WATCH_DEDUP_COOLDOWN_HOURS", raising=False)
        svc1 = _make_service(tmp_path)
        svc1.set("WATCH_DEDUP_COOLDOWN_HOURS", 48.0)
        # Build a fresh service against the same DB file
        svc2 = SettingsService(db_path=svc1._db_path)
        assert svc2.get("WATCH_DEDUP_COOLDOWN_HOURS") == 48.0

    def test_subscriber_invoked(self, tmp_path):
        svc = _make_service(tmp_path)
        events: list[tuple[str, object]] = []
        svc.subscribe(lambda k, v: events.append((k, v)))
        svc.set("WATCH_DEDUP_COOLDOWN_HOURS", 36.5)
        assert events == [("WATCH_DEDUP_COOLDOWN_HOURS", 36.5)]

    def test_subscriber_failure_does_not_break_write(self, tmp_path):
        svc = _make_service(tmp_path)

        def angry(_k, _v):
            raise RuntimeError("nope")

        svc.subscribe(angry)
        resolved = svc.set("WATCH_DEDUP_COOLDOWN_HOURS", 12.0)
        assert resolved.value == 12.0

    def test_invalid_value_raises_settings_error(self, tmp_path):
        svc = _make_service(tmp_path)
        with pytest.raises(SettingsError):
            svc.set("WATCH_DEDUP_COOLDOWN_HOURS", "not-a-number")

    def test_sensitive_descriptor_flag(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.set("WECHAT_WEBHOOK", "https://example.com/foo/bar")
        resolved = svc.get_resolved("WECHAT_WEBHOOK")
        assert resolved.sensitive is True
        assert resolved.value == "https://example.com/foo/bar"  # mask happens at API layer


def test_runtime_settings_include_llm_accuracy_knobs(tmp_path):
    svc = _make_service(tmp_path)
    svc.set("WATCH_LLM_CACHE_TTL_HOURS", 6.5)
    svc.set("WATCH_LLM_DAILY_TOKEN_BUDGET", 1234)
    svc.set("WATCH_LLM_MARGINAL_ONLY", True)
    svc.set("WATCH_LLM_MARGINAL_BAND", 1.25)
    svc.set("WATCH_JUDGE_SYSTEM_PROMPT", "system prompt")
    svc.set("WATCH_JUDGE_USER_PROMPT_TEMPLATE", "user {count} {items_text}")
    svc.set("WATCH_EVAL_SAMPLE_LIMIT", 7)

    from web_admin.services.runtime_settings import build_runtime_settings

    settings = build_runtime_settings(svc)

    assert settings.watch.llm_cache_ttl_hours == 6.5
    assert settings.watch.llm_daily_token_budget == 1234
    assert settings.watch.llm_marginal_only is True
    assert settings.watch.llm_marginal_band == 1.25
    assert settings.watch.judge_system_prompt == "system prompt"
    assert settings.watch.judge_user_prompt_template == "user {count} {items_text}"
    assert settings.watch.eval_sample_limit == 7


class TestRuntimeSettingSubscriber:
    def test_runtime_key_updates_cached_runtime_without_reload(self, tmp_path):
        svc = _make_service(tmp_path)
        svc.set("WATCH_DEDUP_COOLDOWN_HOURS", 24.0)
        with patch("web_admin.app.build_runtime_settings") as build_runtime_settings:
            settings_snapshot = object()
            build_runtime_settings.return_value = settings_snapshot
            fake_assembly = type(
                "FakeAssembly",
                (),
                {
                    "update_runtime_settings": lambda self, settings: setattr(self, "updated", settings),
                    "reload_runtime": lambda self: setattr(self, "reloaded", True),
                },
            )()

            _handle_runtime_setting_change(
                "WATCH_DEDUP_COOLDOWN_HOURS",
                settings_service=svc,
                assembly=fake_assembly,  # type: ignore[arg-type]
            )

            assert getattr(fake_assembly, "updated") is settings_snapshot
            assert not hasattr(fake_assembly, "reloaded")

    @pytest.mark.parametrize(
        "key",
        [
            "WATCH_LLM_CACHE_TTL_HOURS",
            "WATCH_LLM_DAILY_TOKEN_BUDGET",
            "WATCH_LLM_MARGINAL_ONLY",
            "WATCH_LLM_MARGINAL_BAND",
            "WATCH_EVAL_SAMPLE_LIMIT",
        ],
    )
    def test_llm_accuracy_keys_update_cached_runtime_without_reload(self, tmp_path, key):
        svc = _make_service(tmp_path)
        with patch("web_admin.app.build_runtime_settings") as build_runtime_settings:
            settings_snapshot = object()
            build_runtime_settings.return_value = settings_snapshot

            class FakeAssembly:
                _runtime = None

                def update_runtime_settings(self, settings):
                    self.updated = settings

                def reload_runtime(self):
                    self.reloaded = True

            fake_assembly = FakeAssembly()

            _handle_runtime_setting_change(
                key,
                settings_service=svc,
                assembly=fake_assembly,  # type: ignore[arg-type]
            )

            assert getattr(fake_assembly, "updated") is settings_snapshot
            assert not hasattr(fake_assembly, "reloaded")


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    app = create_app(config)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "v1", "p", Role.viewer)
    resp = client.post("/auth/login", json={"username": "v1", "password": "p"})
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestSettingsApi:
    def test_list_requires_admin(self, client, viewer_token):
        resp = client.get("/admin/settings", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_list_returns_full_registry(self, client, admin_token):
        resp = client.get("/admin/settings", headers=_auth(admin_token))
        assert resp.status_code == 200
        items = resp.json()["items"]
        keys = {item["key"] for item in items}
        # Spot-check a few core keys are exposed
        for key in (
            "WATCH_SCAN_INTERVAL_MINUTES",
            "WATCH_DEDUP_COOLDOWN_HOURS",
            "RELEVANCE_THRESHOLD",
            "WECHAT_WEBHOOK",
        ):
            assert key in keys

    def test_get_single_setting(self, client, admin_token):
        resp = client.get(
            "/admin/settings/WATCH_SCAN_INTERVAL_MINUTES",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["key"] == "WATCH_SCAN_INTERVAL_MINUTES"
        assert data["value_type"] == "int"

    def test_get_unknown_returns_404(self, client, admin_token):
        resp = client.get(
            "/admin/settings/DOES_NOT_EXIST",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_put_updates_value(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": 48.0},
        )
        assert resp.status_code == 200
        assert resp.json()["value"] == 48.0
        assert resp.json()["source"] == "db"

    def test_put_invalid_value_returns_422(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": "not-a-number"},
        )
        assert resp.status_code == 422

    def test_put_requires_admin(self, client, viewer_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(viewer_token),
            json={"value": 48.0},
        )
        assert resp.status_code == 403

    def test_delete_resets_to_env_or_default(self, client, admin_token, monkeypatch):
        monkeypatch.delenv("WATCH_DEDUP_COOLDOWN_HOURS", raising=False)
        # Force the service to refresh its env snapshot to reflect monkeypatch
        client.app.state.settings.reload()
        client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": 99.0},
        )
        resp = client.delete(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["source"] == "default"
        assert resp.json()["value"] == REGISTRY["WATCH_DEDUP_COOLDOWN_HOURS"].default

    def test_sensitive_value_masked_in_response(self, client, admin_token):
        client.put(
            "/admin/settings/WECHAT_WEBHOOK",
            headers=_auth(admin_token),
            json={"value": "https://example.com/abcdefghij"},
        )
        resp = client.get(
            "/admin/settings/WECHAT_WEBHOOK",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["value"].startswith("****")
        assert resp.json()["value"].endswith("ghij")
        assert resp.json()["sensitive"] is True

    def test_schedule_setting_hot_updates_profile(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_SCAN_INTERVAL_MINUTES",
            headers=_auth(admin_token),
            json={"value": 9},
        )
        assert resp.status_code == 200
        schedule = client.get("/watch/schedule", headers=_auth(admin_token))
        assert schedule.status_code == 200
        assert schedule.json()["scan_interval_minutes"] == 9

    def test_unauthenticated_rejected(self, client):
        assert client.get("/admin/settings").status_code == 401
        assert client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            json={"value": 12.0},
        ).status_code == 401
