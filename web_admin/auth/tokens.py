"""JWT token creation and decoding using PyJWT."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import jwt

_ALGORITHM = "HS256"
_EXPIRE_HOURS = int(os.getenv("WEB_ADMIN_TOKEN_EXPIRE_HOURS", "24"))


def create_token(username: str, role: str, secret_key: str) -> str:
    """Create a JWT token."""
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=_EXPIRE_HOURS),
    }
    return jwt.encode(payload, secret_key, algorithm=_ALGORITHM)


def decode_token(token: str, secret_key: str) -> dict | None:
    """Decode and validate a JWT token. Returns payload or None."""
    try:
        return jwt.decode(token, secret_key, algorithms=[_ALGORITHM])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None
