from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.watchdog_web_admin import (
    EXIT_DEGRADED,
    EXIT_HEALTHY,
    EXIT_RECOVERED,
    WatchdogConfig,
    WatchdogDecision,
    decide_action,
    login_for_token,
    run_watchdog,
)


def _status(
    *,
    running: bool = True,
    keyword_stale: bool = False,
    cdkey_stale: bool = False,
    keyword_error: str | None = None,
    cdkey_error: str | None = None,
    keyword_category: str | None = None,
    cdkey_category: str | None = None,
) -> dict:
    return {
        "runtime": {"process": {"likely_running": running}},
        "keyword": {
            "latest_error": keyword_error,
            "health": {
                "stale": keyword_stale,
                "latest_error_category": keyword_category,
            },
        },
        "cdkey": {
            "latest_error": cdkey_error,
            "health": {
                "stale": cdkey_stale,
                "latest_error_category": cdkey_category,
            },
        },
    }


def test_decide_action_healthy_when_process_http_and_runs_ok() -> None:
    decision = decide_action(
        status=_status(),
        http_ok=True,
        has_watch_credentials=False,
    )

    assert decision == WatchdogDecision(
        action="none",
        exit_code=EXIT_HEALTHY,
        reason="healthy",
        operator_required=False,
    )


def test_decide_action_starts_process_when_missing() -> None:
    decision = decide_action(
        status=_status(running=False),
        http_ok=False,
        has_watch_credentials=False,
    )

    assert decision.action == "start_process"
    assert decision.exit_code == EXIT_RECOVERED
    assert decision.operator_required is False


def test_decide_action_restarts_process_when_http_unhealthy() -> None:
    decision = decide_action(
        status=_status(running=True),
        http_ok=False,
        has_watch_credentials=False,
    )

    assert decision.action == "restart_process"
    assert decision.exit_code == EXIT_RECOVERED
    assert decision.operator_required is False


def test_decide_action_restarts_watch_when_stale_and_credentials_available() -> None:
    decision = decide_action(
        status=_status(keyword_stale=True),
        http_ok=True,
        has_watch_credentials=True,
    )

    assert decision.action == "restart_watch"
    assert decision.exit_code == EXIT_RECOVERED
    assert decision.operator_required is False


def test_decide_action_reports_operator_required_for_stale_without_credentials() -> None:
    decision = decide_action(
        status=_status(cdkey_stale=True),
        http_ok=True,
        has_watch_credentials=False,
    )

    assert decision.action == "operator_required"
    assert decision.exit_code == EXIT_DEGRADED
    assert decision.operator_required is True


def test_decide_action_does_not_restart_for_cloudflare_or_auth_errors() -> None:
    decision = decide_action(
        status=_status(
            keyword_error=(
                "source fetch failed for 'latest' "
                "[cloudflare_challenge status=403] Cloudflare challenge response"
            ),
            keyword_category="cloudflare_challenge",
        ),
        http_ok=True,
        has_watch_credentials=True,
    )

    assert decision.action == "operator_required"
    assert decision.exit_code == EXIT_DEGRADED
    assert decision.reason == "source_blocked_by_auth_or_cloudflare"
    assert decision.operator_required is True


def test_decide_action_requires_operator_for_latest_error_without_credentials() -> None:
    decision = decide_action(
        status=_status(keyword_error="source fetch failed for 'latest' [unknown] boom"),
        http_ok=True,
        has_watch_credentials=False,
    )

    assert decision.action == "operator_required"
    assert decision.exit_code == EXIT_DEGRADED
    assert decision.operator_required is True


def test_decide_action_restarts_watch_for_latest_error_with_credentials() -> None:
    decision = decide_action(
        status=_status(cdkey_error="source fetch failed for 'latest' [unknown] boom"),
        http_ok=True,
        has_watch_credentials=True,
    )

    assert decision.action == "restart_watch"
    assert decision.exit_code == EXIT_RECOVERED


def test_run_watchdog_starts_process_in_dry_run_without_spawning() -> None:
    popen_calls: list[tuple[str, ...]] = []

    def popen(args):
        popen_calls.append(tuple(args))

    result = run_watchdog(
        WatchdogConfig(dry_run=True, start_command=("start-web",)),
        status_loader=lambda _path: _status(running=False),
        http_checker=lambda _config: False,
        popen=popen,
    )

    assert result["action"] == "start_process"
    assert result["executed"] is False
    assert popen_calls == []


def test_run_watchdog_calls_authenticated_watch_restart_when_stale() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def requester(method: str, url: str, *, token=None, payload=None, timeout=10.0):
        calls.append((method, url, payload))
        return 200, {"detail": "Watch restarted"}

    result = run_watchdog(
        WatchdogConfig(base_url="http://admin.test", token="secret"),
        status_loader=lambda _path: _status(keyword_stale=True),
        http_checker=lambda _config: True,
        requester=requester,
    )

    assert result["action"] == "restart_watch"
    assert result["executed"] is True
    assert calls == [("POST", "http://admin.test/watch/restart", None)]


def test_login_returns_access_token_without_printing_secret() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def requester(method: str, url: str, *, token=None, payload=None, timeout=10.0):
        calls.append((method, url, payload))
        return 200, {"access_token": "abc"}

    token = login_for_token(
        WatchdogConfig(
            base_url="http://admin.test",
            username="admin",
            password="admin123",
        ),
        requester=requester,
    )

    assert token == "abc"
    assert calls == [
        (
            "POST",
            "http://admin.test/auth/login",
            {"username": "admin", "password": "admin123"},
        )
    ]


def test_cli_dry_run_reports_healthy_status_json(tmp_path: Path) -> None:
    status_path = tmp_path / "status.json"
    status_path.write_text(json.dumps(_status()), encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/watchdog_web_admin.py",
            "--dry-run",
            "--status-json",
            str(status_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0
    assert '"action": "none"' in completed.stdout


def test_cli_dry_run_returns_degraded_for_stale_without_credentials(tmp_path: Path) -> None:
    status_path = tmp_path / "status.json"
    status_path.write_text(
        json.dumps(_status(keyword_stale=True)),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/watchdog_web_admin.py",
            "--dry-run",
            "--status-json",
            str(status_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 3
    assert "operator_required" in completed.stdout
