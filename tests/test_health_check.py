import sys

import health_check


def test_warning_status_exits_with_warning_code(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_check, "HEALTH_LOG_PATH", tmp_path / "health.jsonl")
    monkeypatch.setattr(
        health_check,
        "run_health_check",
        lambda **_kwargs: {
            "status": "warning",
            "healthy": True,
            "cookies_file_exists": True,
            "has_auth": True,
            "has_cf_clearance": True,
            "cf_clearance_age_hours": 25.0,
            "api_probe": None,
            "cooldown_active": False,
            "failure_streak": 0,
            "errors": ["cf_clearance is old"],
        },
    )
    monkeypatch.setattr(sys, "argv", ["health_check.py", "--quiet"])

    assert health_check.main() == 1


def test_missing_cookie_file_is_reported_as_error(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_check, "HEALTH_LOG_PATH", tmp_path / "health.jsonl")

    class FakeCookieManager:
        def __init__(self):
            self.cookie_file = "/tmp/does-not-exist/cookies.json"

        def load_cookies(self):
            return {}

        def get_cf_clearance_age_seconds(self):
            return None

    monkeypatch.setattr(
        "ai_comment_core.cookie_manager.CookieManager", FakeCookieManager
    )
    monkeypatch.setattr(health_check, "_recent_failure_streak", lambda: 0)

    result = health_check.run_health_check(probe_api=False)

    assert result["cookies_file_exists"] is False
    assert result["status"] == "error"
    assert result["healthy"] is False


def test_api_probe_failure_is_error_even_with_auth(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_check, "HEALTH_LOG_PATH", tmp_path / "health.jsonl")
    monkeypatch.setattr(
        health_check,
        "_load_cookies",
        lambda: {"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"},
    )
    monkeypatch.setattr(health_check, "_cookies_file_exists", lambda: True)
    monkeypatch.setattr(health_check, "_get_cf_clearance_age", lambda: 10)
    monkeypatch.setattr(health_check, "_recent_failure_streak", lambda: 0)
    monkeypatch.setattr(
        health_check,
        "_probe_api",
        lambda: {"ok": False, "status_code": 403, "error": "HTTP 403"},
    )

    result = health_check.run_health_check(probe_api=True)

    assert result["status"] == "error"
    assert result["healthy"] is False
