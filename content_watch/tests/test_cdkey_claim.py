"""Tests for CDKey auto-claim guardrails."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from content_watch.cdkey_claim import (
    CDKeyClaimExecutor,
    ClaimDecision,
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
