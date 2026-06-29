"""Typed source-fetch failure categories for Linux.do API paths."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from .ai_reply_errors import CloudflareChallengeError
from .cloudflare import is_cloudflare_challenge_response

FetchFailureCategory = Literal[
    "cloudflare_challenge",
    "auth_expired",
    "rate_limited",
    "network_error",
    "http_error",
    "parse_error",
    "empty_response",
    "source_not_found",
    "unknown",
]


@dataclass(frozen=True)
class FetchFailure:
    category: FetchFailureCategory
    detail: str
    url: Optional[str] = None
    status_code: Optional[int] = None


def classify_http_response(response, *, url: Optional[str] = None) -> Optional[FetchFailure]:
    status = int(getattr(response, "status_code", 0) or 0)
    if status < 400:
        return None
    if is_cloudflare_challenge_response(response):
        return FetchFailure(
            category="cloudflare_challenge",
            detail="Cloudflare challenge response",
            url=url,
            status_code=status,
        )
    if status in (401, 403):
        return FetchFailure(
            category="auth_expired",
            detail=f"authentication rejected with HTTP {status}",
            url=url,
            status_code=status,
        )
    if status == 429:
        return FetchFailure(
            category="rate_limited",
            detail="rate limited by remote server",
            url=url,
            status_code=status,
        )
    if status == 404:
        return FetchFailure(
            category="source_not_found",
            detail="source endpoint returned HTTP 404",
            url=url,
            status_code=status,
        )
    return FetchFailure(
        category="http_error",
        detail=f"HTTP {status}",
        url=url,
        status_code=status,
    )


def classify_exception(exc: BaseException, *, url: Optional[str] = None) -> FetchFailure:
    if isinstance(exc, CloudflareChallengeError):
        return FetchFailure(
            category="cloudflare_challenge",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    name = exc.__class__.__name__.lower()
    if "json" in name or "decode" in name:
        return FetchFailure(
            category="parse_error",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    if any(token in name for token in ("timeout", "connection", "request")):
        return FetchFailure(
            category="network_error",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    return FetchFailure(
        category="unknown",
        detail=str(exc) or exc.__class__.__name__,
        url=url,
    )


def format_fetch_failure(source_key: str, failure: FetchFailure) -> str:
    status = f" status={failure.status_code}" if failure.status_code is not None else ""
    return (
        f"source fetch failed for '{source_key}' "
        f"[{failure.category}{status}] {failure.detail}"
    )
