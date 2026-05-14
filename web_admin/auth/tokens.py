"""JWT token creation and decoding using PyJWT."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt

_ALGORITHM = "HS256"
_MESSAGE_STREAM_TOKEN_TYPE = "messages_stream"


def create_access_token(
    username: str,
    role: str,
    token_version: int,
    secret_key: str,
    expire_minutes: int = 15,
    session_id: str | None = None,
) -> str:
    """Create a JWT access token with iat and tv claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "tv": token_version,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    if session_id:
        payload["jti"] = session_id
    return jwt.encode(payload, secret_key, algorithm=_ALGORITHM)


def create_token(username: str, role: str, secret_key: str) -> str:
    """Legacy: create a JWT token with 24h expiry (backward compat)."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "tv": 0,
        "exp": now + timedelta(hours=24),
    }
    return jwt.encode(payload, secret_key, algorithm=_ALGORITHM)


def decode_token(token: str, secret_key: str) -> dict | None:
    """Decode and validate a JWT token. Returns payload or None."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=[_ALGORITHM])
        # Backward compat: old tokens without tv get tv=0
        if "tv" not in payload:
            payload["tv"] = 0
        if "iat" not in payload:
            payload["iat"] = 0
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def create_message_stream_token(
    username: str,
    role: str,
    secret_key: str,
    expire_seconds: int = 60,
) -> str:
    """Create a short-lived JWT for EventSource message streams.

    Access tokens must not be placed in EventSource URLs because query strings
    can be persisted by access logs and browser history. The stream token is
    intentionally scoped and short-lived; it is only used to establish the SSE
    connection.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "typ": _MESSAGE_STREAM_TOKEN_TYPE,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(seconds=expire_seconds),
    }
    return jwt.encode(payload, secret_key, algorithm=_ALGORITHM)


def decode_message_stream_token(token: str, secret_key: str) -> dict | None:
    """Decode a scoped message-stream token."""
    payload = decode_token(token, secret_key)
    if payload is None or payload.get("typ") != _MESSAGE_STREAM_TOKEN_TYPE:
        return None
    return payload


def create_refresh_token_raw() -> tuple[str, str]:
    """Generate a new session id and raw refresh token.

    Returns (session_id, raw_token). The raw_token is sent to the client
    via Set-Cookie; only its hash is stored in DB.
    """
    session_id = str(uuid.uuid4())
    raw_token = secrets.token_urlsafe(48)
    return session_id, raw_token


def hash_refresh_token(raw: str) -> str:
    """SHA-256 hash of a raw refresh token for DB storage."""
    return hashlib.sha256(raw.encode()).hexdigest()
