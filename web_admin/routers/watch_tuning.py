"""Watch tuning metrics and semi-auto suggestion API."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.watch_tuning import WatchTuningService

router = APIRouter(prefix="/watch", tags=["watch-tuning"])

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)
_write_dep = require_role(Role.operator, Role.admin)


def _service(request: Request) -> WatchTuningService:
    return WatchTuningService(
        db_path=request.app.state.config.db_path,
        settings_service=getattr(request.app.state, "settings", None),
    )


@router.get("/quality/rules")
def rule_quality(
    request: Request,
    rule: str = Query("ai"),
    user: User = Depends(_read_dep),
):
    return asdict(_service(request).quality_summary(rule))


@router.get("/tuning/suggestions")
def list_or_generate_suggestions(
    request: Request,
    rule: str = Query("ai"),
    generate: bool = Query(False),
    user: User = Depends(_read_dep),
):
    service = _service(request)
    items = service.generate_suggestions(rule) if generate else service.list_suggestions(rule_name=rule)
    return {"items": [asdict(item) for item in items]}


@router.post("/tuning/suggestions/{suggestion_id}/validate")
def validate_suggestion(
    suggestion_id: int,
    request: Request,
    run_noop_scan: bool = Query(False),
    user: User = Depends(_write_dep),
):
    try:
        return _service(request).validate_suggestion(
            suggestion_id,
            user=user.username,
            run_noop_scan=run_noop_scan,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/tuning/suggestions/{suggestion_id}/apply")
def apply_suggestion(
    suggestion_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    try:
        return asdict(_service(request).apply_suggestion(suggestion_id, user=user.username))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/rules/{rule_name}/rollback")
def rollback_rule(
    rule_name: str,
    request: Request,
    user: User = Depends(_write_dep),
):
    try:
        return _service(request).rollback_latest(rule_name, user=user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
