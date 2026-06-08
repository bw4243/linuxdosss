"""Tests for CDKey auto-claim guardrails."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from content_watch.cdkey_claim import (
    CDKeyClaimExecutor,
    ClaimDecision,
    build_cdkey_claim_transport,
    classify_claim_response,
    should_attempt_claim,
)


NOW = datetime(2026, 6, 8, tzinfo=timezone.utc)
DETECTION = {
    "id": 1,
    "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
    "claim_status": "not_attempted",
}
AUTO_CLAIM_SETTINGS = {
    "enabled": True,
    "mode": "auto_claim",
    "risk_acknowledged": True,
    "daily_claim_limit": 5,
}
URL = DETECTION["receive_url"]


class _Response:
    def __init__(self, *, status_code: int = 200, text: str = "", url: str = URL) -> None:
        self.status_code = status_code
        self.text = text
        self.url = url


class _Client:
    def __init__(self, response: _Response) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict]] = []
        self.cookies = {"_t": "token", "_forum_session": "session"}

    def has_valid_auth_cookies(self) -> bool:
        return bool(self.cookies.get("_t") and self.cookies.get("_forum_session"))

    def build_request_headers(self, **kwargs) -> dict[str, str]:
        return {"Accept": "text/html", "Referer": "https://linux.do/"}

    def _make_request(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def test_disabled_monitor_blocks_claim() -> None:
    decision = should_attempt_claim(
        settings={**AUTO_CLAIM_SETTINGS, "enabled": False},
        detection=DETECTION,
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "monitor disabled")


def test_push_only_blocks_claim() -> None:
    decision = should_attempt_claim(
        settings={**AUTO_CLAIM_SETTINGS, "mode": "push_only"},
        detection=DETECTION,
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "auto-claim disabled")


def test_missing_risk_ack_blocks_claim() -> None:
    decision = should_attempt_claim(
        settings={**AUTO_CLAIM_SETTINGS, "risk_acknowledged": False},
        detection=DETECTION,
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "risk acknowledgement required")


def test_daily_limit_blocks_claim() -> None:
    decision = should_attempt_claim(
        settings={**AUTO_CLAIM_SETTINGS, "daily_claim_limit": 1},
        detection=DETECTION,
        claimed_today=1,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "daily claim limit reached")


@pytest.mark.parametrize("claim_status", ["claim_pending", "claim_success", "ignored"])
def test_non_retryable_claim_status_blocks_claim(claim_status: str) -> None:
    decision = should_attempt_claim(
        settings=AUTO_CLAIM_SETTINGS,
        detection={**DETECTION, "claim_status": claim_status},
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "claim already attempted")


@pytest.mark.parametrize("claim_status", [None, "not_attempted", "claim_failed"])
def test_retryable_claim_status_can_claim(claim_status: str | None) -> None:
    decision = should_attempt_claim(
        settings=AUTO_CLAIM_SETTINGS,
        detection={**DETECTION, "claim_status": claim_status},
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(True, "eligible")


def test_invalid_receive_url_blocks_claim() -> None:
    decision = should_attempt_claim(
        settings=AUTO_CLAIM_SETTINGS,
        detection={**DETECTION, "receive_url": "https://example.com/receive/not-a-cdkey"},
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(False, "invalid receive URL")


def test_normalizable_receive_url_allows_claim() -> None:
    decision = should_attempt_claim(
        settings=AUTO_CLAIM_SETTINGS,
        detection={
            **DETECTION,
            "receive_url": f"{DETECTION['receive_url']}?utm=watch#frag",
        },
        claimed_today=0,
        now=NOW,
    )

    assert decision == ClaimDecision(True, "eligible")


def test_executor_uses_injected_transport() -> None:
    calls: list[str] = []

    async def transport(receive_url: str) -> dict[str, str]:
        calls.append(receive_url)
        return {"status": "ok"}

    executor = CDKeyClaimExecutor(transport=transport)

    assert executor.transport is transport
    assert calls == []


@pytest.mark.asyncio
async def test_executor_claim_normalizes_transport_result() -> None:
    calls: list[str] = []

    async def transport(receive_url: str) -> dict[str, str]:
        calls.append(receive_url)
        return {"status": "claimed", "summary": "领取成功"}

    executor = CDKeyClaimExecutor(transport=transport)

    status, summary = await executor.claim(DETECTION)

    assert status == "claimed"
    assert summary == "领取成功"
    assert calls == [DETECTION["receive_url"]]


@pytest.mark.asyncio
async def test_executor_claim_rejects_invalid_transport_status() -> None:
    async def transport(receive_url: str) -> dict[str, str]:
        return {"status": "unexpected", "summary": "bad"}

    executor = CDKeyClaimExecutor(transport=transport)

    with pytest.raises(ValueError, match="invalid cdkey claim status"):
        await executor.claim(DETECTION)


def test_classify_claim_success_text() -> None:
    status, summary = classify_claim_response(_Response(text="领取成功，奖励已发放"), receive_url=URL)

    assert status == "claimed"
    assert summary == "领取成功"


def test_classify_duplicate_or_already_claimed() -> None:
    status, summary = classify_claim_response(_Response(text="你已经领取过该 CDKey"), receive_url=URL)

    assert status == "duplicate_or_already_claimed"
    assert summary == "已经领取过"


def test_classify_expired_or_unavailable() -> None:
    status, summary = classify_claim_response(_Response(status_code=404, text="CDKey 不存在或已过期"), receive_url=URL)

    assert status == "expired_or_unavailable"
    assert summary == "CDKey 不存在或已过期"


def test_classify_login_or_risk_control() -> None:
    status, summary = classify_claim_response(
        _Response(status_code=403, text="请登录后继续，captcha required"),
        receive_url=URL,
    )

    assert status == "blocked_by_risk_control"
    assert summary == "登录或风控拦截"


def test_classify_unknown_failure_sanitizes_summary() -> None:
    status, summary = classify_claim_response(
        _Response(status_code=500, text="<html>server error with a very long body</html>" * 20),
        receive_url=URL,
    )

    assert status == "claim_failed"
    assert len(summary) <= 120
    assert "<html>" not in summary


@pytest.mark.asyncio
async def test_transport_gets_receive_url_with_existing_client_headers() -> None:
    client = _Client(_Response(text="领取成功"))
    transport = build_cdkey_claim_transport(client)

    result = await transport(URL)

    assert result == {"status": "claimed", "summary": "领取成功"}
    assert client.calls[0][0] == "GET"
    assert client.calls[0][1] == URL
    assert client.calls[0][2]["headers"]["Accept"] == "text/html"


@pytest.mark.asyncio
async def test_transport_blocks_without_auth_cookies() -> None:
    client = _Client(_Response(text="领取成功"))
    client.cookies = {}
    transport = build_cdkey_claim_transport(client)

    result = await transport(URL)

    assert result == {"status": "blocked_by_risk_control", "summary": "登录或风控拦截"}
    assert client.calls == []
