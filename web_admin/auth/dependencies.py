"""FastAPI dependencies for auth."""

from __future__ import annotations

import sqlite3
from typing import Callable

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .models import Role, User
from .tokens import decode_token

_bearer = HTTPBearer(auto_error=False)


def resolve_user_from_access_token(request: Request, token: str) -> tuple[User | None, str]:
    """Validate an access token and resolve the active user it represents."""
    config = request.app.state.config
    payload = decode_token(token, config.secret_key)
    if payload is None:
        return None, "Invalid or expired token"

    # Check revocation epoch (server-wide kill switch)
    settings = getattr(request.app.state, "settings", None)
    if settings is not None:
        revocation_epoch = settings.get("WEB_ADMIN_TOKEN_REVOCATION_EPOCH")
        if payload.get("iat", 0) < revocation_epoch:
            return None, "Token revoked by server policy"

    # Fetch user with token_version in a single query
    username = payload["sub"]
    conn = sqlite3.connect(config.db_path)
    cur = conn.execute(
        "SELECT id, username, password_hash, role, created_at, is_active, token_version FROM users WHERE username = ?",
        (username,),
    )
    row = cur.fetchone()
    conn.close()

    if row is None or not bool(row[5]):
        return None, "User not found or inactive"

    # Check token_version
    user_token_version = row[6] if row[6] is not None else 0
    if payload.get("tv", 0) < user_token_version:
        return None, "Token revoked"

    return User(
        id=row[0],
        username=row[1],
        password_hash=row[2],
        role=Role(row[3]),
        created_at=row[4],
        is_active=bool(row[5]),
    ), ""


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """Extract and validate current user from JWT token."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user, detail = resolve_user_from_access_token(request, credentials.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail=detail)
    return user


def require_role(*roles: Role) -> Callable:
    """Return a dependency that checks the user has one of the given roles."""
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker
