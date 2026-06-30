"""Tests for Cloudflare-related auth and diagnostics behavior."""

from unittest.mock import Mock, patch

import pytest

import check_cf_challenge
import check_topic
from linuxdo.api_scraper import LinuxDoAPIClient


class MockResponse:
    """Minimal response object for LinuxDoAPIClient tests."""

    def __init__(self, status_code, json_data=None, text="", headers=None, cookies=None):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self.headers = headers or {}
        self.cookies = cookies or {}

    def json(self):
        if self._json_data is None:
            raise ValueError("no json payload")
        return self._json_data


class TestLinuxDoAPIClientCloudflare:
    """Verify write readiness and impersonation behavior."""

    def setup_method(self):
        self.client = LinuxDoAPIClient()
        self.client.base_url = "https://linux.do"
        self.client.cookies = {
            "_t": "token",
            "_forum_session": "session",
        }

    def test_check_login_status_requires_cf_clearance_for_write_flows(self):
        response = MockResponse(200, json_data={"user": {"id": 1}})

        with patch.object(self.client, "_make_request", return_value=response):
            assert self.client.check_login_status(require_cf_clearance=True) is False

    def test_check_login_status_accepts_write_ready_cookie_set(self):
        self.client.cookies["cf_clearance"] = "clearance"
        response = MockResponse(200, json_data={"user": {"id": 1}})

        with patch.object(self.client, "_make_request", return_value=response):
            assert self.client.check_login_status(require_cf_clearance=True) is True

    def test_check_login_status_rejects_anonymous_200_even_with_auth_cookies(self):
        """session/current.json can return 200 with anonymous payloads; don't
        trust leftover cookies over the live endpoint in that case."""
        self.client.cookies["cf_clearance"] = "clearance"
        response = MockResponse(200, json_data={"message": "ok"})

        with patch.object(self.client, "_make_request", return_value=response):
            assert self.client.check_login_status(require_cf_clearance=True) is False

    def test_has_valid_auth_cookies_rejects_missing_core(self):
        self.client.cookies = {"_t": "token"}  # _forum_session absent
        assert self.client.has_valid_auth_cookies() is False
        assert self.client.has_valid_auth_cookies(require_cf_clearance=True) is False

    def test_has_valid_auth_cookies_accepts_core_when_not_requiring_clearance(self):
        # default case: core cookies present, cf_clearance absent
        assert self.client.has_valid_auth_cookies() is True
        assert self.client.has_valid_auth_cookies(require_cf_clearance=False) is True

    def test_has_valid_auth_cookies_requires_cf_clearance_for_write_flows(self):
        assert self.client.has_valid_auth_cookies(require_cf_clearance=True) is False
        self.client.cookies["cf_clearance"] = "clearance"
        assert self.client.has_valid_auth_cookies(require_cf_clearance=True) is True

    def test_is_cloudflare_challenge_header_signal(self):
        resp = MockResponse(403, headers={"cf-mitigated": "challenge"})
        assert self.client.is_cloudflare_challenge(resp) is True

    def test_is_cloudflare_challenge_header_case_insensitive(self):
        resp = MockResponse(200, headers={"cf-mitigated": "CHALLENGE"})
        assert self.client.is_cloudflare_challenge(resp) is True

    def test_is_cloudflare_challenge_body_fallback_on_403(self):
        resp = MockResponse(403, text="<html>Attention Required | Cloudflare</html>")
        assert self.client.is_cloudflare_challenge(resp) is True

    def test_is_cloudflare_challenge_false_on_200_without_markers(self):
        resp = MockResponse(200, json_data={"user": {"id": 1}})
        assert self.client.is_cloudflare_challenge(resp) is False

    def test_is_cloudflare_challenge_false_on_plain_403(self):
        # 403 without challenge/cloudflare markers — regular permission denial
        resp = MockResponse(403, text="forbidden: insufficient trust level")
        assert self.client.is_cloudflare_challenge(resp) is False

    def test_make_request_uses_impersonate_derived_from_user_agent(self):
        self.client.headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        self.client.session = Mock()

        response = MockResponse(200)
        self.client.session.request.return_value = response

        self.client._make_request("GET", "https://linux.do/t/123.json")

        assert self.client.session.request.call_args.kwargs["impersonate"] == "chrome123"

    def test_make_request_falls_back_to_stable_impersonation(self):
        self.client.headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/999.0.0.0 Safari/537.36"
        )
        self.client.session = Mock()

        response = MockResponse(200)
        self.client.session.request.side_effect = [
            Exception("impersonate profile not supported"),
            response,
        ]

        self.client._make_request("GET", "https://linux.do/t/123.json")

        first_call = self.client.session.request.call_args_list[0]
        second_call = self.client.session.request.call_args_list[1]
        assert first_call.kwargs["impersonate"] == "chrome999"
        assert second_call.kwargs["impersonate"] == "chrome120"

    def test_make_request_fallback_matches_impersonation_errors_case_insensitively(self):
        self.client.headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/999.0.0.0 Safari/537.36"
        )
        self.client.session = Mock()

        response = MockResponse(200)
        self.client.session.request.side_effect = [
            Exception("IMPERSONATION profile not supported"),
            response,
        ]

        self.client._make_request("GET", "https://linux.do/t/123.json")

        assert self.client.session.request.call_args_list[1].kwargs["impersonate"] == "chrome120"

    def test_derive_impersonate_falls_back_when_ua_lacks_chrome_version(self):
        # non-Chrome UA (Firefox) — must not return "chromeNone" or blow up
        assert self.client._derive_impersonate_from_ua(
            "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"
        ) == "chrome120"
        # empty UA
        assert self.client._derive_impersonate_from_ua("") == "chrome120"

    def test_make_request_env_override_takes_precedence_over_ua_derivation(self, monkeypatch):
        # env override must win over UA-derived impersonate so operators can
        # pin the token to match how the saved cf_clearance was originally minted
        self.client.headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        monkeypatch.setenv("CURL_IMPERSONATE", "chrome116")
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(200)

        self.client._make_request("GET", "https://linux.do/t/123.json")

        assert self.client.session.request.call_args.kwargs["impersonate"] == "chrome116"

    def test_circuit_breaker_thresholds_sourced_from_config(self):
        """CF-8: hardcoded constants (3 failures, 300s cooldown) are gone.
        LinuxDoAPIClient must pull them from cfg so operators can tune without
        editing code."""
        from linuxdo.config import cfg as live_cfg
        # __init__ wired both fields from cfg; snapshot them against cfg now
        assert self.client._circuit_breaker_threshold == live_cfg.circuit_breaker_threshold
        assert self.client._circuit_breaker_timeout == live_cfg.circuit_breaker_timeout_seconds

    def test_cf_challenge_403_raises_when_cdp_refresh_fails(self, monkeypatch):
        """CF-4: when CDP refresh is unavailable AND the 403 is a CF challenge,
        raise CloudflareChallengeError with actionable guidance — not a silent
        403 that callers have to decode themselves."""
        from linuxdo.ai_reply_errors import CloudflareChallengeError
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(
            403, headers={"cf-mitigated": "challenge"}, text="challenge page"
        )
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp", lambda: False)

        with pytest.raises(CloudflareChallengeError) as exc_info:
            self.client._make_request("GET", "https://linux.do/t/123.json")
        # Guidance must name the manual clearance URL or the CDP env var so
        # the user has something to act on.
        msg = str(exc_info.value).lower()
        assert "challenge" in msg
        assert "linux.do/challenge" in msg or "chrome_remote_debugging_port" in msg

    def test_plain_403_does_not_raise_cf_challenge_error(self, monkeypatch):
        """Non-CF 403 (permission denial, banned user, etc.) should still
        return the response so the caller can inspect status_code; only true
        Cloudflare challenges get the dedicated exception."""
        self.client.session = Mock()
        # 403 with no cf-mitigated header and no challenge markers in body
        self.client.session.request.return_value = MockResponse(
            403, headers={}, text="forbidden: trust level too low"
        )
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp", lambda: False)

        resp = self.client._make_request("GET", "https://linux.do/t/123.json")
        assert resp.status_code == 403

    def test_auto_refresh_cookies_false_skips_cdp_and_raises_on_challenge(self, monkeypatch):
        """CF-4: AUTO_REFRESH_COOKIES=false is the daemon/CI escape hatch.
        _refresh_cookies_via_cdp must not be called at all, and a CF challenge
        bubbles up as CloudflareChallengeError immediately."""
        from linuxdo.ai_reply_errors import CloudflareChallengeError
        from linuxdo import api_scraper

        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(
            403, headers={"cf-mitigated": "challenge"}
        )
        # Track whether CDP was (wrongly) called
        cdp_called = []
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp",
                            lambda: cdp_called.append(1) or True)
        # cfg is a frozen dataclass — replace the module reference with a
        # SimpleNamespace that mimics the fields we need for this test.
        from types import SimpleNamespace
        fake_cfg = SimpleNamespace(
            auto_refresh_cookies=False,
            nav_timeout_ms=api_scraper.cfg.nav_timeout_ms,
            proxy_server=api_scraper.cfg.proxy_server,
        )
        monkeypatch.setattr(api_scraper, "cfg", fake_cfg)

        with pytest.raises(CloudflareChallengeError) as exc_info:
            self.client._make_request("GET", "https://linux.do/t/123.json")
        assert cdp_called == []  # CDP path must be fully skipped
        assert "auto_refresh_cookies=false" in str(exc_info.value).lower()

    def test_successful_cdp_refresh_retries_and_returns_fresh_response(self, monkeypatch):
        """Happy path stays intact: 403 → CDP returns cookies → retry wins."""
        self.client.session = Mock()
        # First call: 403; second call (after refresh): 200
        self.client.session.request.side_effect = [
            MockResponse(403, headers={"cf-mitigated": "challenge"}),
            MockResponse(200, json_data={"ok": True}),
        ]
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp", lambda: True)

        resp = self.client._make_request("GET", "https://linux.do/t/123.json")
        assert resp.status_code == 200
        assert self.client.session.request.call_count == 2

    def test_cf_challenge_after_successful_cdp_refresh_still_raises(self, monkeypatch):
        """Refresh success alone is not enough: if retry still lands on a CF
        challenge, callers must see CloudflareChallengeError rather than the
        second opaque 403."""
        from linuxdo.ai_reply_errors import CloudflareChallengeError

        self.client.session = Mock()
        self.client.session.request.side_effect = [
            MockResponse(403, headers={"cf-mitigated": "challenge"}),
            MockResponse(403, headers={"cf-mitigated": "challenge"}, text="challenge again"),
        ]
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp", lambda: True)

        with pytest.raises(CloudflareChallengeError) as exc_info:
            self.client._make_request("GET", "https://linux.do/t/123.json")

        assert "persisted after cdp refresh" in str(exc_info.value).lower()
        assert self.client.session.request.call_count == 2

    def test_proactive_refresh_triggers_when_age_exceeds_ttl(self, monkeypatch):
        """CF-7: daemons should refresh before cf_clearance actually expires,
        not discover the expiry via a 403 mid-operation."""
        from linuxdo import api_scraper
        from types import SimpleNamespace

        fake_cfg = SimpleNamespace(
            auto_refresh_cookies=True,
            cf_clearance_ttl_seconds=3600,
            nav_timeout_ms=api_scraper.cfg.nav_timeout_ms,
            proxy_server=api_scraper.cfg.proxy_server,
        )
        monkeypatch.setattr(api_scraper, "cfg", fake_cfg)
        # Cookie is 2h old — older than 1h TTL
        monkeypatch.setattr(self.client.cookie_manager,
                            "get_cf_clearance_age_seconds", lambda: 7200)
        refreshed = []
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp",
                            lambda: refreshed.append(1) or True)
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(200, json_data={})

        self.client._make_request("GET", "https://linux.do/t/123.json")
        assert refreshed == [1]  # fired exactly once

    def test_proactive_refresh_skipped_when_age_below_ttl(self, monkeypatch):
        """Don't burn CDP cycles on every request when the cookie is young."""
        from linuxdo import api_scraper
        from types import SimpleNamespace

        fake_cfg = SimpleNamespace(
            auto_refresh_cookies=True,
            cf_clearance_ttl_seconds=3600,
            nav_timeout_ms=api_scraper.cfg.nav_timeout_ms,
            proxy_server=api_scraper.cfg.proxy_server,
        )
        monkeypatch.setattr(api_scraper, "cfg", fake_cfg)
        monkeypatch.setattr(self.client.cookie_manager,
                            "get_cf_clearance_age_seconds", lambda: 1200)  # 20min
        refreshed = []
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp",
                            lambda: refreshed.append(1) or True)
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(200, json_data={})

        self.client._make_request("GET", "https://linux.do/t/123.json")
        assert refreshed == []

    def test_proactive_refresh_disabled_when_ttl_is_zero(self, monkeypatch):
        """CF_CLEARANCE_TTL_SECONDS=0 is the kill switch — falls back to
        reactive 403-driven refresh only."""
        from linuxdo import api_scraper
        from types import SimpleNamespace

        fake_cfg = SimpleNamespace(
            auto_refresh_cookies=True,
            cf_clearance_ttl_seconds=0,
            nav_timeout_ms=api_scraper.cfg.nav_timeout_ms,
            proxy_server=api_scraper.cfg.proxy_server,
        )
        monkeypatch.setattr(api_scraper, "cfg", fake_cfg)
        # Even a 24h-old cookie must NOT trigger refresh with TTL=0
        monkeypatch.setattr(self.client.cookie_manager,
                            "get_cf_clearance_age_seconds", lambda: 86400)
        refreshed = []
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp",
                            lambda: refreshed.append(1) or True)
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(200, json_data={})

        self.client._make_request("GET", "https://linux.do/t/123.json")
        assert refreshed == []

    def test_proactive_refresh_skipped_when_age_unknown(self, monkeypatch):
        """Fresh install (no meta file yet): don't force a refresh on the
        very first request — we legitimately don't know if we need one."""
        from linuxdo import api_scraper
        from types import SimpleNamespace

        fake_cfg = SimpleNamespace(
            auto_refresh_cookies=True,
            cf_clearance_ttl_seconds=3600,
            nav_timeout_ms=api_scraper.cfg.nav_timeout_ms,
            proxy_server=api_scraper.cfg.proxy_server,
        )
        monkeypatch.setattr(api_scraper, "cfg", fake_cfg)
        monkeypatch.setattr(self.client.cookie_manager,
                            "get_cf_clearance_age_seconds", lambda: None)
        refreshed = []
        monkeypatch.setattr(self.client, "_refresh_cookies_via_cdp",
                            lambda: refreshed.append(1) or True)
        self.client.session = Mock()
        self.client.session.request.return_value = MockResponse(200, json_data={})

        self.client._make_request("GET", "https://linux.do/t/123.json")
        assert refreshed == []


class TestCloudflareScripts:
    """Ensure diagnostics use the same request path as production code."""

    def test_check_cf_challenge_uses_make_request(self):
        client = Mock(spec=LinuxDoAPIClient)
        client.check_login_status.return_value = True
        client.has_valid_auth_cookies.return_value = True
        client.is_cloudflare_challenge.return_value = False
        client._make_request.return_value = MockResponse(
            200,
            json_data={"title": "Topic", "posts_count": 2, "closed": False},
            headers={},
        )

        with patch.object(check_cf_challenge, "LinuxDoAPIClient", return_value=client):
            assert check_cf_challenge.check_cf_challenge(123) is True

        client._make_request.assert_called_once_with("GET", "https://linux.do/t/123.json")

    def test_check_topic_uses_make_request(self):
        client = Mock(spec=LinuxDoAPIClient)
        client.check_login_status.return_value = True
        client.is_cloudflare_challenge.return_value = False
        client._make_request.return_value = MockResponse(
            200,
            json_data={
                "title": "Topic",
                "closed": False,
                "archived": False,
                "visible": True,
                "posts_count": 2,
                "details": {"can_reply_as_new_topic": True},
            },
        )

        with patch.object(check_topic, "LinuxDoAPIClient", return_value=client):
            assert check_topic.check_topic(456) is True

        client._make_request.assert_called_once_with("GET", "https://linux.do/t/456.json")
