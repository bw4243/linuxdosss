import subprocess
import sys

from scripts.watch_observe_once import build_observation_summary, run_observation


def test_build_observation_summary_records_start_stop_and_status() -> None:
    summary = build_observation_summary(
        start_status=200,
        start_body={"detail": "Watch started"},
        stop_status=200,
        stop_body={"detail": "Watch stopped"},
        final_status={"running": False, "pending_count": 0},
    )

    assert summary["started"] is True
    assert summary["stopped"] is True
    assert summary["final_pending_count"] == 0


def test_cli_refuses_live_watch_without_confirmation() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/watch_observe_once.py",
            "--base-url",
            "http://127.0.0.1:9999",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 2
    assert (
        "Refusing to start live watch without --confirm-live-watch"
        in completed.stderr
    )


def test_run_observation_starts_checks_stops_and_reports_final_status() -> None:
    calls: list[tuple[str, str]] = []
    responses = {
        ("POST", "http://admin.test/watch/start"): (
            200,
            {"detail": "Watch started"},
        ),
        ("GET", "http://admin.test/watch/status"): (
            200,
            {"running": True, "pending_count": 3},
        ),
        ("POST", "http://admin.test/watch/stop"): (
            200,
            {"detail": "Watch stopped"},
        ),
    }

    def request_json(method: str, url: str) -> tuple[int, dict[str, object]]:
        calls.append((method, url))
        if method == "GET":
            return 200, {"running": len(calls) < 4, "pending_count": 0}
        return responses[(method, url)]

    summary = run_observation(
        base_url="http://admin.test",
        confirm_live_watch=True,
        observe_seconds=0,
        request_json=request_json,
        sleep=lambda _seconds: None,
    )

    assert calls == [
        ("POST", "http://admin.test/watch/start"),
        ("GET", "http://admin.test/watch/status"),
        ("POST", "http://admin.test/watch/stop"),
        ("GET", "http://admin.test/watch/status"),
    ]
    assert summary["started"] is True
    assert summary["stopped"] is True
    assert summary["final_running"] is False
