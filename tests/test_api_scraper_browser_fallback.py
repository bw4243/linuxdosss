from __future__ import annotations

import asyncio
import builtins
import sys
import threading
from types import ModuleType

from ai_comment_core.ai_reply_errors import CloudflareChallengeError
from ai_comment_core.api_scraper import LinuxDoAPIClient
from ai_comment_core.monitor_source_parser import MonitorSource, build_candidate_urls


def test_browser_fallback_records_missing_dependency(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "browser_factory":
            raise ModuleNotFoundError("No module named 'cloakbrowser'")
        return real_import(name, *args, **kwargs)

    client = LinuxDoAPIClient()
    monkeypatch.setattr(builtins, "__import__", fake_import)

    assert client._get_browser_topic_page() is None
    assert client.browser_fallback_health()["available"] is False
    assert client.browser_fallback_health()["reason"] == "missing_dependency"
    assert "cloakbrowser" in client.browser_fallback_health()["detail"]


def test_browser_fallback_create_failure_classifies_missing_dependency(monkeypatch):
    module = ModuleType("browser_factory")

    def create_browser_page(**_kwargs):
        raise ModuleNotFoundError("No module named 'cloakbrowser'")

    module.create_browser_page = create_browser_page  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "browser_factory", module)

    client = LinuxDoAPIClient()

    assert client._get_browser_topic_page() is None
    assert client.browser_fallback_health()["available"] is False
    assert client.browser_fallback_health()["reason"] == "missing_dependency"
    assert "cloakbrowser" in client.browser_fallback_health()["detail"]


def test_topic_browser_fallback_runs_outside_event_loop_thread(monkeypatch):
    client = LinuxDoAPIClient()
    loop_thread_id = None
    fallback_thread_id = None

    def fake_payload(topic_id):
        nonlocal fallback_thread_id
        fallback_thread_id = threading.get_ident()
        return {
            "topic_id": topic_id,
            "title": "CDKey",
            "posts": [
                {
                    "post_number": 1,
                    "content": "receive link",
                    "user_id": 1,
                    "username": "alice",
                }
            ],
        }

    monkeypatch.setattr(client, "_fetch_topic_payload_via_browser_session", fake_payload)

    async def run_fallback():
        nonlocal loop_thread_id
        loop_thread_id = threading.get_ident()
        return await client._fetch_topic_content_via_browser(123)

    result = asyncio.run(run_fallback())

    assert result is not None
    assert result.topic_id == 123
    assert fallback_thread_id is not None
    assert fallback_thread_id != loop_thread_id


def test_source_topics_fall_back_to_browser_session_after_cloudflare(monkeypatch):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="category:36",
        type="category",
        value="36",
        interval_minutes=5,
    )
    visited_urls = []

    def blocked_request(_method, url, **_kwargs):
        raise CloudflareChallengeError(
            f"Cloudflare challenge detected at {url}",
            status_code=403,
        )

    class FakePage:
        def get(self, url, **_kwargs):
            visited_urls.append(url)

        def has_human_verification(self, **_kwargs):
            return False

        def run_js(self, _script):
            return {
                "ok": True,
                "data": {
                    "topic_list": {
                        "topics": [
                            {
                                "id": 2497062,
                                "title": "免费分享 DeepSeek key，需要的自取",
                                "slug": "deepseek-key",
                                "created_at": "2026-06-30T01:30:00.000Z",
                                "posters": [{"user_id": 123}],
                            }
                        ]
                    }
                },
            }

    monkeypatch.setattr(client, "_make_request", blocked_request)
    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: FakePage())

    topics, method = client.fetch_source_topics(source)

    assert method == "browser"
    assert topics == [
        (
            2497062,
            "https://linux.do/t/deepseek-key/2497062",
            "免费分享 DeepSeek key，需要的自取",
            123,
            "2026-06-30T01:30:00.000Z",
            "linux.do",
        )
    ]
    assert visited_urls == ["https://linux.do/c/36"]


def test_get_topics_from_html_records_cloudflare_exception_detail(monkeypatch):
    client = LinuxDoAPIClient()

    def blocked_request(_method, url, **_kwargs):
        raise CloudflareChallengeError(
            f"Cloudflare challenge detected at {url}",
            status_code=403,
        )

    monkeypatch.setattr(client, "_make_request", blocked_request)

    topics = client.get_topics_from_html("https://linux.do/latest")

    assert topics == []
    failure = client.last_fetch_failure()
    assert failure is not None
    assert failure.category == "cloudflare_challenge"
    assert failure.url == "https://linux.do/latest"
    assert "Cloudflare challenge detected at https://linux.do/latest" in failure.detail


def test_browser_fallback_page_is_recreated_when_called_from_different_thread(monkeypatch):
    client = LinuxDoAPIClient()
    created_threads: list[int] = []
    quit_threads: list[int] = []

    class FakePage:
        def quit(self):
            quit_threads.append(threading.get_ident())

    module = ModuleType("browser_factory")

    def create_browser_page(**_kwargs):
        created_threads.append(threading.get_ident())
        return FakePage()

    module.create_browser_page = create_browser_page  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "browser_factory", module)
    monkeypatch.setattr("ai_comment_core.api_scraper.time.sleep", lambda _seconds: None)

    first = client._get_browser_topic_page()

    result_holder = {}

    def call_from_other_thread():
        result_holder["page"] = client._get_browser_topic_page()

    thread = threading.Thread(target=call_from_other_thread)
    thread.start()
    thread.join(timeout=2)

    assert thread.is_alive() is False
    assert first is not result_holder["page"]
    assert len(created_threads) == 2
    assert created_threads[0] != created_threads[1]
    assert quit_threads


def test_source_browser_fallback_records_xhr_403_diagnostics(monkeypatch):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5,
    )

    class FakePage:
        current_url = "https://linux.do/latest"
        title = "Latest topics"

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            return False

        def run_js(self, _script):
            return {
                "ok": False,
                "error": "all browser JSON candidates failed",
                "attempts": [
                    {
                        "path": "/latest.json",
                        "status": 403,
                        "statusText": "Forbidden",
                        "snippet": "Cloudflare challenge response",
                    }
                ],
            }

    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: FakePage())

    topics = client._fetch_source_topics_via_browser_session(
        source,
        build_candidate_urls(source, client.base_url),
        "linux.do",
    )

    failure = client.last_fetch_failure()
    assert topics == []
    assert failure is not None
    assert failure.category == "cloudflare_challenge"
    assert "xhr_attempts=/latest.json status=403 Forbidden" in failure.detail
    assert "page_url=https://linux.do/latest" in failure.detail
    assert "page_title=Latest topics" in failure.detail
    assert "challenge_detected=False" in failure.detail


def test_source_browser_fallback_diagnostics_accept_browser_protocol_url(monkeypatch):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5,
    )

    class FakePage:
        url = "https://linux.do/latest"
        title = "Latest topics"

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            return False

        def run_js(self, _script):
            return {
                "ok": False,
                "error": "all browser JSON candidates failed",
                "attempts": [{"path": "/latest.json", "status": 403}],
            }

        def save_screenshot(self, _path):
            return True

    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: FakePage())

    client._fetch_source_topics_via_browser_session(
        source,
        build_candidate_urls(source, client.base_url),
        "linux.do",
    )

    failure = client.last_fetch_failure()
    assert failure is not None
    assert "page_url=https://linux.do/latest" in failure.detail


def test_source_browser_fallback_attempts_screenshot_for_xhr_403(monkeypatch, tmp_path):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5,
    )
    screenshots: list[str] = []

    class FakePage:
        current_url = "https://linux.do/latest"
        title = "Latest topics"

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            return False

        def run_js(self, _script):
            return {
                "ok": False,
                "error": "all browser JSON candidates failed",
                "attempts": [{"path": "/latest.json", "status": 403}],
            }

        def save_screenshot(self, path):
            screenshots.append(path)
            return True

    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: FakePage())
    monkeypatch.setitem(
        LinuxDoAPIClient._save_browser_cf_diagnostic_screenshot.__globals__,
        "CF_DIAGNOSTIC_DIR",
        tmp_path,
    )
    client._fetch_source_topics_via_browser_session(
        source,
        build_candidate_urls(source, client.base_url),
        "linux.do",
    )

    assert len(screenshots) == 1
    assert screenshots[0].startswith(str(tmp_path))
    assert screenshots[0].endswith(".png")


def test_source_browser_fallback_retries_xhr_after_challenge_clears(monkeypatch):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5,
    )

    class FakePage:
        current_url = "https://linux.do/latest"
        title = "Latest topics"

        def __init__(self):
            self.challenge_checks = 0
            self.handle_calls = 0
            self.run_js_calls = 0

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            self.challenge_checks += 1
            return self.challenge_checks == 3

        def try_handle_bot_challenge(self, **_kwargs):
            self.handle_calls += 1
            return True

        def run_js(self, _script):
            self.run_js_calls += 1
            if self.run_js_calls == 1:
                return {
                    "ok": False,
                    "error": "all browser JSON candidates failed",
                    "attempts": [{"path": "/latest.json", "status": 403}],
                }
            return {
                "ok": True,
                "data": {
                    "topic_list": {
                        "topics": [
                            {
                                "id": 2497062,
                                "title": "免费分享 DeepSeek key，需要的自取",
                                "slug": "deepseek-key",
                                "created_at": "2026-06-30T01:30:00.000Z",
                                "posters": [{"user_id": 123}],
                            }
                        ]
                    }
                },
                "attempts": [{"path": "/latest.json", "status": 403}],
            }

    page = FakePage()
    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: page)

    topics = client._fetch_source_topics_via_browser_session(
        source,
        build_candidate_urls(source, client.base_url),
        "linux.do",
    )

    assert topics == [
        (
            2497062,
            "https://linux.do/t/deepseek-key/2497062",
            "免费分享 DeepSeek key，需要的自取",
            123,
            "2026-06-30T01:30:00.000Z",
            "linux.do",
        )
    ]
    assert page.handle_calls == 1
    assert page.run_js_calls == 2
    assert client.last_fetch_failure() is None


def test_source_browser_fallback_records_failure_when_retry_xhr_raises(monkeypatch):
    client = LinuxDoAPIClient()
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5,
    )

    class FakePage:
        current_url = "https://linux.do/latest"
        title = "Latest topics"

        def __init__(self):
            self.run_js_calls = 0

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            return False

        def try_handle_bot_challenge(self, **_kwargs):
            return False

        def run_js(self, _script):
            self.run_js_calls += 1
            if self.run_js_calls == 1:
                return {
                    "ok": False,
                    "error": "all browser JSON candidates failed",
                    "attempts": [{"path": "/latest.json", "status": 403}],
                }
            raise RuntimeError("renderer disconnected")

    page = FakePage()
    monkeypatch.setattr(client, "_get_browser_topic_page", lambda: page)

    topics = client._fetch_source_topics_via_browser_session(
        source,
        build_candidate_urls(source, client.base_url),
        "linux.do",
    )

    failure = client.last_fetch_failure()
    assert topics == []
    assert failure is not None
    assert failure.category == "cloudflare_challenge"
    assert "xhr_attempts=/latest.json status=403" in failure.detail
    assert page.run_js_calls == 2
