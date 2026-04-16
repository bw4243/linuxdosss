"""Tests for Cloudflare-related auth and diagnostics behavior."""

from unittest.mock import Mock, patch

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
