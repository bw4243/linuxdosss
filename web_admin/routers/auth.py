"""Auth endpoints: login, logout, me, refresh, sessions."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..auth.dependencies import get_current_user, require_role
from ..auth.models import Role, User
from ..auth.service import authenticate, get_user_token_version, increment_token_version
from ..auth.sessions import SessionStore
from ..auth.tokens import (
    create_access_token,
    create_refresh_token_raw,
    create_token,
    hash_refresh_token,
)
from ..auth import session_metrics

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class LoginRequest(BaseModel):
    username: str
    password: str
    device_label: Optional[str] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    session_id: Optional[str] = None
    expires_at: Optional[str] = None


class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool


class SessionResponse(BaseModel):
    id: str
    device_label: Optional[str]
    created_at: str
    last_used_at: str
    expires_at: str


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    session_id: Optional[str] = None
    expires_at: Optional[str] = None


def _get_settings(request: Request):
    return getattr(request.app.state, "settings", None)


def _refresh_enabled(request: Request) -> bool:
    settings = _get_settings(request)
    if settings is None:
        return False
    return bool(settings.get("WEB_ADMIN_REFRESH_ENABLED"))


def _set_refresh_cookie(response: Response, raw_token: str, expires_at: datetime, dev_mode: bool) -> None:
    response.set_cookie(
        key="refresh_token",
        value=raw_token,
        httponly=True,
        secure=not dev_mode,
        samesite="lax",
        path="/auth",
        expires=int(expires_at.timestamp()),
    )


def _clear_refresh_cookie(response: Response, dev_mode: bool) -> None:
    response.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=not dev_mode,
        samesite="lax",
        path="/auth",
    )


def _set_access_cookie(response: Response, token: str, dev_mode: bool) -> None:
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=not dev_mode,
        samesite="lax",
        path="/",
    )


def _clear_access_cookie(response: Response, dev_mode: bool) -> None:
    response.delete_cookie(
        key="access_token",
        httponly=True,
        secure=not dev_mode,
        samesite="lax",
        path="/",
    )


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, response: Response):
    config = request.app.state.config
    user = authenticate(config.db_path, body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not _refresh_enabled(request):
        # Legacy mode: simple access token
        token = create_token(user.username, user.role.value, config.secret_key)
        _set_access_cookie(response, token, config.dev_mode)
        return LoginResponse(access_token=token)

    # Refresh mode
    settings = _get_settings(request)
    expire_minutes = int(settings.get("WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES"))
    expire_days = int(settings.get("WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS"))
    token_version = get_user_token_version(config.db_path, user.username)

    session_id, raw_token = create_refresh_token_raw()
    token_hash = hash_refresh_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(days=expire_days)

    store = SessionStore(config.db_path)
    store.create(
        session_id=session_id,
        user_id=user.id,
        refresh_token_hash=token_hash,
        expires_at=expires_at.isoformat(),
        device_label=body.device_label,
    )
    session_metrics.inc_sessions_created()

    access_token = create_access_token(
        user.username, user.role.value, token_version, config.secret_key,
        expire_minutes=expire_minutes, session_id=session_id,
    )

    _set_refresh_cookie(response, raw_token, expires_at, config.dev_mode)
    _set_access_cookie(response, access_token, config.dev_mode)

    return LoginResponse(
        access_token=access_token,
        session_id=session_id,
        expires_at=expires_at.isoformat(),
    )


@router.post("/refresh", response_model=RefreshResponse)
def refresh(request: Request, response: Response, refresh_token: Optional[str] = Cookie(None)):
    config = request.app.state.config

    # Feature flag check: if refresh is disabled, reject and clear cookie
    if not _refresh_enabled(request):
        disabled_response = JSONResponse(
            status_code=401,
            content={"detail": "Refresh token disabled"},
        )
        _clear_refresh_cookie(disabled_response, config.dev_mode)
        session_metrics.inc_refresh_attempts("disabled")
        return disabled_response

    if refresh_token is None:
        session_metrics.inc_refresh_attempts("not_found")
        raise HTTPException(status_code=401, detail="No refresh token")

    config = request.app.state.config
    token_hash = hash_refresh_token(refresh_token)
    store = SessionStore(config.db_path)
    session = store.get_by_hash(token_hash)

    if session is None:
        session_metrics.inc_refresh_attempts("not_found")
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # Reuse detection: if session is already revoked, someone is replaying
    if session.revoked_at is not None:
        session_metrics.inc_refresh_attempts("reuse")
        session_metrics.inc_sessions_revoked("reuse_detection")
        # Revoke ALL sessions for this user (security measure)
        store.revoke_all_user(session.user_id)
        logger.warning(
            "Refresh token reuse detected for user_id=%d session=%s — revoking all sessions",
            session.user_id, session.id,
        )
        _clear_refresh_cookie(response, config.dev_mode)
        raise HTTPException(status_code=401, detail="Refresh token reuse detected")

    # Check expiry
    now = datetime.now(timezone.utc)
    expires_at = datetime.fromisoformat(session.expires_at)
    if now > expires_at:
        session_metrics.inc_refresh_attempts("expired")
        raise HTTPException(status_code=401, detail="Refresh token expired")

    settings = _get_settings(request)
    expire_minutes = int(settings.get("WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES"))
    expire_days = int(settings.get("WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS"))
    rotate = bool(settings.get("WEB_ADMIN_REFRESH_ROTATE"))

    # Get user info for access token
    from ..auth.service import get_user_by_username
    conn_import = __import__("sqlite3").connect(config.db_path)
    cur = conn_import.execute(
        "SELECT username, role, token_version FROM users WHERE id = ?",
        (session.user_id,),
    )
    user_row = cur.fetchone()
    conn_import.close()

    if user_row is None:
        session_metrics.inc_refresh_attempts("not_found")
        raise HTTPException(status_code=401, detail="User not found")

    username, role, token_version = user_row[0], user_row[1], int(user_row[2] or 0)

    new_session_id = session.id
    new_expires_at = session.expires_at

    if rotate:
        # Revoke old session, create new one
        store.revoke(session.id)
        new_sid, new_raw = create_refresh_token_raw()
        new_hash = hash_refresh_token(new_raw)
        new_exp = datetime.now(timezone.utc) + timedelta(days=expire_days)
        store.create(
            session_id=new_sid,
            user_id=session.user_id,
            refresh_token_hash=new_hash,
            expires_at=new_exp.isoformat(),
            device_label=session.device_label,
            rotated_from=session.id,
        )
        session_metrics.inc_sessions_created()
        _set_refresh_cookie(response, new_raw, new_exp, config.dev_mode)
        new_session_id = new_sid
        new_expires_at = new_exp.isoformat()
    else:
        store.touch(session.id)

    access_token = create_access_token(
        username, role, token_version, config.secret_key,
        expire_minutes=expire_minutes, session_id=new_session_id,
    )
    session_metrics.inc_refresh_attempts("ok")
    _set_access_cookie(response, access_token, config.dev_mode)

    return RefreshResponse(
        access_token=access_token,
        session_id=new_session_id,
        expires_at=new_expires_at,
    )


@router.post("/logout")
def logout(request: Request, response: Response, refresh_token: Optional[str] = Cookie(None)):
    """Logout: revoke refresh session if present."""
    config = request.app.state.config
    if refresh_token and _refresh_enabled(request):
        token_hash = hash_refresh_token(refresh_token)
        store = SessionStore(config.db_path)
        session = store.get_by_hash(token_hash)
        if session and session.revoked_at is None:
            store.revoke(session.id)
            session_metrics.inc_sessions_revoked("user_logout")
    _clear_refresh_cookie(response, config.dev_mode)
    _clear_access_cookie(response, config.dev_mode)
    return {"detail": "Logged out"}


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, username=user.username, role=user.role.value, is_active=user.is_active)


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


@router.put("/password")
def change_password(body: ChangePasswordRequest, request: Request, user: User = Depends(get_current_user)):
    from ..auth.passwords import verify_password
    from ..auth.service import update_password
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Old password is incorrect")
    config = request.app.state.config
    if not config.dev_mode and len(body.new_password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    update_password(config.db_path, user.username, body.new_password)
    session_metrics.inc_sessions_revoked("password_change")
    return {"detail": "Password updated"}


# --- Session management endpoints ---

@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(request: Request, user: User = Depends(get_current_user)):
    config = request.app.state.config
    store = SessionStore(config.db_path)
    sessions = store.list_by_user(user.id, active_only=True)
    return [
        SessionResponse(
            id=s.id, device_label=s.device_label,
            created_at=s.created_at, last_used_at=s.last_used_at, expires_at=s.expires_at,
        )
        for s in sessions
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, request: Request, user: User = Depends(get_current_user)):
    config = request.app.state.config
    store = SessionStore(config.db_path)
    session = store.get_by_id(session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    store.revoke(session_id)
    session_metrics.inc_sessions_revoked("user_logout")
    return {"detail": "Session revoked"}


@router.post("/sessions/revoke-all")
def revoke_all_sessions(request: Request, user: User = Depends(get_current_user)):
    config = request.app.state.config
    store = SessionStore(config.db_path)
    store.revoke_all_user(user.id)
    increment_token_version(config.db_path, user.username)
    session_metrics.inc_sessions_revoked("revoke_all")
    return {"detail": "All sessions revoked"}
