"""Unit tests for CookieManager cf_clearance TTL tracking (CF-7)."""

import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from linuxdo.cookie_manager import CookieManager


@pytest.fixture
def cookie_manager(tmp_path):
    """CookieManager pointed at a scratch directory so tests don't touch
    the dev user_data dir or any real cf_clearance state.

    cfg.user_data_dir is frozen, so we can't monkeypatch it. Instead we
    override cookie_file/meta_file on the instance after __init__ runs —
    CookieManager only reads cfg in __init__, and every subsequent read
    goes through self.cookie_file / self.meta_file.
    """
    mgr = CookieManager()
    mgr.cookie_file = tmp_path / "cookies.json"
    mgr.meta_file = Path(str(mgr.cookie_file) + ".meta.json")
    return mgr


class TestCfClearanceAgeTracking:
    """CF-7 DoD: age tracked on save, None when unknown, refreshed on value change."""

    def test_age_is_none_when_no_meta_file_exists(self, cookie_manager):
        """Fresh install / legacy cookies.json: don't pretend to know the age."""
        assert cookie_manager.get_cf_clearance_age_seconds() is None

    def test_age_is_none_when_no_cf_clearance_in_cookies(self, cookie_manager):
        cookie_manager.save_cookies({"_t": "token"})  # no cf_clearance
        assert cookie_manager.get_cf_clearance_age_seconds() is None

    def test_age_starts_at_zero_after_first_save(self, cookie_manager):
        """Saving cf_clearance records issued_at; age ≈ 0 immediately after."""
        cookie_manager.save_cookies({"_t": "t", "cf_clearance": "v1"})
        age = cookie_manager.get_cf_clearance_age_seconds()
        assert age is not None
        assert 0 <= age <= 2  # allow for slow CI

    def test_age_grows_over_time_without_rotation(self, cookie_manager, monkeypatch):
        """Same cf_clearance value across saves: issued_at is preserved so
        age reflects actual Cloudflare-side life, not our last touch."""
        fake_now = [1_000_000]
        monkeypatch.setattr("linuxdo.cookie_manager.time.time", lambda: fake_now[0])
        cookie_manager.save_cookies({"cf_clearance": "stable"})
        fake_now[0] += 1800  # 30 min later
        cookie_manager.save_cookies({"cf_clearance": "stable", "_t": "new"})
        age = cookie_manager.get_cf_clearance_age_seconds()
        assert age == 1800

    def test_age_resets_when_cf_clearance_value_changes(self, cookie_manager, monkeypatch):
        """Cloudflare issued a new clearance → start a fresh TTL clock."""
        fake_now = [1_000_000]
        monkeypatch.setattr("linuxdo.cookie_manager.time.time", lambda: fake_now[0])
        cookie_manager.save_cookies({"cf_clearance": "v1"})
        fake_now[0] += 3600
        cookie_manager.save_cookies({"cf_clearance": "v2"})
        age = cookie_manager.get_cf_clearance_age_seconds()
        # Fresh clearance → age is 0 relative to fake_now
        assert age == 0

    def test_age_is_none_when_tracked_value_drifts_from_disk(self, cookie_manager):
        """If something else rewrote cookies.json without going through
        save_cookies, the meta file's tracked value won't match. Safer to
        return None than to report a stale age the caller might act on."""
        cookie_manager.save_cookies({"cf_clearance": "v1"})
        # Out-of-band tamper: write a different cf_clearance directly
        cookie_manager.cookie_file.write_text(
            json.dumps({"cf_clearance": "tampered"}), encoding="utf-8"
        )
        assert cookie_manager.get_cf_clearance_age_seconds() is None

    def test_clear_cookies_also_drops_meta(self, cookie_manager):
        """Otherwise a stale issued_at would fool the next TTL check after
        the user deliberately cleared state."""
        cookie_manager.save_cookies({"cf_clearance": "v1"})
        assert cookie_manager.meta_file.exists()
        cookie_manager.clear_cookies()
        assert not cookie_manager.meta_file.exists()
