"""Tests for ``watch_runtime.assembly`` and ``normalize_watch_sources_raw``."""

from __future__ import annotations

import os
import sys
import json
import tempfile
import unittest
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ai_comment_core.settings import PublisherSettings, WatchSettings  # noqa: E402
from watch_runtime.assembly import (  # noqa: E402
    WatchRuntimeAssembly,
    WatchRuntimeConfig,
    WatchRuntimeError,
)
from watch_runtime.builder import build_watch_runtime, normalize_watch_sources_raw  # noqa: E402
from watch_runtime.sources_store import profile_from_sources  # noqa: E402


class TestWatchRuntimeConfigValidation(unittest.TestCase):
    """WatchRuntimeConfig validation via WatchRuntimeAssembly.__init__."""

    def test_missing_db_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path="", watch_profile_path=Path("/tmp/p.json"))
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)

    def test_none_db_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path=None, watch_profile_path=Path("/tmp/p.json"))  # type: ignore[arg-type]
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)

    def test_missing_watch_profile_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path="/tmp/test.db", watch_profile_path=None)  # type: ignore[arg-type]
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)


class TestWatchRuntimeAssemblyConstruction(unittest.TestCase):
    """Construction and lazy initialization semantics."""

    def _make_assembly(self) -> WatchRuntimeAssembly:
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
        )
        return WatchRuntimeAssembly(config)

    def test_construction_does_not_create_store(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._store)

    def test_construction_does_not_create_runtime(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._runtime)

    def test_construction_does_not_create_service(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._service)

    def test_config_accessible(self) -> None:
        assembly = self._make_assembly()
        self.assertEqual(assembly.config.db_path, "/tmp/test.db")


class TestNormalizeWatchSourcesRaw(unittest.TestCase):
    """normalize_watch_sources_raw helper."""

    def test_none_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw(None), "latest")

    def test_blank_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw(""), "latest")

    def test_whitespace_only_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("   "), "latest")

    def test_valid_string_preserved(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("42,100"), "42,100")

    def test_valid_string_stripped(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("  42  "), "42")


class TestAssemblyClose(unittest.TestCase):
    """Assembly.close() lifecycle."""

    def _make_assembly(self) -> WatchRuntimeAssembly:
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
        )
        return WatchRuntimeAssembly(config)

    def test_close_on_fresh_assembly_is_noop(self) -> None:
        assembly = self._make_assembly()
        # Should not raise
        assembly.close()

    def test_close_stops_service_and_closes_store(self) -> None:
        assembly = self._make_assembly()
        mock_service = MagicMock()
        mock_store = MagicMock()
        assembly._service = mock_service
        assembly._store = mock_store
        assembly._runtime = {"fake": True}

        assembly.close()

        mock_service.stop.assert_called_once()
        mock_store.close.assert_called_once()
        self.assertIsNone(assembly._service)
        self.assertIsNone(assembly._store)
        self.assertIsNone(assembly._runtime)

    def test_close_tolerates_service_stop_failure(self) -> None:
        assembly = self._make_assembly()
        mock_service = MagicMock()
        mock_service.stop.side_effect = RuntimeError("stop failed")
        mock_store = MagicMock()
        assembly._service = mock_service
        assembly._store = mock_store

        # Should not raise
        assembly.close()
        mock_store.close.assert_called_once()


class TestUpdateSources(unittest.TestCase):
    def test_update_sources_changes_config_and_clears_runtime(self):
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
            sources_raw_override="latest",
        )
        assembly = WatchRuntimeAssembly(config)
        # Simulate a cached runtime
        assembly._runtime = {"fake": True}
        assembly._service = MagicMock()

        assembly.update_sources("tag:lottery,category:deals")

        self.assertEqual(assembly._config.sources_raw_override, "tag:lottery,category:deals")
        self.assertIsNone(assembly._runtime)
        self.assertIsNone(assembly._service)

    def test_update_sources_profile_persists_v2_and_clears_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "sources.json"
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="latest",
            )
            assembly = WatchRuntimeAssembly(config)
            assembly._runtime = {"fake": True}
            assembly._service = MagicMock()
            profile = profile_from_sources(
                [
                    {"raw": "latest", "enabled": True, "interval_minutes": 5},
                    {"raw": "tag:deals", "enabled": False, "interval_minutes": 30},
                ]
            )

            assembly.update_sources_profile(profile)

            self.assertEqual(assembly.config.sources_raw_override, "latest")
            self.assertIsNone(assembly._runtime)
            self.assertIsNone(assembly._service)
            payload = json.loads(sources_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 2)
            self.assertFalse(payload["sources"][1]["enabled"])


class TestReloadRuntime(unittest.TestCase):
    def test_reload_runtime_records_last_reload_at_in_health_snapshot(self):
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
        )
        assembly = WatchRuntimeAssembly(config)
        assembly.runtime = MagicMock(return_value={})  # type: ignore[method-assign]

        assembly.reload_runtime()
        snapshot = assembly.health_snapshot()

        self.assertIsNotNone(snapshot["scheduler"]["last_reload_at"])


def _watch_settings(**overrides) -> WatchSettings:
    values = dict(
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
        judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )
    values.update(overrides)
    return WatchSettings(**values)


def _publisher(**overrides) -> PublisherSettings:
    values = dict(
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
    values.update(overrides)
    return PublisherSettings(**values)


class TestBuildWatchRuntimeCookieHealth(unittest.TestCase):
    def test_warns_when_auth_cookies_are_invalid(self) -> None:
        store = MagicMock()
        store.db_path = ":memory:"
        store.list_dedup_state.return_value = []
        settings = SimpleNamespace(
            watch=_watch_settings(),
            monitoring=SimpleNamespace(monitor_sources_raw="latest"),
            ai_reply=SimpleNamespace(relevance_threshold=0.0),
            publisher=_publisher(),
        )
        api_client = MagicMock()
        api_client.has_valid_auth_cookies.return_value = False
        api_client.cookie_manager.get_cookie_summary.return_value = {
            "has_auth_cookies": False,
            "total_cookies": 0,
            "file_path": "/tmp/cookies.json",
        }

        with patch("ai_comment_core.api_scraper.LinuxDoAPIClient", return_value=api_client):
            with self.assertLogs("watch_runtime.builder", level="WARNING") as logs:
                build_watch_runtime(
                    store,
                    settings=settings,
                    enable_semantic_judge=False,
                )

        self.assertIn("cookie health check FAILED", "\n".join(logs.output))


class _SettingsAware:
    def __init__(self) -> None:
        self.settings = None

    def update_settings(self, settings) -> None:
        self.settings = settings


class _NotifierAware(_SettingsAware):
    def __init__(self) -> None:
        super().__init__()
        self.notifier = None

    def update_notifier(self, notifier) -> None:
        self.notifier = notifier


class _Notifier:
    def __init__(self) -> None:
        self.channels = []

    def update_channels(self, channels) -> None:
        self.channels = list(channels)


class TestRuntimeSystemAlertConfig(unittest.TestCase):
    def test_runtime_uses_configured_system_alert_threshold_and_cooldown(self) -> None:
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
                settings_loader=lambda: SimpleNamespace(
                    watch=_watch_settings(),
                    monitoring=SimpleNamespace(monitor_sources_raw="latest"),
                    ai_reply=SimpleNamespace(relevance_threshold=0.0),
                    publisher=_publisher(),
                ),
                system_alert_hook=lambda event: None,
            )
        )
        assembly._store = MagicMock()

        cfg = SimpleNamespace(
            site_health_alert_threshold=7,
            site_health_alert_cooldown_seconds=7200,
        )
        with patch("watch_runtime.builder.build_watch_runtime", return_value={}), patch(
            "watch_runtime.assembly.cfg", cfg
        ):
            runtime = assembly.runtime()

        dispatcher = runtime["system_alert_dispatcher"]
        self.assertEqual(dispatcher._threshold, 7)
        self.assertEqual(dispatcher._cooldown_seconds, 7200)


class TestRuntimeSettingsHotUpdate(unittest.TestCase):
    def test_update_runtime_settings_mutates_cached_components_without_restart(self):
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
                enable_semantic_judge=True,
            )
        )
        scanner = _SettingsAware()
        pipeline = _SettingsAware()
        dedup = _SettingsAware()
        push_strategy = _NotifierAware()
        notifier = _Notifier()
        service = MagicMock()
        assembly._service = service
        assembly._runtime = {
            "scanner": scanner,
            "pipeline": pipeline,
            "dedup": dedup,
            "push_strategy": push_strategy,
            "notifier": notifier,
            "semantic_judge": object(),
        }
        settings = SimpleNamespace(
            watch=_watch_settings(instant_push_score_threshold=4.0),
            publisher=_publisher(wechat_webhook="https://example.com/updated"),
            ai_reply=SimpleNamespace(relevance_threshold=0.0),
        )

        self.assertTrue(assembly.update_runtime_settings(settings))

        for component in (scanner, pipeline, dedup, push_strategy):
            self.assertIs(component.settings, settings.watch)
        self.assertIs(push_strategy.notifier, notifier)
        self.assertEqual([channel.name for channel in notifier.channels], ["webhook", "email"])
        self.assertIsNone(assembly._runtime["semantic_judge"])
        service.stop.assert_not_called()

    def test_update_runtime_settings_noops_before_runtime_construction(self):
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
            )
        )
        settings = SimpleNamespace(
            watch=_watch_settings(),
            publisher=_publisher(),
            ai_reply=SimpleNamespace(relevance_threshold=0.0),
        )

        self.assertFalse(assembly.update_runtime_settings(settings))

    def test_runtime_update_applies_semantic_accuracy_settings(self):
        class FakeJudge:
            def __init__(self):
                self.calls = []

            def reconfigure(self, **kwargs):
                self.calls.append(kwargs)

        fake_judge = FakeJudge()
        runtime = {
            "scanner": SimpleNamespace(update_settings=lambda _settings: None),
            "pipeline": SimpleNamespace(update_settings=lambda _settings: None),
            "dedup": SimpleNamespace(update_settings=lambda _settings: None),
            "push_strategy": SimpleNamespace(
                update_settings=lambda _settings: None,
                update_notifier=lambda _notifier: None,
            ),
            "notifier": SimpleNamespace(update_channels=lambda _channels: None),
            "semantic_judge": fake_judge,
        }
        settings = SimpleNamespace(
            watch=SimpleNamespace(
                max_replies_per_topic=4,
                llm_cache_ttl_hours=12.0,
                llm_daily_token_budget=100,
                llm_marginal_only=True,
                llm_marginal_band=1.5,
                judge_system_prompt="system",
                judge_user_prompt_template="user {count} {items_text}",
            ),
            ai_reply=SimpleNamespace(relevance_threshold=0.8),
            publisher=SimpleNamespace(),
        )
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(db_path=":memory:", watch_profile_path=Path("profile.json"))
        )
        assembly._runtime = runtime

        from unittest.mock import patch

        with patch.object(
            WatchRuntimeAssembly,
            "_build_notifier_channels",
            return_value=[],
        ), patch(
            "ai_comment_core.ai.factory.build_ai_service_from_settings",
            return_value=object(),
        ):
            self.assertTrue(assembly.update_runtime_settings(settings))

        self.assertIs(runtime["marginal_only"], True)
        self.assertEqual(runtime["marginal_band"], 1.5)
        self.assertEqual(runtime["relevance_threshold"], 0.8)
        self.assertIn("cache", fake_judge.calls[-1])
        self.assertIn("budget_checker", fake_judge.calls[-1])
        self.assertEqual(fake_judge.calls[-1]["system_prompt"], "system")
        self.assertEqual(
            fake_judge.calls[-1]["user_prompt_template"],
            "user {count} {items_text}",
        )


class TestServiceCallbackWiring(unittest.TestCase):
    def test_session_guard_probe_runs_off_scan_critical_path(self):
        configured_socket = Path("/configured/worker.sock")
        configured_profile = Path("/configured/profile")
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
                browser_worker_socket_path=configured_socket,
                browser_worker_profile_path=configured_profile,
            )
        )
        runtime: dict = {"fake": True}
        assembly._runtime = runtime
        assembly._store = MagicMock()
        calls: list[str] = []
        health_init: dict = {}
        health_started = threading.Event()
        release_health = threading.Event()

        class FakeWatchService:
            def __init__(self, *, schedule_provider, enabled_rule_count_provider, scan_callback, push_callback):
                self.scan_callback = scan_callback
                self.push_callback = push_callback

        class Health:
            online = SimpleNamespace(
                category="ok",
                detail="ok",
                forum_auth_ready=True,
                cf_ready=True,
            )
            worker = SimpleNamespace(socket_ok=True)

            @staticmethod
            def to_dict():
                return {"online": {"category": "ok"}, "worker": {"socket_ok": True}}

        class SlowHealthService:
            def __init__(self, **kwargs):
                health_init.update(kwargs)

            def build(self, **_kwargs):
                health_started.set()
                release_health.wait(timeout=1)
                return Health()

        async def fake_scan_tick(**_kwargs):
            calls.append("watch_scan")

        async def fake_cdkey_tick(**_kwargs):
            calls.append("cdkey_scan")

        async def fake_cdkey_claim_tick(**_kwargs):
            calls.append("cdkey_claim")

        worker_paths = {
            "api_cookie_path": Path("/tmp/api-cookies.json"),
            "browser_cookie_path": Path("/tmp/browser-cookies.json"),
            "worker_socket_path": Path("/tmp/worker.sock"),
            "worker_profile_path": Path("/tmp/worker-profile"),
        }
        with patch("content_watch.service.WatchService", FakeWatchService), patch(
            "watch_runtime.ticks.run_scan_tick", fake_scan_tick
        ), patch("watch_runtime.cdkey_tick.run_cdkey_scan_tick", fake_cdkey_tick), patch(
            "watch_runtime.cdkey_tick.run_cdkey_claim_tick", fake_cdkey_claim_tick
        ), patch(
            "web_admin.services.session_health.default_paths", return_value=worker_paths
        ), patch(
            "web_admin.services.session_health.SessionHealthService", SlowHealthService
        ):
            service = assembly.service()

            async def scenario():
                # If guard health were awaited here, this call would deadlock
                # until ``release_health`` is set below.
                await asyncio.wait_for(service.scan_callback(), timeout=0.2)
                self.assertEqual(calls, ["watch_scan", "cdkey_scan", "cdkey_claim"])
                await asyncio.wait_for(asyncio.to_thread(health_started.wait, 0.5), timeout=0.6)
                self.assertNotIn("session_health", runtime)
                release_health.set()
                for _ in range(20):
                    if "session_health" in runtime:
                        break
                    await asyncio.sleep(0.01)
                self.assertIn("session_health", runtime)
                self.assertEqual(health_init["worker_socket_path"], configured_socket)
                self.assertEqual(health_init["worker_profile_path"], configured_profile)

            asyncio.run(scenario())

    def test_service_scan_runs_watch_cdkey_claim_and_keeps_push_callback(self):
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
            )
        )
        assembly._runtime = {"fake": True}
        assembly._store = MagicMock()
        calls: list[str] = []

        class FakeWatchService:
            def __init__(
                self,
                *,
                schedule_provider,
                enabled_rule_count_provider,
                scan_callback,
                push_callback,
            ):
                self.scan_callback = scan_callback
                self.push_callback = push_callback

        async def fake_scan_tick(**kwargs):
            calls.append("watch_scan")

        async def fake_cdkey_tick(**kwargs):
            calls.append("cdkey_scan")

        async def fake_cdkey_claim_tick(**kwargs):
            calls.append("cdkey_claim")

        def fake_push_tick(**kwargs):
            calls.append("push")

        with patch("content_watch.service.WatchService", FakeWatchService), patch(
            "watch_runtime.ticks.run_scan_tick", fake_scan_tick
        ), patch("watch_runtime.cdkey_tick.run_cdkey_scan_tick", fake_cdkey_tick), patch(
            "watch_runtime.cdkey_tick.run_cdkey_claim_tick", fake_cdkey_claim_tick
        ), patch(
            "watch_runtime.ticks.run_push_tick", fake_push_tick
        ):
            service = assembly.service()
            asyncio.run(service.scan_callback())
            service.push_callback()

        self.assertEqual(calls, ["watch_scan", "cdkey_scan", "cdkey_claim", "push"])

    def test_service_scan_still_runs_cdkey_and_claim_when_watch_scan_fails(self):
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
            )
        )
        assembly._runtime = {"fake": True}
        assembly._store = MagicMock()
        calls: list[str] = []

        class FakeWatchService:
            def __init__(
                self,
                *,
                schedule_provider,
                enabled_rule_count_provider,
                scan_callback,
                push_callback,
            ):
                self.scan_callback = scan_callback
                self.push_callback = push_callback

        async def failing_scan_tick(**kwargs):
            calls.append("watch_scan")
            raise RuntimeError("watch failed")

        async def fake_cdkey_tick(**kwargs):
            calls.append("cdkey_scan")

        async def fake_cdkey_claim_tick(**kwargs):
            calls.append("cdkey_claim")

        with patch("content_watch.service.WatchService", FakeWatchService), patch(
            "watch_runtime.ticks.run_scan_tick", failing_scan_tick
        ), patch("watch_runtime.cdkey_tick.run_cdkey_scan_tick", fake_cdkey_tick), patch(
            "watch_runtime.cdkey_tick.run_cdkey_claim_tick", fake_cdkey_claim_tick
        ):
            service = assembly.service()
            with self.assertRaisesRegex(RuntimeError, "watch failed"):
                asyncio.run(service.scan_callback())

        self.assertEqual(calls, ["watch_scan", "cdkey_scan", "cdkey_claim"])


class TestSessionGuardAlertWiring(unittest.TestCase):
    """R3 (07-26): alert_worker / alert_auth reach the system alert dispatcher."""

    @staticmethod
    def _runtime(delivered: list, *, threshold: int = 3, clock=None) -> dict:
        from datetime import datetime, timezone

        from watch_runtime.system_alerts import SystemAlertDispatcher

        dispatcher = SystemAlertDispatcher(
            threshold=threshold,
            cooldown_seconds=3600,
            deliver=delivered.append,
            clock=clock or (lambda: datetime(2026, 7, 26, 12, tzinfo=timezone.utc)),
        )
        return {"system_alert_dispatcher": dispatcher}

    @staticmethod
    def _action(kind: str, category: str, detail: str = "detail"):
        return SimpleNamespace(kind=kind, category=category, detail=detail)

    def test_alert_worker_emits_session_event_after_threshold(self) -> None:
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=3)
        action = self._action("alert_worker", "worker_unavailable", "socket refused")

        _emit_session_alert(runtime, action)
        _emit_session_alert(runtime, action)
        self.assertEqual(delivered, [])
        _emit_session_alert(runtime, action)

        self.assertEqual(len(delivered), 1)
        event = delivered[0]
        self.assertEqual(event.component, "session")
        self.assertEqual(event.key, "worker_unavailable")
        self.assertEqual(event.status, "degraded")
        self.assertEqual(event.detail, "socket refused")
        self.assertTrue(event.notify_external)

    def test_alert_auth_emits_session_event(self) -> None:
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=1)

        _emit_session_alert(runtime, self._action("alert_auth", "auth_expired"))

        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].key, "auth_expired")
        self.assertEqual(delivered[0].category, "auth_expired")
        self.assertTrue(delivered[0].notify_external)

    def test_recovery_emits_ok_event_and_resets_streak(self) -> None:
        from datetime import datetime, timedelta, timezone

        from watch_runtime.assembly import _emit_session_alert

        now = datetime(2026, 7, 26, 12, tzinfo=timezone.utc)
        current = {"value": now}
        delivered: list = []
        runtime = self._runtime(
            delivered, threshold=2, clock=lambda: current["value"]
        )
        degraded = self._action("alert_worker", "worker_unavailable")

        _emit_session_alert(runtime, degraded)
        _emit_session_alert(runtime, degraded)
        self.assertEqual(len(delivered), 1)

        _emit_session_alert(runtime, self._action("none", "ok", "healthy"))

        self.assertEqual([e.status for e in delivered], ["degraded", "ok"])
        self.assertTrue(delivered[-1].notify_external)
        # Streak was reset: past the cooldown it takes threshold rounds again.
        current["value"] = now + timedelta(seconds=3601)
        _emit_session_alert(runtime, degraded)
        self.assertEqual(len(delivered), 2)
        _emit_session_alert(runtime, degraded)
        self.assertEqual(len(delivered), 3)

    def test_healthy_without_open_alert_stays_silent(self) -> None:
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=1)

        _emit_session_alert(runtime, self._action("none", "ok", "healthy"))

        self.assertEqual(delivered, [])

    def test_alternating_categories_accumulate_independently(self) -> None:
        """R2 (task 07-26-watch): streaks are per-category.

        The old single-entry dict meant alternating worker_unavailable /
        auth_expired probes cleared each other's count, so a permanently
        degraded session never reached the threshold and never alerted.
        """
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=2)

        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))
        _emit_session_alert(runtime, self._action("alert_auth", "auth_expired"))
        self.assertEqual(delivered, [])

        # Second worker_unavailable reaches the threshold despite the
        # interleaved auth_expired probe.
        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))
        self.assertEqual([e.key for e in delivered], ["worker_unavailable"])

        # And auth_expired keeps its own count too.
        _emit_session_alert(runtime, self._action("alert_auth", "auth_expired"))
        self.assertEqual(
            [e.key for e in delivered], ["worker_unavailable", "auth_expired"]
        )
        self.assertEqual(
            runtime["_session_alert_streaks"],
            {"worker_unavailable": 2, "auth_expired": 2},
        )

    def test_ok_clears_all_category_streaks(self) -> None:
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=3)

        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))
        _emit_session_alert(runtime, self._action("alert_auth", "auth_expired"))
        _emit_session_alert(runtime, self._action("none", "ok", "healthy"))

        self.assertEqual(runtime["_session_alert_streaks"], {})

    def test_non_alert_non_ok_kind_keeps_streaks(self) -> None:
        """enqueue_warmup between alert probes must not reset the count (R2)."""
        from watch_runtime.assembly import _emit_session_alert

        delivered: list = []
        runtime = self._runtime(delivered, threshold=2)

        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))
        _emit_session_alert(
            runtime, self._action("enqueue_warmup", "challenge_required")
        )
        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))

        self.assertEqual([e.key for e in delivered], ["worker_unavailable"])

    def test_missing_dispatcher_is_a_noop(self) -> None:
        from watch_runtime.assembly import _emit_session_alert

        runtime: dict = {}
        _emit_session_alert(runtime, self._action("alert_worker", "worker_unavailable"))
        self.assertIsNone(runtime.get("_session_alert_streaks"))


class TestCDKeyOnlyStartup(unittest.TestCase):
    def test_enabled_rule_count_includes_enabled_cdkey_monitor(self):
        assembly = WatchRuntimeAssembly(
            WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path("/tmp/profile.json"),
            )
        )
        store = MagicMock()
        store.summarize_status.return_value = SimpleNamespace(active_rule_count=0)
        store.list_rules.return_value = []
        store.get_cdkey_settings.return_value = {"enabled": True}
        assembly._store = store

        self.assertEqual(assembly.enabled_rule_count(), 1)


if __name__ == "__main__":
    unittest.main()
