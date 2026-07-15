import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from watch_runtime.session_guard import (
    BackgroundRecoveryState,
    decide_recovery,
    run_cf_recovery,
    schedule_background_cf_recovery,
    should_start_background_recovery,
    RecoveryAction,
)
from web_admin.services.cookie_store import atomic_write_cookies


def test_decide_recovery_worker_down() -> None:
    action = decide_recovery(
        {
            "online": {"category": "ok", "forum_auth_ready": True, "cf_ready": True, "detail": ""},
            "worker": {"socket_ok": False},
        }
    )
    assert action.kind == "alert_worker"
    assert action.category == "worker_unavailable"


def test_decide_recovery_stale_socket_worker_probe_failure_is_alerted() -> None:
    action = decide_recovery(
        {
            "online": {
                "category": "worker_unavailable",
                "forum_auth_ready": False,
                "cf_ready": False,
                "detail": "connection refused",
            },
            "worker": {"socket_ok": True},
        }
    )

    assert action.kind == "alert_worker"
    assert action.category == "worker_unavailable"


def test_decide_recovery_challenge() -> None:
    action = decide_recovery(
        {
            "online": {
                "category": "challenge_required",
                "forum_auth_ready": False,
                "cf_ready": False,
                "detail": "cf",
            },
            "worker": {"socket_ok": True},
        }
    )
    assert action.kind == "enqueue_warmup"


def test_decide_recovery_auth_expired() -> None:
    action = decide_recovery(
        {
            "online": {
                "category": "auth_expired",
                "forum_auth_ready": False,
                "cf_ready": True,
                "detail": "expired",
            },
            "worker": {"socket_ok": True},
        }
    )
    assert action.kind == "alert_auth"


def test_decide_recovery_ok() -> None:
    action = decide_recovery(
        {
            "online": {
                "category": "ok",
                "forum_auth_ready": True,
                "cf_ready": True,
                "detail": "ok",
            },
            "worker": {"socket_ok": True},
        }
    )
    assert action.kind == "none"


def test_should_start_background_recovery_cooldown() -> None:
    action = RecoveryAction("enqueue_warmup", "challenge_required", "x")
    state = BackgroundRecoveryState(running=False, last_started=1000.0)
    assert (
        should_start_background_recovery(
            action, state, now=1000.0 + 10, cooldown_seconds=300
        )
        is False
    )
    assert (
        should_start_background_recovery(
            action, state, now=1000.0 + 301, cooldown_seconds=300
        )
        is True
    )


def test_should_not_start_when_running() -> None:
    action = RecoveryAction("enqueue_warmup", "challenge_required", "x")
    state = BackgroundRecoveryState(running=True, last_started=0.0)
    assert should_start_background_recovery(action, state, now=10_000) is False


@pytest.mark.asyncio
async def test_run_cf_recovery_exports_after_ensure(tmp_path: Path) -> None:
    sock = tmp_path / "w.sock"
    sock.write_text("")
    api = tmp_path / "cookies.json"

    ensure_resp = MagicMock()
    ensure_resp.ok = True
    ensure_resp.result = {
        "cf_ready": True,
        "cookie_names": ["cf_clearance"],
        "has_cf": True,
        "has_auth": False,
    }
    ensure_resp.error = None

    export_resp = MagicMock()
    export_resp.ok = True
    export_resp.result = {
        "cookies": {"cf_clearance": "cf-value", "_t": "t", "_forum_session": "s"},
        "cookie_names": ["_forum_session", "_t", "cf_clearance"],
    }
    export_resp.error = None

    client = MagicMock()
    client.call = AsyncMock(side_effect=[ensure_resp, export_resp])

    with patch("browser_worker.client.BrowserWorkerClient", return_value=client):
        result = await run_cf_recovery(
            worker_socket_path=sock,
            api_cookie_path=api,
            deadline_ms=1000,
        )
    assert result["success"] is True
    assert api.exists()
    # values written to file but not returned as raw dump in detail
    assert "cf-value" not in result["detail"]
    assert "cf_clearance" in result["cookie_names"]


@pytest.mark.asyncio
async def test_run_cf_recovery_does_not_replace_existing_cookie_without_clearance(tmp_path: Path) -> None:
    sock = tmp_path / "w.sock"
    sock.write_text("")
    api = tmp_path / "cookies.json"
    atomic_write_cookies(
        api,
        {"cf_clearance": "previous", "_t": "old-t", "_forum_session": "old-s"},
    )

    ensure_resp = MagicMock(ok=True, error=None)
    ensure_resp.result = {"cf_ready": True, "cookie_names": ["cf_clearance"]}
    export_resp = MagicMock(ok=True, error=None)
    export_resp.result = {"cookies": {"_t": "new-t", "_forum_session": "new-s"}}
    client = MagicMock()
    client.call = AsyncMock(side_effect=[ensure_resp, export_resp])

    with patch("browser_worker.client.BrowserWorkerClient", return_value=client):
        result = await run_cf_recovery(worker_socket_path=sock, api_cookie_path=api)

    assert result["success"] is False
    assert result["category"] == "challenge_required"
    assert json.loads(api.read_text())["cf_clearance"] == "previous"


def test_schedule_background_cf_recovery_sets_running(tmp_path: Path) -> None:
    loop = asyncio.new_event_loop()
    state = BackgroundRecoveryState()
    sock = tmp_path / "w.sock"
    sock.write_text("")
    api = tmp_path / "c.json"

    async def _fake_recovery(**kwargs):
        return {"success": True, "detail": "ok", "stage": "done"}

    try:
        with patch(
            "watch_runtime.session_guard.run_cf_recovery",
            side_effect=_fake_recovery,
        ):
            started = schedule_background_cf_recovery(
                loop=loop,
                state=state,
                worker_socket_path=sock,
                api_cookie_path=api,
                cooldown_seconds=0,
            )
            assert started is True
            assert state.running is True
            # let task finish
            loop.run_until_complete(asyncio.sleep(0.05))
            assert state.running is False
            assert state.last_result == "ok"
    finally:
        loop.close()
