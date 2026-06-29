from __future__ import annotations

import json
import os
from pathlib import Path

from ai_comment_core.api_scraper import LinuxDoAPIClient


class FakeCookieManager:
    def __init__(self, path: Path) -> None:
        self.cookie_file = path
        self.load_count = 0

    def load_cookies(self):
        self.load_count += 1
        return json.loads(self.cookie_file.read_text(encoding="utf-8"))

    def get_cookie_summary(self):
        cookies = self.load_cookies()
        return {
            "total_cookies": len(cookies),
            "has_auth_cookies": "_t" in cookies and "_forum_session" in cookies,
            "cookie_names": list(cookies),
            "file_exists": self.cookie_file.exists(),
            "file_path": str(self.cookie_file),
        }

    def get_cf_clearance_age_seconds(self):
        return 42


def test_reload_cookies_if_changed_updates_in_memory_cookies(tmp_path):
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(json.dumps({"cf_clearance": "old"}), encoding="utf-8")
    manager = FakeCookieManager(cookie_path)
    client = LinuxDoAPIClient()
    client.cookie_manager = manager
    client.cookies = manager.load_cookies()
    client._cookie_file_mtime_ns = cookie_path.stat().st_mtime_ns

    cookie_path.write_text(json.dumps({"cf_clearance": "new", "_forum_session": "s"}), encoding="utf-8")
    stat = cookie_path.stat()
    os.utime(cookie_path, ns=(stat.st_atime_ns + 1_000_000, stat.st_mtime_ns + 1_000_000))
    client.reload_cookies_if_changed()

    assert client.cookies["cf_clearance"] == "new"
    assert client.cookies["_forum_session"] == "s"


def test_cookie_health_snapshot_exposes_probe_fields(tmp_path):
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(
        json.dumps({"cf_clearance": "cf", "_t": "token", "_forum_session": "session"}),
        encoding="utf-8",
    )
    manager = FakeCookieManager(cookie_path)
    client = LinuxDoAPIClient()
    client.cookie_manager = manager
    client.cookies = manager.load_cookies()
    client._last_cookie_probe = {
        "ok": False,
        "category": "cloudflare_challenge",
        "detail": "Cloudflare challenge response",
        "status_code": 403,
    }

    snapshot = client.cookie_health_snapshot()

    assert snapshot["file_exists"] is True
    assert snapshot["has_cf_clearance"] is True
    assert snapshot["has_auth_cookies"] is True
    assert snapshot["cf_clearance_age_seconds"] == 42
    assert snapshot["last_probe"]["category"] == "cloudflare_challenge"
