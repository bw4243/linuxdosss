"""Messages router — in-app notification center.

Prefix: /me/messages
All endpoints require authentication.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from ..auth.dependencies import get_current_user, resolve_user_from_access_token
from ..auth.models import User
from ..auth.tokens import (
    create_message_stream_token,
    decode_message_stream_token,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/me/messages", tags=["messages"])


@router.get("")
def list_messages(
    request: Request,
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
):
    """List messages for the current user."""
    svc = request.app.state.messages
    safe_limit = max(1, min(int(limit), 200))
    safe_offset = max(0, int(offset))
    messages = svc.list_messages(
        user.username,
        unread_only=unread_only,
        limit=safe_limit,
        offset=safe_offset,
    )
    total = svc.count_messages(user.username, unread_only=unread_only)
    return {
        "items": messages,
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
    }


@router.get("/unread-count")
def unread_count(request: Request, user: User = Depends(get_current_user)):
    """Get unread message count for the current user."""
    svc = request.app.state.messages
    count = svc.unread_count(user.username)
    return {"count": count}


@router.post("/stream-token")
def create_stream_token(request: Request, user: User = Depends(get_current_user)):
    """Issue a short-lived, scoped token for EventSource connections."""
    config = request.app.state.config
    token = create_message_stream_token(
        user.username,
        user.role.value,
        config.secret_key,
        expire_seconds=60,
    )
    return {"token": token, "expires_in": 60}


@router.post("/{message_id}/read")
def mark_read(message_id: int, request: Request, user: User = Depends(get_current_user)):
    """Mark a single message as read."""
    svc = request.app.state.messages
    ok = svc.mark_read(message_id, user.username)
    if not ok:
        raise HTTPException(status_code=404, detail="Message not found or already read")
    return {"detail": "ok"}


@router.post("/read-all")
def mark_all_read(request: Request, user: User = Depends(get_current_user)):
    """Mark all messages as read for the current user."""
    svc = request.app.state.messages
    count = svc.mark_all_read(user.username)
    return {"detail": "ok", "count": count}


@router.delete("/{message_id}")
def delete_message(message_id: int, request: Request, user: User = Depends(get_current_user)):
    """Delete a message."""
    svc = request.app.state.messages
    ok = svc.delete_message(message_id, user.username)
    if not ok:
        raise HTTPException(status_code=404, detail="Message not found")
    return {"detail": "ok"}


def _authenticate_sse(request: Request) -> Optional[str]:
    """Authenticate SSE connection via Authorization header, cookie, or query param.

    EventSource cannot set custom headers, so we support:
    1. Authorization: Bearer <access-token> (for custom EventSource wrappers)
    2. ?token=<short-lived-stream-token> query parameter
    3. access_token cookie (if set by frontend)
    """
    config = request.app.state.config
    secret = config.secret_key

    # Try Authorization header first
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        user, _detail = resolve_user_from_access_token(request, token)
        if user:
            return user.username

    # Try query param
    token = request.query_params.get("token")
    if token:
        payload = decode_message_stream_token(token, secret)
        if payload:
            return payload["sub"]

    # Try cookie
    token = request.cookies.get("access_token")
    if token:
        user, _detail = resolve_user_from_access_token(request, token)
        if user:
            return user.username

    return None


@router.get("/stream")
async def message_stream(request: Request):
    """SSE endpoint for real-time message notifications.

    Authenticates via Authorization header, short-lived query token, or cookie.
    Sends 'message' events for new messages and 'ping' keepalives every 30s.
    """
    username = _authenticate_sse(request)
    if not username:
        raise HTTPException(status_code=401, detail="Not authenticated")

    broadcaster = request.app.state.sse_broadcaster
    queue = broadcaster.subscribe(username)

    async def event_generator():
        try:
            while True:
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"event: message\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive ping
                    yield "event: ping\ndata: {}\n\n"
                # Check if client disconnected
                if await request.is_disconnected():
                    break
        finally:
            broadcaster.unsubscribe(username, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
