"""Risk-gated CDKey auto-claim helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from content_watch.cdkey import normalize_cdkey_receive_url

RetryableClaimStatus = str | None
ClaimTransport = Callable[[str], Awaitable[Mapping[str, Any]]]

_RETRYABLE_CLAIM_STATUSES: set[RetryableClaimStatus] = {
    None,
    "not_attempted",
    "claim_failed",
}
_FINAL_CLAIM_STATUSES = {
    "claimed",
    "claim_failed",
    "expired_or_unavailable",
    "duplicate_or_already_claimed",
    "blocked_by_risk_control",
}


@dataclass(frozen=True)
class ClaimDecision:
    allowed: bool
    reason: str


def should_attempt_claim(
    *,
    settings: Mapping[str, Any],
    detection: Mapping[str, Any],
    claimed_today: int,
    now: datetime,
) -> ClaimDecision:
    """Return whether a CDKey detection is eligible for auto-claim planning."""

    _ = now

    if not settings.get("enabled", False):
        return ClaimDecision(False, "monitor disabled")

    if settings.get("mode") != "auto_claim":
        return ClaimDecision(False, "auto-claim disabled")

    if not settings.get("risk_acknowledged", False):
        return ClaimDecision(False, "risk acknowledgement required")

    daily_claim_limit = int(settings.get("daily_claim_limit", 0))
    if claimed_today >= daily_claim_limit:
        return ClaimDecision(False, "daily claim limit reached")

    if detection.get("claim_status") not in _RETRYABLE_CLAIM_STATUSES:
        return ClaimDecision(False, "claim already attempted")

    if normalize_cdkey_receive_url(str(detection.get("receive_url", ""))) is None:
        return ClaimDecision(False, "invalid receive URL")

    return ClaimDecision(True, "eligible")


@dataclass(frozen=True)
class CDKeyClaimExecutor:
    """Shell for future claim execution using an injected async transport."""

    transport: ClaimTransport

    async def claim(self, detection: Mapping[str, Any]) -> tuple[str, str]:
        receive_url = str(detection.get("receive_url", ""))
        normalized = normalize_cdkey_receive_url(receive_url)
        if normalized is None:
            raise ValueError("invalid cdkey receive URL")

        _receive_uuid, canonical_url = normalized
        result = await self.transport(canonical_url)
        status = str(result.get("status", "claim_failed"))
        if status not in _FINAL_CLAIM_STATUSES:
            raise ValueError(f"invalid cdkey claim status: {status!r}")
        summary = str(result.get("summary", "") or result.get("message", "") or "")
        return status, summary


__all__ = [
    "CDKeyClaimExecutor",
    "ClaimDecision",
    "ClaimTransport",
    "should_attempt_claim",
]
