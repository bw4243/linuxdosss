"""Linux.do session / login status endpoints."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ai_comment_core.anti_cf_session import AntiCFSession

from ..auth.dependencies import require_role
from ..auth.models import Role
from ..services.session_health import SessionHealthService, default_paths
from ..services.session_sync import sync_cookies

router = APIRouter(prefix="/session", tags=["session"])

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)
_write_dep = require_role(Role.operator, Role.admin)

# Project root (two levels up from this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

_paths = default_paths(_PROJECT_ROOT)
# ``default_paths`` resolves USER_DATA_DIR_PATH and falls back to the same
# project-local dev path, so an explicit deployment path must not be shadowed
# merely because this checkout happens to contain ``dev_data/user_data``.
_API_COOKIES = _paths["api_cookie_path"]
_BROWSER_COOKIES = _paths["browser_cookie_path"]
_WORKER_SOCKET = _paths["worker_socket_path"]
_WORKER_PROFILE = _paths["worker_profile_path"]

_AUTH_COOKIES = ("_t", "_forum_session")
_CF_COOKIE = "cf_clearance"
_BASE_URL = "https://linux.do"


# ── Response models ──────────────────────────────────────────────

class SessionStatus(BaseModel):
    """Backward-compatible local presence summary."""

    logged_in: bool
    has_cf_clearance: bool
    cookie_sources: Dict[str, bool]
    checked_at: str
    # Extended fields (additive)
    local_auth_only: bool = False
    forum_auth_ready: Optional[bool] = None
    cf_ready: Optional[bool] = None
    online_category: Optional[str] = None
    online_detail: Optional[str] = None


class VerifyResult(BaseModel):
    valid: bool
    username: Optional[str] = None
    user_id: Optional[int] = None
    message: Optional[str] = None
    category: Optional[str] = None
    cf_ready: Optional[bool] = None
    forum_auth_ready: Optional[bool] = None


class RefreshResult(BaseModel):
    success: bool
    message: Optional[str] = None
    browser_opened: bool = False
    source: Optional[str] = None
    cookie_names: list[str] = Field(default_factory=list)
    has_auth: Optional[bool] = None
    has_cf: Optional[bool] = None
    online_valid: Optional[bool] = None


class SessionHealthResponse(BaseModel):
    local: Dict[str, Any]
    online: Dict[str, Any]
    worker: Dict[str, Any]
    checked_at: str


# ── Helpers ──────────────────────────────────────────────────────

def _load_cookies(path: Path) -> Dict[str, Any]:
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return {}


def _has_auth(cookies: Dict[str, Any]) -> bool:
    return bool(cookies.get("_t")) and bool(cookies.get("_forum_session"))


def _worker_paths_for_request(request: Request) -> tuple[Path, Path]:
    """Use the app's configured Worker paths rather than import-time globals.

    ``WebAdminConfig`` can be created programmatically (not only from the
    environment).  Reading it from ``app.state`` prevents the Session API from
    probing a different socket than the Watch collector in that deployment.
    """

    config = getattr(request.app.state, "config", None)
    socket_value = getattr(config, "browser_worker_socket_path", None)
    profile_value = getattr(config, "browser_worker_profile_path", None)
    socket_path = Path(socket_value) if socket_value else _WORKER_SOCKET
    profile_path = Path(profile_value) if profile_value else _WORKER_PROFILE
    return socket_path, profile_path


def _health_service(
    *,
    include_online_by_default: bool = True,
    worker_socket_path: Path = _WORKER_SOCKET,
    worker_profile_path: Path = _WORKER_PROFILE,
) -> SessionHealthService:
    return SessionHealthService(
        api_cookie_path=_API_COOKIES,
        browser_cookie_path=_BROWSER_COOKIES,
        worker_socket_path=worker_socket_path,
        worker_profile_path=worker_profile_path,
        base_url=_BASE_URL,
        include_online_by_default=include_online_by_default,
    )


def _response_json(resp: Any) -> Optional[Dict[str, Any]]:
    try:
        data = resp.json()
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _is_not_logged_in_response(resp: Any, data: Optional[Dict[str, Any]]) -> bool:
    if resp.status_code not in (401, 403):
        return False
    if not data:
        return True
    error_type = str(data.get("error_type") or "").lower()
    if error_type in {"not_logged_in", "invalid_access"}:
        return True
    errors = data.get("errors") or []
    if isinstance(errors, list):
        joined = " ".join(str(item) for item in errors).lower()
        if "logged in" in joined or "log in" in joined or "登录" in joined:
            return True
    return True


def _optional_profile(anti_cf: AntiCFSession) -> tuple[Optional[str], Optional[int]]:
    try:
        resp = anti_cf.get(f"{_BASE_URL}/session/current.json", timeout=10)
    except Exception:
        return None, None
    if resp.status_code != 200:
        return None, None
    data = _response_json(resp)
    if not data:
        return None, None
    user_info = data.get("current_user") or data.get("user") or {}
    if not isinstance(user_info, dict):
        user_info = {}
    user_id = data.get("current_user_id") or user_info.get("id")
    username = user_info.get("username")
    if username is not None and not isinstance(username, str):
        username = None
    if user_id is not None and not isinstance(user_id, int):
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            user_id = None
    return username, user_id


# ── Endpoints ────────────────────────────────────────────────────

@router.get("/status", response_model=SessionStatus)
def session_status(request: Request, user=Depends(_read_dep)) -> SessionStatus:
    """Local cookie presence + lightweight health snapshot (no mandatory online probe)."""
    worker_socket, worker_profile = _worker_paths_for_request(request)
    health = _health_service(
        include_online_by_default=False,
        worker_socket_path=worker_socket,
        worker_profile_path=worker_profile,
    ).build(include_online=False)
    browser = _load_cookies(_BROWSER_COOKIES)
    api = _load_cookies(_API_COOKIES)
    merged = {**browser, **api}
    local_auth = _has_auth(merged) or health.local.has_auth_cookies
    return SessionStatus(
        logged_in=local_auth,
        has_cf_clearance=bool(merged.get(_CF_COOKIE)) or health.local.has_cf_clearance,
        cookie_sources={
            "browser": _has_auth(browser),
            "api": _has_auth(api),
            "worker_profile": health.local.sources.get("worker_profile", False),
        },
        checked_at=datetime.now(timezone.utc).isoformat(),
        local_auth_only=local_auth,
        forum_auth_ready=None,
        cf_ready=None,
        online_category=None,
        online_detail="使用「在线验证」或 /session/health 获取在线状态",
    )


@router.get("/health", response_model=SessionHealthResponse)
def session_health(request: Request, user=Depends(_read_dep)) -> SessionHealthResponse:
    """Full local + online + worker health (includes network probes)."""
    worker_socket, worker_profile = _worker_paths_for_request(request)
    health = _health_service(
        include_online_by_default=True,
        worker_socket_path=worker_socket,
        worker_profile_path=worker_profile,
    ).build(include_online=True)
    payload = health.to_dict()
    return SessionHealthResponse(**payload)


@router.get("/verify", response_model=VerifyResult)
def session_verify(request: Request, user=Depends(_read_dep)) -> VerifyResult:
    """Verify cookies against the live forum API via notifications probe."""
    worker_socket, worker_profile = _worker_paths_for_request(request)
    online = _health_service(
        include_online_by_default=True,
        worker_socket_path=worker_socket,
        worker_profile_path=worker_profile,
    ).probe_online()
    if online.forum_auth_ready:
        return VerifyResult(
            valid=True,
            username=online.username,
            user_id=online.user_id,
            message=online.detail or "在线会话有效",
            category=online.category,
            cf_ready=online.cf_ready,
            forum_auth_ready=True,
        )
    return VerifyResult(
        valid=False,
        message=online.detail or "在线会话无效",
        category=online.category,
        cf_ready=online.cf_ready,
        forum_auth_ready=False,
    )


@router.post("/refresh", response_model=RefreshResult)
def session_refresh(request: Request, user=Depends(_write_dep)) -> RefreshResult:
    """Unified cookie sync bus: worker → CDP → legacy script."""
    worker_socket, _worker_profile = _worker_paths_for_request(request)
    result = sync_cookies(
        api_cookie_path=_API_COOKIES,
        worker_socket_path=worker_socket if worker_socket.exists() else None,
        project_root=_PROJECT_ROOT,
        cdp_endpoint=os.environ.get("CDP_ENDPOINT"),
        verify_online=True,
        base_url=_BASE_URL,
    )
    return RefreshResult(
        success=bool(result.success),
        message=result.message,
        browser_opened=result.source == "legacy" and not result.success,
        source=result.source,
        cookie_names=list(result.cookie_names),
        has_auth=result.has_auth,
        has_cf=result.has_cf,
        online_valid=result.online_valid,
    )
