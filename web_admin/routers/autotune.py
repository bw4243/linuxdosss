"""Autotune API router — feedback-driven rule suggestions."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.autotune import AutotuneService

router = APIRouter(prefix="/admin/autotune", tags=["autotune"])
logger = logging.getLogger(__name__)

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)
_write_dep = require_role(Role.operator, Role.admin)


def _get_service(request: Request) -> AutotuneService:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="Settings not initialized")
    return AutotuneService(
        db_path=request.app.state.config.db_path,
        settings_service=settings,
    )


@router.get("/suggestions")
def list_suggestions(
    request: Request,
    rule: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    user: User = Depends(_read_dep),
):
    """List autotune suggestions with optional filters."""
    service = _get_service(request)
    enabled = service._get_setting("WATCH_AUTOTUNE_ENABLED")
    if not enabled:
        return {"items": [], "enabled": False}
    items = service.list_suggestions(rule_name=rule, status=status)
    return {"items": [_suggestion_dict(s) for s in items], "enabled": True}


@router.post("/generate")
def generate_suggestions(
    request: Request,
    rule: Optional[str] = Query(None),
    user: User = Depends(_write_dep),
):
    """Generate new autotune suggestions."""
    service = _get_service(request)
    enabled = service._get_setting("WATCH_AUTOTUNE_ENABLED")
    if not enabled:
        return {"items": [], "count": 0, "enabled": False}
    try:
        items = service.generate_suggestions(rule_name=rule)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"items": [_suggestion_dict(s) for s in items], "count": len(items), "enabled": True}


@router.post("/suggestions/{suggestion_id}/apply")
def apply_suggestion(
    suggestion_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    """Apply a pending suggestion."""
    service = _get_service(request)
    try:
        result = service.apply_suggestion(suggestion_id, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _suggestion_dict(result)


@router.post("/suggestions/{suggestion_id}/reject")
def reject_suggestion(
    suggestion_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    """Reject a pending suggestion."""
    service = _get_service(request)
    try:
        service.reject_suggestion(suggestion_id, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": "rejected"}


def _suggestion_dict(s) -> dict:
    return {
        "id": s.id,
        "rule_name": s.rule_name,
        "action": s.action,
        "current_value": s.current_value,
        "suggested_value": s.suggested_value,
        "evidence_hit_ids": s.evidence_hit_ids,
        "metrics": s.metrics,
        "created_at": s.created_at,
        "status": s.status,
        "resolved_at": s.resolved_at,
        "resolved_by": s.resolved_by,
        "applied_rule_version_id": s.applied_rule_version_id,
    }
