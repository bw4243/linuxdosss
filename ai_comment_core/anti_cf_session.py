"""Shared Cloudflare-aware request helpers for Linux.do API traffic."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.request import urlopen

import httpx

DEFAULT_BASE_URL = "https://linux.do"
DEFAULT_CDP_ENDPOINT = "http://127.0.0.1:9222"
_SUPPORTED_CHROME_IMPERSONATE_VERSIONS = (99, 100, 101, 104, 107, 110, 116, 119, 120, 123, 124, 131, 133, 136, 142, 145, 146)


def choose_impersonate(user_agent: str = "", env: Optional[Mapping[str, str]] = None) -> str:
    """Choose the curl_cffi impersonation profile for Linux.do requests."""
    source = os.environ if env is None else env
    override = source.get("CURL_IMPERSONATE")
    if override:
        return override
    match = re.search(r"Chrome/(\d+)", user_agent or "")
    if match:
        requested = int(match.group(1))
        supported = [version for version in _SUPPORTED_CHROME_IMPERSONATE_VERSIONS if version <= requested]
        return f"chrome{supported[-1] if supported else _SUPPORTED_CHROME_IMPERSONATE_VERSIONS[0]}"
    return "chrome120"


def get_curl_cffi_requests():
    """Return curl_cffi.requests when installed, otherwise None."""
    try:
        from curl_cffi import requests as curl_requests
    except ImportError:
        return None
    return curl_requests


def has_auth_cookies(cookies: Mapping[str, Any]) -> bool:
    """True when the Linux.do auth cookies needed by API requests exist."""
    return bool(cookies.get("_t")) and bool(cookies.get("_forum_session"))


def load_flat_cookies(path: Path) -> dict[str, str]:
    """Load a flat cookies.json file, returning an empty dict on bad input."""
    try:
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items() if value is not None}


def normalise_cdp_endpoint(endpoint: str) -> str:
    endpoint = endpoint.strip().rstrip("/")
    if not endpoint:
        return DEFAULT_CDP_ENDPOINT
    if endpoint.startswith(("ws://", "wss://", "http://", "https://")):
        return endpoint
    return f"http://{endpoint}"


def browser_websocket_url(endpoint: str) -> str:
    endpoint = normalise_cdp_endpoint(endpoint)
    if endpoint.startswith(("ws://", "wss://")):
        return endpoint
    with urlopen(f"{endpoint}/json/version", timeout=2) as response:
        payload = json.loads(response.read().decode("utf-8"))
    websocket_url = payload.get("webSocketDebuggerUrl")
    if not websocket_url:
        raise RuntimeError("CDP endpoint did not expose webSocketDebuggerUrl")
    return str(websocket_url)


def load_cookies_from_cdp(endpoint: str, domain: str = "linux.do") -> dict[str, str]:
    """Read Linux.do cookies from a running Chrome DevTools endpoint."""
    try:
        import websocket
    except ImportError as exc:
        raise RuntimeError("websocket-client is required for CDP cookie sync") from exc

    ws = websocket.create_connection(
        browser_websocket_url(endpoint),
        timeout=5,
        suppress_origin=True,
    )
    try:
        ws.send(json.dumps({"id": 1, "method": "Storage.getCookies"}))
        while True:
            message = json.loads(ws.recv())
            if message.get("id") != 1:
                continue
            if "error" in message:
                raise RuntimeError(f"CDP Storage.getCookies failed: {message['error']}")
            rows = message.get("result", {}).get("cookies", [])
            cookies: dict[str, str] = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                host = str(row.get("domain") or "")
                name = str(row.get("name") or "")
                value = row.get("value")
                if not name or value is None:
                    continue
                if host == domain or host.endswith(f".{domain}"):
                    cookies[name] = str(value)
            return cookies
    finally:
        ws.close()


def browser_api_headers(base_url: str = DEFAULT_BASE_URL) -> dict[str, str]:
    base = base_url.rstrip("/")
    return {
        "Accept": "application/json, text/plain, */*",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": base,
        "Origin": base,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }


class AntiCFSession:
    """Small Cloudflare-aware session helper for Linux.do API calls."""

    def __init__(
        self,
        cookie_path: Path,
        *,
        base_url: str = DEFAULT_BASE_URL,
        cdp_endpoint: Optional[str] = None,
        user_agent: str = "",
    ) -> None:
        self.cookie_path = Path(cookie_path)
        self.base_url = base_url.rstrip("/")
        self.cdp_endpoint = cdp_endpoint or os.environ.get("CDP_ENDPOINT") or DEFAULT_CDP_ENDPOINT
        self.user_agent = user_agent

    def load_cookies(self) -> dict[str, str]:
        return load_flat_cookies(self.cookie_path)

    def has_auth_cookies(self) -> bool:
        return has_auth_cookies(self.load_cookies())

    def sync_cookies_from_cdp(self, *, require_cf_clearance: bool = True) -> bool:
        try:
            cookies = load_cookies_from_cdp(self.cdp_endpoint)
        except Exception:
            return False
        if not has_auth_cookies(cookies):
            return False
        if require_cf_clearance and not cookies.get("cf_clearance"):
            return False
        try:
            self.cookie_path.parent.mkdir(parents=True, exist_ok=True)
            self.cookie_path.write_text(
                json.dumps(cookies, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            return False
        return True

    def get(self, url: str, *, timeout: int = 10, headers: Optional[Mapping[str, str]] = None):
        request_headers = browser_api_headers(self.base_url)
        if headers:
            request_headers.update({str(key): str(value) for key, value in headers.items()})
        cookies = self.load_cookies()
        curl_requests = get_curl_cffi_requests()
        if curl_requests is not None:
            return curl_requests.get(
                url,
                headers=request_headers,
                cookies=cookies,
                timeout=timeout,
                impersonate=choose_impersonate(self.user_agent),
            )
        return httpx.get(
            url,
            headers=request_headers,
            cookies=cookies,
            timeout=timeout,
            follow_redirects=True,
        )
