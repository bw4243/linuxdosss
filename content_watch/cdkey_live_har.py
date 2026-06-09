"""Sanitize and validate CDKey live HAR evidence.

The helpers in this module are intentionally offline: they parse existing HAR
payloads and never perform network requests or claims.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from content_watch.cdkey import normalize_cdkey_receive_url
from content_watch.cdkey_protocol import extract_cdkey_receive_exchange

ALLOWED_ENTRY_FIELDS = frozenset({"request", "response"})
ALLOWED_REQUEST_FIELDS = frozenset({"method", "url", "headers"})
ALLOWED_RESPONSE_FIELDS = frozenset({"status", "headers", "content"})
ALLOWED_RESPONSE_CONTENT_FIELDS = frozenset({"text"})

SENSITIVE_HEADER_NAMES = frozenset(
    {
        "authorization",
        "cookie",
        "proxy-authorization",
        "set-cookie",
        "x-csrf-token",
        "x-xsrf-token",
        "csrf-token",
        "x-token",
    }
)


@dataclass(frozen=True)
class CDKeyLiveHarValidation:
    valid: bool
    errors: tuple[str, ...]
    receive_url: str | None
    method: str | None
    status_code: int | None
    state: str | None


def load_har(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("HAR payload must be a JSON object")
    return payload


def write_har(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sanitize_cdkey_live_har(
    payload: dict[str, Any],
    target_receive_url: str,
) -> dict[str, Any]:
    target_uuid_and_url = normalize_cdkey_receive_url(target_receive_url)
    if target_uuid_and_url is None:
        raise ValueError("target receive URL is not canonical")
    _target_uuid, canonical_target_url = target_uuid_and_url

    matching_entries = [
        entry
        for entry in _entries(payload)
        if _canonical_request_url(entry) == canonical_target_url
    ]
    if len(matching_entries) != 1:
        raise ValueError(
            f"expected exactly one target receive exchange, found {len(matching_entries)}"
        )

    sanitized_entry = _sanitize_entry(matching_entries[0], canonical_target_url)
    return {
        "linuxdosss_live_browser_exported_har": True,
        "linuxdosss_sanitized": True,
        "linuxdosss_target_receive_url": canonical_target_url,
        "log": {"entries": [sanitized_entry]},
    }


def validate_cdkey_live_har(payload: dict[str, Any]) -> CDKeyLiveHarValidation:
    errors: list[str] = []
    receive_url: str | None = None
    method: str | None = None
    status_code: int | None = None
    state: str | None = None

    if payload.get("linuxdosss_live_browser_exported_har") is not True:
        errors.append("missing live browser HAR marker")
    if payload.get("linuxdosss_sanitized") is not True:
        errors.append("missing sanitized marker")

    target = payload.get("linuxdosss_target_receive_url")
    target_url = str(target or "")
    normalized_target = normalize_cdkey_receive_url(target_url)
    canonical_target = normalized_target[1] if normalized_target else None
    if canonical_target is None:
        errors.append("invalid target receive URL")
    elif target_url != canonical_target:
        errors.append("target receive URL is not canonical")

    entries = _entries(payload)
    if len(entries) != 1:
        errors.append(f"expected exactly one retained receive exchange, found {len(entries)}")

    for entry in entries:
        _validate_allowed_fields(entry, errors)
        request = entry.get("request", {}) if isinstance(entry, dict) else {}
        response = entry.get("response", {}) if isinstance(entry, dict) else {}
        request_url = str(request.get("url", "")) if isinstance(request, dict) else ""
        canonical_entry_url = _canonical_request_url(entry)
        if canonical_target is None or canonical_entry_url != canonical_target:
            errors.append("retained request is not the target receive URL")
        elif request_url != canonical_entry_url:
            errors.append("retained request URL is not canonical")

        if isinstance(request, dict) and request.get("cookies"):
            errors.append("request cookies retained")
        if isinstance(response, dict) and response.get("cookies"):
            errors.append("response cookies retained")
        for header in _headers(request):
            if _is_sensitive_header_name(str(header.get("name", ""))):
                errors.append(f"sensitive header retained: {header.get('name', '')}")
        for header in _headers(response):
            if _is_sensitive_header_name(str(header.get("name", ""))):
                errors.append(f"sensitive header retained: {header.get('name', '')}")

    try:
        exchange = extract_cdkey_receive_exchange(
            json.dumps(payload, ensure_ascii=False)
        )
        receive_url = exchange.url
        method = exchange.method
        status_code = exchange.status_code
        state = exchange.state
    except Exception as exc:  # noqa: BLE001 - validation should report all problems
        errors.append(f"cannot extract receive exchange: {exc}")

    return CDKeyLiveHarValidation(
        valid=not errors,
        errors=tuple(dict.fromkeys(errors)),
        receive_url=receive_url,
        method=method,
        status_code=status_code,
        state=state,
    )


def _entries(payload: dict[str, Any]) -> list[dict[str, Any]]:
    entries = payload.get("log", {}).get("entries", [])
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _canonical_request_url(entry: dict[str, Any]) -> str | None:
    request = entry.get("request", {})
    if not isinstance(request, dict):
        return None
    normalized = normalize_cdkey_receive_url(str(request.get("url", "")))
    return normalized[1] if normalized else None


def _sanitize_entry(
    entry: dict[str, Any],
    canonical_target_url: str,
) -> dict[str, Any]:
    source_request = entry.get("request", {}) if isinstance(entry, dict) else {}
    source_response = entry.get("response", {}) if isinstance(entry, dict) else {}
    response_content = (
        source_response.get("content", {}) if isinstance(source_response, dict) else {}
    )

    return {
        "request": {
            "method": str(source_request.get("method", "")).upper(),
            "url": canonical_target_url,
            "headers": _sanitize_headers(source_request.get("headers", [])),
        },
        "response": {
            "status": int(source_response.get("status", 0) or 0),
            "headers": _sanitize_headers(source_response.get("headers", [])),
            "content": {"text": str(response_content.get("text", "") or "")},
        },
    }


def _headers(container: Any) -> list[dict[str, Any]]:
    if not isinstance(container, dict):
        return []
    headers = container.get("headers", [])
    if not isinstance(headers, list):
        return []
    return [header for header in headers if isinstance(header, dict)]


def _sanitize_headers(headers: Any) -> list[dict[str, Any]]:
    return [
        dict(header)
        for header in headers
        if isinstance(header, dict)
        and not _is_sensitive_header_name(str(header.get("name", "")))
    ]


def _is_sensitive_header_name(name: str) -> bool:
    normalized = name.strip().casefold()
    return (
        normalized in SENSITIVE_HEADER_NAMES
        or "token" in normalized
        or "csrf" in normalized
    )


def _validate_allowed_fields(entry: dict[str, Any], errors: list[str]) -> None:
    for field in entry:
        if field not in ALLOWED_ENTRY_FIELDS:
            errors.append(f"unexpected entry field retained: {field}")

    request = entry.get("request", {}) if isinstance(entry, dict) else {}
    if isinstance(request, dict):
        for field in request:
            if field not in ALLOWED_REQUEST_FIELDS:
                errors.append(f"unexpected request field retained: {field}")

    response = entry.get("response", {}) if isinstance(entry, dict) else {}
    if isinstance(response, dict):
        for field in response:
            if field not in ALLOWED_RESPONSE_FIELDS:
                errors.append(f"unexpected response field retained: {field}")
        content = response.get("content", {})
        if isinstance(content, dict):
            for field in content:
                if field not in ALLOWED_RESPONSE_CONTENT_FIELDS:
                    errors.append(f"unexpected response content field retained: {field}")


__all__ = [
    "CDKeyLiveHarValidation",
    "ALLOWED_ENTRY_FIELDS",
    "ALLOWED_REQUEST_FIELDS",
    "ALLOWED_RESPONSE_FIELDS",
    "SENSITIVE_HEADER_NAMES",
    "load_har",
    "sanitize_cdkey_live_har",
    "validate_cdkey_live_har",
    "write_har",
]
