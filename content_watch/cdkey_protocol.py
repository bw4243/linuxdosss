"""CDKey claim protocol helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from content_watch.cdkey import normalize_cdkey_receive_url

CDKeyReceiveState = Literal[
    "success",
    "already_claimed",
    "expired_or_unavailable",
    "login_required",
    "risk_blocked",
    "rate_limited",
    "unknown",
]


@dataclass(frozen=True)
class CDKeyReceiveExchange:
    method: str
    url: str
    status_code: int
    response_text: str
    state: CDKeyReceiveState


def classify_cdkey_receive_response(
    status_code: int,
    response_text: str,
) -> CDKeyReceiveState:
    text = str(response_text or "").casefold()

    if status_code == 429 or "请求过于频繁" in text or "rate limit" in text:
        return "rate_limited"
    if status_code in {401, 403}:
        if "登录" in text or "login" in text:
            return "login_required"
        return "risk_blocked"
    if "cloudflare" in text or "captcha" in text or "人机" in text or "风控" in text:
        return "risk_blocked"
    if "登录" in text or "login" in text:
        return "login_required"
    if "已经领取" in text or "已领取" in text or "already claimed" in text:
        return "already_claimed"
    if "已过期" in text or "不可用" in text or "expired" in text or "unavailable" in text:
        return "expired_or_unavailable"
    if 200 <= status_code < 300:
        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict) and payload.get("success") is True:
            return "success"
        if "领取成功" in text or "claimed successfully" in text:
            return "success"
    return "unknown"


def extract_cdkey_receive_exchange(har_text: str) -> CDKeyReceiveExchange:
    payload = json.loads(har_text)
    for entry in payload.get("log", {}).get("entries", []):
        request = entry.get("request", {})
        response = entry.get("response", {})
        url = str(request.get("url", ""))
        normalized = normalize_cdkey_receive_url(url)
        if normalized is None:
            continue

        _receive_uuid, canonical_url = normalized
        status_code = int(response.get("status", 0) or 0)
        response_text = str(response.get("content", {}).get("text", "") or "")
        return CDKeyReceiveExchange(
            method=str(request.get("method", "")).upper(),
            url=canonical_url,
            status_code=status_code,
            response_text=response_text,
            state=classify_cdkey_receive_response(status_code, response_text),
        )

    raise ValueError("HAR does not contain a CDKey receive exchange")


__all__ = [
    "CDKeyReceiveExchange",
    "CDKeyReceiveState",
    "classify_cdkey_receive_response",
    "extract_cdkey_receive_exchange",
]
