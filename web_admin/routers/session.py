"""Linux.do session / login status endpoints."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role

router = APIRouter(prefix="/session", tags=["session"])

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)

# Project root (two levels up from this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Cookie file locations
_BROWSER_COOKIES = _PROJECT_ROOT / "browser_data" / "cookies.json"
_API_COOKIES = _PROJECT_ROOT / "dev_data" / "user_data" / "cookies.json"

# Auth cookie names (from GUI's _clear_stale_auth_cookies)
_AUTH_COOKIES = ("_t", "_forum_session")
_CF_COOKIE = "cf_clearance"
_BASE_URL = "https://linux.do"


# ── Response models ──────────────────────────────────────────────

class SessionStatus(BaseModel):
    logged_in: bool
    has_cf_clearance: bool
    cookie_sources: Dict[str, bool]
    checked_at: str


class VerifyResult(BaseModel):
    valid: bool
    username: Optional[str] = None
    user_id: Optional[int] = None
    message: Optional[str] = None


class RefreshResult(BaseModel):
    success: bool
    message: Optional[str] = None
    browser_opened: bool = False


# ── Helpers ──────────────────────────────────────────────────────

def _load_cookies(path: Path) -> Dict[str, Any]:
    """Load a flat {name: value} cookie file, return {} on any error."""
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return {}


def _has_auth(cookies: Dict[str, Any]) -> bool:
    """True when both _t and _forum_session are present and non-empty."""
    return bool(cookies.get("_t")) and bool(cookies.get("_forum_session"))


# ── Endpoints ────────────────────────────────────────────────────

@router.get("/status", response_model=SessionStatus)
def session_status(user=Depends(_read_dep)) -> SessionStatus:
    """Fast local-only cookie presence check (no network)."""
    browser = _load_cookies(_BROWSER_COOKIES)
    api = _load_cookies(_API_COOKIES)

    # Merge for the main check -- API cookies take priority
    merged = {**browser, **api}

    return SessionStatus(
        logged_in=_has_auth(merged),
        has_cf_clearance=bool(merged.get(_CF_COOKIE)),
        cookie_sources={
            "browser": _has_auth(browser),
            "api": _has_auth(api),
        },
        checked_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/verify", response_model=VerifyResult)
def session_verify(user=Depends(_read_dep)) -> VerifyResult:
    """Verify cookies against the live forum API.

    Unlike /status (local-only), this makes an HTTP request to
    /session/current.json to confirm the session is still valid.
    """
    cookies = _load_cookies(_API_COOKIES)
    if not _has_auth(cookies):
        return VerifyResult(valid=False, message="无有效 cookie")

    cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items() if k in _AUTH_COOKIES)
    try:
        resp = httpx.get(
            f"{_BASE_URL}/session/current.json",
            headers={
                "Cookie": cookie_header,
                "Referer": _BASE_URL,
                "Origin": _BASE_URL,
            },
            timeout=10,
            follow_redirects=True,
        )
    except httpx.RequestError as exc:
        return VerifyResult(valid=False, message=f"验证请求失败: {exc}")

    if resp.status_code == 200:
        try:
            data = resp.json()
        except json.JSONDecodeError:
            return VerifyResult(valid=False, message="API 返回了非 JSON 响应")
        user_info = data.get("user") or {}
        return VerifyResult(
            valid=True,
            username=user_info.get("username"),
            user_id=data.get("current_user_id") or user_info.get("id"),
        )

    # 401 / 403 -> cookies expired
    return VerifyResult(valid=False, message="cookie 已过期，请重新登录")


_REFRESH_SCRIPT = _PROJECT_ROOT / "refresh_api_cookies.py"


@router.post("/refresh", response_model=RefreshResult)
def session_refresh(user=Depends(_read_dep)) -> RefreshResult:
    """Run the cookie refresh script and return the result.

    Validates that the script path is within the project root to prevent
    path traversal attacks.
    """
    script = _REFRESH_SCRIPT
    # Security: ensure the resolved script path stays inside the project root
    if not script.resolve().is_relative_to(_PROJECT_ROOT):
        return RefreshResult(success=False, message="脚本路径不安全")

    if not script.is_file():
        return RefreshResult(success=False, message="刷新脚本不存在")

    try:
        result = subprocess.run(
            ["python3", str(script), "--once", "--open-browser-on-failure"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return RefreshResult(success=False, message="刷新超时")
    except (subprocess.SubprocessError, OSError) as exc:
        return RefreshResult(success=False, message=str(exc))

    if result.returncode == 0:
        return RefreshResult(success=True)

    stdout = result.stdout if isinstance(result.stdout, str) else ""
    stderr = result.stderr if isinstance(result.stderr, str) else ""
    message = stdout or stderr or "刷新失败"
    return RefreshResult(
        success=False,
        message=message,
        browser_opened=result.returncode == 2,
    )
