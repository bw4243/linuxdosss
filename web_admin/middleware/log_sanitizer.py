"""Helpers that remove credentials before request data reaches logs."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


_SENSITIVE_QUERY_KEYS = {"token", "access_token", "refresh_token"}
_SENSITIVE_HEADER_KEYS = {"authorization", "cookie", "set-cookie"}


def sanitize_request_target(target: str) -> str:
    """Return a request target without credential-bearing query parameters."""
    parsed = urlsplit(target)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
         if key.lower() not in _SENSITIVE_QUERY_KEYS],
        doseq=True,
    )
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))


def sanitize_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return headers with credential values replaced by a stable marker."""
    return {
        key: "[REDACTED]" if key.lower() in _SENSITIVE_HEADER_KEYS else value
        for key, value in headers.items()
    }
