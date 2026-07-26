"""Tests for WATCH_AUTOSTART (R3, task 07-26-watch).

A web_admin restart used to stop watch scanning silently until an operator
hit POST /watch/start. The lifespan now starts the service automatically
(default on), swallowing expected refusals and never blocking startup.
"""

import asyncio
import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from content_watch.service import WatchServiceError
from web_admin.app import _autostart_watch_service, create_app
from web_admin.config import WebAdminConfig
from web_admin.services.settings import _build_registry


# ── settings registry ────────────────────────────────────────────


def test_watch_autostart_registered_bool_default_true():
    descriptor = _build_registry()["WATCH_AUTOSTART"]
    assert descriptor.value_type == "bool"
    assert descriptor.default is True
    assert descriptor.env_key == "WATCH_AUTOSTART"
    # Hot-write semantics documented: applies at next startup only.
    assert "startup" in descriptor.description


# ── fakes ────────────────────────────────────────────────────────


class _FakeSettings:
    def __init__(self, autostart):
        self._autostart = autostart

    def get(self, key):
        assert key == "WATCH_AUTOSTART"
        return self._autostart


class _FakeService:
    def __init__(self, error=None):
        self.start_calls = 0
        self._error = error

    def start(self):
        self.start_calls += 1
        if self._error is not None:
            raise self._error


class _FakeAssembly:
    def __init__(self, service, rule_count=1):
        self._service = service
        self._rule_count = rule_count
        self.service_calls = 0

    def enabled_rule_count(self):
        return self._rule_count

    def service(self):
        self.service_calls += 1
        return self._service


class _FakeAuditLog:
    def __init__(self):
        self.records = []

    def record(self, **kw):
        self.records.append(kw)


def _run(settings, assembly, audit_log):
    asyncio.run(
        _autostart_watch_service(
            settings_service=settings, assembly=assembly, audit_log=audit_log
        )
    )


# ── helper behavior ──────────────────────────────────────────────


def test_autostart_enabled_starts_service_and_records_audit():
    service = _FakeService()
    assembly = _FakeAssembly(service)
    audit = _FakeAuditLog()

    _run(_FakeSettings(True), assembly, audit)

    assert service.start_calls == 1
    assert len(audit.records) == 1
    record = audit.records[0]
    assert record["user"] == "system"
    assert record["action"] == "watch.autostart"
    assert record["path"] == "/watch/start"
    assert record["status_code"] == 200


def test_autostart_disabled_does_not_touch_service():
    service = _FakeService()
    assembly = _FakeAssembly(service)
    audit = _FakeAuditLog()

    _run(_FakeSettings(False), assembly, audit)

    assert assembly.service_calls == 0
    assert service.start_calls == 0
    assert audit.records == []


def test_autostart_skips_when_no_enabled_rules():
    service = _FakeService()
    assembly = _FakeAssembly(service, rule_count=0)
    audit = _FakeAuditLog()

    _run(_FakeSettings(True), assembly, audit)

    assert assembly.service_calls == 0
    assert audit.records == []


def test_autostart_swallows_watch_service_error():
    service = _FakeService(error=WatchServiceError("watch start refused: no enabled rules"))
    assembly = _FakeAssembly(service)
    audit = _FakeAuditLog()

    # Must not raise and must not record a success audit row.
    _run(_FakeSettings(True), assembly, audit)

    assert service.start_calls == 1
    assert audit.records == []


def test_autostart_swallows_unexpected_errors():
    service = _FakeService(error=RuntimeError("db exploded"))
    assembly = _FakeAssembly(service)
    audit = _FakeAuditLog()

    _run(_FakeSettings(True), assembly, audit)

    assert service.start_calls == 1
    assert audit.records == []


def test_autostart_setting_lookup_failure_never_blocks():
    class _BrokenSettings:
        def get(self, key):
            raise RuntimeError("settings table missing")

    service = _FakeService()
    assembly = _FakeAssembly(service)

    _run(_BrokenSettings(), assembly, _FakeAuditLog())

    assert service.start_calls == 0


# ── lifespan wiring ──────────────────────────────────────────────


def test_lifespan_invokes_autostart_before_serving(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-that-is-at-least-32-bytes",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(
                os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations"
            )
        ),
    )
    with patch("web_admin.app._autostart_watch_service", new=AsyncMock()) as auto:
        app = create_app(config)
        with TestClient(app):
            pass

    auto.assert_awaited_once()
    kwargs = auto.await_args.kwargs
    assert kwargs["assembly"] is app.state.watch_assembly
    assert kwargs["settings_service"] is app.state.settings
