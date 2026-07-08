from __future__ import annotations

from dataclasses import dataclass

from ai_comment_core.ai_reply_errors import CloudflareChallengeError
from ai_comment_core.fetch_failures import (
    FetchFailure,
    classify_exception,
    classify_http_response,
    format_fetch_failure,
)


@dataclass
class FakeResponse:
    status_code: int
    text: str = ""
    headers: dict[str, str] | None = None


def test_classifies_cloudflare_challenge_response():
    response = FakeResponse(
        status_code=403,
        text="<html><title>Just a moment...</title>cloudflare</html>",
        headers={"server": "cloudflare"},
    )

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure is not None
    assert failure.category == "cloudflare_challenge"
    assert failure.status_code == 403
    assert failure.url == "https://linux.do/latest.json"
    assert "Cloudflare" in failure.detail


def test_classifies_cloudflare_header_case_insensitively():
    response = FakeResponse(
        status_code=403,
        text="",
        headers={"CF-Mitigated": "Challenge"},
    )

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure is not None
    assert failure.category == "cloudflare_challenge"


def test_classifies_cloudflare_mitimated_header_truthy_values():
    response = FakeResponse(
        status_code=403,
        text="",
        headers={"cf-mitimated": "true"},
    )

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure is not None
    assert failure.category == "cloudflare_challenge"


def test_generic_challenge_word_does_not_make_403_cloudflare():
    response = FakeResponse(
        status_code=403,
        text="Login challenge failed. Please authenticate again.",
    )

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure is not None
    assert failure.category == "auth_expired"


def test_classifies_auth_expired_response_without_challenge():
    response = FakeResponse(status_code=401, text='{"error":"not logged in"}')

    failure = classify_http_response(
        response, url="https://linux.do/session/current.json"
    )

    assert failure is not None
    assert failure.category == "auth_expired"
    assert failure.status_code == 401


def test_classifies_rate_limit_response():
    response = FakeResponse(status_code=429, text="slow down")

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure is not None
    assert failure.category == "rate_limited"
    assert failure.status_code == 429


def test_classifies_cloudflare_exception():
    failure = classify_exception(
        CloudflareChallengeError("Cloudflare challenge detected"),
        url="https://linux.do/latest.json",
    )

    assert failure.category == "cloudflare_challenge"
    assert "Cloudflare challenge detected" in failure.detail


def test_format_fetch_failure_is_stable_and_human_readable():
    failure = FetchFailure(
        category="parse_error",
        detail="JSON decode failed",
        url="https://linux.do/latest.json",
        status_code=200,
    )

    assert format_fetch_failure("latest", failure) == (
        "source fetch failed for 'latest' "
        "[parse_error status=200] JSON decode failed"
    )
