from __future__ import annotations

import json

import pytest

from content_watch.cdkey_live_har import (
    SENSITIVE_HEADER_NAMES,
    sanitize_cdkey_live_har,
    validate_cdkey_live_har,
)


TARGET_URL = "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"


def _entry(
    url: str,
    *,
    request_headers: list[dict[str, str]] | None = None,
    response_headers: list[dict[str, str]] | None = None,
    text: str = "领取成功",
    status: int = 200,
) -> dict:
    return {
        "serverIPAddress": "203.0.113.10",
        "cache": {"beforeRequest": {"secret": "cache"}},
        "timings": {"wait": 10},
        "_browserSecret": "debug",
        "request": {
            "method": "GET",
            "url": url,
            "headers": request_headers or [],
            "postData": {"text": "secret"},
        },
        "response": {
            "status": status,
            "headers": response_headers or [],
            "content": {"text": text},
        },
    }


def _har(entries: list[dict]) -> dict:
    return {"log": {"entries": entries}}


def test_sanitize_live_har_removes_sensitive_headers_and_unrelated_requests() -> None:
    raw = _har(
        [
            _entry(
                "https://example.com/other",
                request_headers=[{"name": "Cookie", "value": "secret"}],
                text="other",
            ),
            _entry(
                TARGET_URL,
                request_headers=[
                    {"name": "Cookie", "value": "secret"},
                    {"name": "Authorization", "value": "Bearer secret"},
                    {"name": "X-Csrf-Token", "value": "secret"},
                    {"name": "User-Agent", "value": "browser"},
                ],
                response_headers=[
                    {"name": "Set-Cookie", "value": "secret"},
                    {"name": "Content-Type", "value": "text/html"},
                ],
            ),
        ]
    )

    sanitized = sanitize_cdkey_live_har(raw, TARGET_URL)

    assert sanitized["linuxdosss_live_browser_exported_har"] is True
    assert sanitized["linuxdosss_sanitized"] is True
    assert sanitized["linuxdosss_target_receive_url"] == TARGET_URL
    assert len(sanitized["log"]["entries"]) == 1

    entry = sanitized["log"]["entries"][0]
    assert set(entry) == {"request", "response"}
    assert entry["request"]["url"] == TARGET_URL
    assert set(entry["request"]) == {"method", "url", "headers"}
    assert entry["request"]["headers"] == [{"name": "User-Agent", "value": "browser"}]
    assert set(entry["response"]) == {"status", "headers", "content"}
    assert entry["response"]["headers"] == [{"name": "Content-Type", "value": "text/html"}]

    validation = validate_cdkey_live_har(sanitized)
    assert validation.valid is True
    assert validation.errors == ()
    assert validation.receive_url == TARGET_URL
    assert validation.method == "GET"
    assert validation.status_code == 200
    assert validation.state == "success"


def test_sanitize_live_har_rejects_zero_receive_exchanges() -> None:
    with pytest.raises(ValueError, match="expected exactly one"):
        sanitize_cdkey_live_har(_har([_entry("https://example.com/other")]), TARGET_URL)


def test_sanitize_live_har_rejects_multiple_target_exchanges() -> None:
    with pytest.raises(ValueError, match="expected exactly one"):
        sanitize_cdkey_live_har(_har([_entry(TARGET_URL), _entry(TARGET_URL)]), TARGET_URL)


def test_validate_live_har_rejects_missing_live_metadata() -> None:
    payload = _har([_entry(TARGET_URL)])
    result = validate_cdkey_live_har(payload)
    assert result.valid is False
    assert "missing live browser HAR marker" in result.errors


def test_validate_live_har_rejects_unsanitized_har() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["linuxdosss_sanitized"] = False

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "missing sanitized marker" in result.errors


def test_validate_live_har_rejects_retained_non_cdkey_requests() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"].append(_entry("https://example.com/other"))

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "retained request is not the target receive URL" in result.errors


def test_validate_live_har_rejects_non_canonical_retained_request_url() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"][0]["request"]["url"] = f"{TARGET_URL}?csrf=secret#frag"

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "retained request URL is not canonical" in result.errors


def test_validate_live_har_rejects_non_minimal_retained_fields() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"][0]["serverIPAddress"] = "203.0.113.10"
    payload["log"]["entries"][0]["request"]["postData"] = {"text": "secret"}
    payload["log"]["entries"][0]["response"]["redirectURL"] = "https://example.com"

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "unexpected entry field retained: serverIPAddress" in result.errors
    assert "unexpected request field retained: postData" in result.errors
    assert "unexpected response field retained: redirectURL" in result.errors


def test_validate_live_har_rejects_sensitive_headers() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"][0]["request"]["headers"].append(
        {"name": "X-Custom-Access-Token", "value": "secret"}
    )

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "sensitive header retained: X-Custom-Access-Token" in result.errors


def test_validate_live_har_rejects_non_canonical_target_metadata() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["linuxdosss_target_receive_url"] = f"{TARGET_URL}?csrf=secret"

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "target receive URL is not canonical" in result.errors


def test_validate_live_har_rejects_retained_cookie_arrays() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"][0]["request"]["cookies"] = [{"name": "sid", "value": "secret"}]
    payload["log"]["entries"][0]["response"]["cookies"] = [
        {"name": "sid", "value": "secret"}
    ]

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "request cookies retained" in result.errors
    assert "response cookies retained" in result.errors


def test_validate_live_har_rejects_duplicate_target_entries() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)
    payload["log"]["entries"].append(_entry(TARGET_URL))

    result = validate_cdkey_live_har(payload)

    assert result.valid is False
    assert "expected exactly one retained receive exchange, found 2" in result.errors


def test_sensitive_header_set_covers_expected_names() -> None:
    assert "cookie" in SENSITIVE_HEADER_NAMES
    assert "authorization" in SENSITIVE_HEADER_NAMES
    assert "set-cookie" in SENSITIVE_HEADER_NAMES


def test_sanitized_live_har_round_trips_through_protocol_parser() -> None:
    payload = sanitize_cdkey_live_har(_har([_entry(TARGET_URL)]), TARGET_URL)

    result = validate_cdkey_live_har(json.loads(json.dumps(payload)))

    assert result.valid is True
    assert result.state == "success"
