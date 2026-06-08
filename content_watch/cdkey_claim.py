"""Risk-gated CDKey auto-claim helpers."""

from __future__ import annotations

import re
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


def _compact_summary(value: str, *, limit: int = 120) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def classify_claim_response(response: Any, *, receive_url: str) -> tuple[str, str]:
    _ = receive_url
    status_code = int(getattr(response, "status_code", 0) or 0)
    body = str(getattr(response, "text", "") or "")
    normalized = body.casefold()

    if status_code in {401, 403, 429}:
        return "blocked_by_risk_control", "登录或风控拦截"
    if any(token in normalized for token in ("captcha", "cloudflare", "请登录", "登录后")):
        return "blocked_by_risk_control", "登录或风控拦截"
    if any(token in normalized for token in ("领取成功", "claimed successfully", "success")):
        return "claimed", "领取成功"
    if any(token in normalized for token in ("已经领取", "已领取", "already claimed", "duplicate")):
        return "duplicate_or_already_claimed", "已经领取过"
    if status_code == 404 or any(token in normalized for token in ("不存在", "已过期", "expired", "unavailable")):
        return "expired_or_unavailable", "CDKey 不存在或已过期"

    return "claim_failed", _compact_summary(body or f"HTTP {status_code}")


def build_cdkey_claim_transport(api_client: Any) -> ClaimTransport:
    async def _transport(receive_url: str) -> Mapping[str, Any]:
        if not api_client.has_valid_auth_cookies():
            return {"status": "blocked_by_risk_control", "summary": "登录或风控拦截"}

        try:
            headers = api_client.build_request_headers(
                flow="document",
                method="GET",
                url=receive_url,
                referer="https://linux.do/",
                accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            )
            response = api_client._make_request(
                "GET",
                receive_url,
                headers=headers,
                timeout=20,
                allow_redirects=True,
                header_flow="document",
            )
        except Exception as exc:  # noqa: BLE001
            return {"status": "claim_failed", "summary": str(exc) or exc.__class__.__name__}

        status, summary = classify_claim_response(response, receive_url=receive_url)
        return {"status": status, "summary": summary}

    return _transport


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
    "build_cdkey_claim_transport",
    "classify_claim_response",
    "should_attempt_claim",
]
