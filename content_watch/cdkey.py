"""CDKey receive-link detection for Linux.do watch mode.

This module is intentionally pure parsing code: no network IO, no store
dependencies, and no claiming side effects.
"""

from __future__ import annotations

import html
import hashlib
import re
from dataclasses import dataclass
from typing import Iterable, Literal
from urllib.parse import urlparse

FoundIn = Literal["title", "excerpt", "body", "reply", "href"]

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_URL_RE = re.compile(
    r"https://\s*cdk\.linux\.do/receive/"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"(?:/[^\s<>'\"]*)?(?:\?[^\s<>'\"]*)?(?:#[^\s<>'\"]*)?",
    re.IGNORECASE,
)
_HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.IGNORECASE)
_TRAILING_PUNCTUATION = ").,，。；;"
_CANDIDATE_TERMS = (
    "cdk.linux.do",
    "cdkey",
    "cdk",
    "兑换码",
    "激活码",
    "key",
)
_DIRECT_API_KEY_RE = re.compile(
    r"\b(?:sk|sk-ant|sk-or|sk-proj)-[A-Za-z0-9_-]{16,}\b",
    re.IGNORECASE,
)
_NAMED_TOKEN_RE = re.compile(
    r"\b(?:api[_-]?key|auth[_-]?token|access[_-]?token|"
    r"anthropic_auth_token|openai_api_key|google_api_key)\b"
    r"['\"]?\s*[:=]\s*['\"]([^'\"\s,}]{16,})['\"]?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CDKeyDetection:
    receive_uuid: str
    receive_url: str
    found_in: FoundIn
    raw_url: str


def is_cdkey_candidate_text(text: str) -> bool:
    """Return whether text is worth scanning for CDKey receive links."""

    normalized = (text or "").casefold()
    return any(term.casefold() in normalized for term in _CANDIDATE_TERMS)


def normalize_cdkey_receive_url(raw_url: str) -> tuple[str, str] | None:
    """Return ``(uuid, canonical_url)`` for accepted receive URLs.

    Only ``https://cdk.linux.do/receive/<uuid>`` is accepted. Query strings,
    fragments, a trailing slash, surrounding whitespace, and whitespace after
    ``https://`` are normalized away.
    """

    cleaned = html.unescape(str(raw_url or "").strip())
    cleaned = re.sub(r"^https://\s+", "https://", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip(_TRAILING_PUNCTUATION)

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        return None
    if parsed.netloc.casefold() != "cdk.linux.do":
        return None

    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) != 2 or path_parts[0] != "receive":
        return None

    receive_uuid = path_parts[1].casefold()
    if _UUID_RE.match(receive_uuid) is None:
        return None

    return receive_uuid, f"https://cdk.linux.do/receive/{receive_uuid}"


def extract_cdkey_links(text: str, *, found_in: FoundIn) -> tuple[CDKeyDetection, ...]:
    """Extract unique CDKey receive links from free-form text."""

    detections: list[CDKeyDetection] = []
    seen_uuids: set[str] = set()
    for raw_url in _iter_raw_urls(text):
        normalized = normalize_cdkey_receive_url(raw_url)
        if normalized is None:
            continue

        receive_uuid, receive_url = normalized
        if receive_uuid in seen_uuids:
            continue

        seen_uuids.add(receive_uuid)
        detections.append(
            CDKeyDetection(
                receive_uuid=receive_uuid,
                receive_url=receive_url,
                found_in=found_in,
                raw_url=html.unescape(raw_url.strip()),
            )
        )

    return tuple(detections)


def extract_api_key_tokens(
    text: str,
    *,
    found_in: FoundIn,
    topic_url: str,
) -> tuple[CDKeyDetection, ...]:
    """Extract raw API key/token artifacts without storing the secret value.

    Raw temporary keys are useful as watch alerts, but should not be
    persisted in clear text.  We store a stable token hash for dedupe and
    point the detection URL back to the source topic.
    """

    detections: list[CDKeyDetection] = []
    seen: set[str] = set()
    for token in _iter_api_key_tokens(text):
        token = html.unescape(token.strip())
        if not token or token in seen:
            continue
        seen.add(token)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]
        detections.append(
            CDKeyDetection(
                receive_uuid=f"token:{token_hash}",
                receive_url=str(topic_url),
                found_in=found_in,
                raw_url=_redact_token(token),
            )
        )
    return tuple(detections)


def _iter_raw_urls(text: str) -> Iterable[str]:
    value = html.unescape(str(text or ""))
    yield from (match.group(0) for match in _URL_RE.finditer(value))
    yield from (match.group(1) for match in _HREF_RE.finditer(value))


def _iter_api_key_tokens(text: str) -> Iterable[str]:
    value = html.unescape(str(text or ""))
    yield from (match.group(0) for match in _DIRECT_API_KEY_RE.finditer(value))
    yield from (match.group(1) for match in _NAMED_TOKEN_RE.finditer(value))


def _redact_token(token: str) -> str:
    value = str(token or "")
    if len(value) <= 14:
        return "***"
    return f"{value[:9]}...{value[-4:]}"


__all__ = [
    "CDKeyDetection",
    "FoundIn",
    "extract_api_key_tokens",
    "extract_cdkey_links",
    "is_cdkey_candidate_text",
    "normalize_cdkey_receive_url",
]
