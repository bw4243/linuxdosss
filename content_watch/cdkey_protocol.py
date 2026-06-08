"""CDKey claim protocol helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass

from content_watch.cdkey import normalize_cdkey_receive_url


@dataclass(frozen=True)
class CDKeyReceiveExchange:
    method: str
    url: str
    status_code: int
    response_text: str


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
        return CDKeyReceiveExchange(
            method=str(request.get("method", "")).upper(),
            url=canonical_url,
            status_code=int(response.get("status", 0) or 0),
            response_text=str(response.get("content", {}).get("text", "") or ""),
        )

    raise ValueError("HAR does not contain a CDKey receive exchange")


__all__ = ["CDKeyReceiveExchange", "extract_cdkey_receive_exchange"]
