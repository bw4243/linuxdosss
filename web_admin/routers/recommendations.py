"""Rule Recommendation API router."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.rule_recommender import RuleRecommender

router = APIRouter(prefix="/admin/recommendations", tags=["recommendations"])
logger = logging.getLogger(__name__)

_viewer_dep = require_role(Role.viewer, Role.operator, Role.admin)
_operator_dep = require_role(Role.operator, Role.admin)
_admin_dep = require_role(Role.admin)


class AcceptBody(BaseModel):
    overrides: Optional[dict] = None


def _get_recommender(request: Request) -> RuleRecommender:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="Settings not initialized")
    assembly = getattr(request.app.state, "watch_assembly", None)
    store = assembly.store() if assembly else None
    return RuleRecommender(
        db_path=request.app.state.config.db_path,
        settings_service=settings,
        runtime_store=store,
    )


def _check_enabled(request: Request) -> bool:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        return False
    return bool(settings.get("WATCH_RECOMMENDATION_ENABLED"))


@router.get("")
def list_recommendations(
    request: Request,
    status: Optional[str] = Query("pending"),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(_viewer_dep),
):
    """List rule recommendations."""
    if not _check_enabled(request):
        return {"items": [], "enabled": False}
    svc = _get_recommender(request)
    items = svc.list_recommendations(status=status, limit=limit, offset=offset)
    return {"items": items, "enabled": True}


@router.post("/refresh")
def refresh_recommendations(
    request: Request,
    user: User = Depends(_admin_dep),
):
    """Generate and persist new recommendations (admin only)."""
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    svc = _get_recommender(request)
    try:
        result = svc.refresh()
    except Exception as exc:
        logger.error("Recommendation refresh failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
    return result


@router.post("/{rec_id}/accept")
def accept_recommendation(
    rec_id: int,
    request: Request,
    body: AcceptBody = AcceptBody(),
    user: User = Depends(_operator_dep),
):
    """Accept a recommendation and create the watch rule."""
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    svc = _get_recommender(request)
    try:
        rule = svc.accept(rec_id, user.username, body.overrides)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": "accepted", "rule_name": rule.name}


@router.post("/{rec_id}/dismiss")
def dismiss_recommendation(
    rec_id: int,
    request: Request,
    user: User = Depends(_operator_dep),
):
    """Dismiss a recommendation."""
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    svc = _get_recommender(request)
    try:
        svc.dismiss(rec_id, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": "dismissed"}
