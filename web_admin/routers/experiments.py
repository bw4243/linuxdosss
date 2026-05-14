"""A/B Testing experiments API router."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.experiments import ExperimentService

router = APIRouter(prefix="/admin/experiments", tags=["experiments"])
logger = logging.getLogger(__name__)

_viewer_dep = require_role(Role.viewer, Role.operator, Role.admin)
_operator_dep = require_role(Role.operator, Role.admin)
_admin_dep = require_role(Role.admin)


class CreateBody(BaseModel):
    name: str
    rule_name: str
    variant_a_payload: str
    variant_b_payload: str
    traffic_split: float = 0.5
    notes: Optional[str] = None


class AdoptBody(BaseModel):
    variant: str


def _get_service(request: Request) -> ExperimentService:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="Settings not initialized")
    return ExperimentService(
        db_path=request.app.state.config.db_path,
        settings_service=settings,
    )


def _check_enabled(request: Request) -> bool:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        return False
    return bool(settings.get("WATCH_EXPERIMENTS_ENABLED"))


@router.get("/summary")
def list_summaries(
    request: Request,
    status: Optional[str] = Query(None),
    rule_name: Optional[str] = Query(None),
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        return {"items": [], "enabled": False}
    service = _get_service(request)
    items = service.list_summaries(status=status, rule_name=rule_name)
    return {"items": [_summary_dict(s) for s in items], "enabled": True}


@router.get("/{exp_id}/summary")
def get_summary(
    exp_id: int,
    request: Request,
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        return {"items": []}
    service = _get_service(request)
    try:
        s = service.summary(exp_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return _summary_dict(s)


@router.get("/{exp_id}/adopt-preview")
def adopt_preview(
    exp_id: int,
    request: Request,
    variant: str = Query(...),
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    try:
        preview = service.adopt_preview(exp_id, variant)
    except ValueError as exc:
        detail = str(exc)
        if "not found" in detail:
            raise HTTPException(status_code=404, detail=detail)
        raise HTTPException(status_code=422, detail=detail)
    return {
        "summary": _summary_dict(preview.summary),
        "selected_variant": preview.selected_variant,
        "selected_payload_parsed": preview.selected_payload_parsed,
        "live_rule_name": preview.live_rule_name,
        "fields_that_will_change": preview.fields_that_will_change,
        "warnings": preview.warnings,
    }


@router.get("")
def list_experiments(
    request: Request,
    status: Optional[str] = Query(None),
    rule_name: Optional[str] = Query(None),
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        return {"items": [], "enabled": False}
    service = _get_service(request)
    items = service.list(status=status, rule_name=rule_name)
    return {"items": [_record_dict(r) for r in items], "enabled": True}


@router.get("/{exp_id}")
def get_experiment(
    exp_id: int,
    request: Request,
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        return {"items": []}
    service = _get_service(request)
    try:
        rec = service.get(exp_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return _record_dict(rec)


@router.get("/{exp_id}/metrics")
def get_metrics(
    exp_id: int,
    request: Request,
    user: User = Depends(_viewer_dep),
):
    if not _check_enabled(request):
        return {"items": []}
    service = _get_service(request)
    try:
        m = service.metrics(exp_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {
        "variant_a": _variant_dict(m.variant_a),
        "variant_b": _variant_dict(m.variant_b),
        "sample_size_sufficient": m.sample_size_sufficient,
    }


@router.post("")
def create_experiment(
    body: CreateBody,
    request: Request,
    user: User = Depends(_operator_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    rec = service.create(
        name=body.name,
        rule_name=body.rule_name,
        variant_a_payload=body.variant_a_payload,
        variant_b_payload=body.variant_b_payload,
        traffic_split=body.traffic_split,
        notes=body.notes,
    )
    return _record_dict(rec)


@router.post("/{exp_id}/start")
def start_experiment(
    exp_id: int,
    request: Request,
    user: User = Depends(_operator_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    try:
        rec = service.start(exp_id)
    except ValueError as exc:
        detail = str(exc)
        if "Max running" in detail:
            raise HTTPException(status_code=409, detail=detail)
        raise HTTPException(status_code=422, detail=detail)
    return _record_dict(rec)


@router.post("/{exp_id}/stop")
def stop_experiment(
    exp_id: int,
    request: Request,
    user: User = Depends(_operator_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    try:
        rec = service.stop(exp_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _record_dict(rec)


@router.post("/{exp_id}/adopt")
def adopt_experiment(
    exp_id: int,
    body: AdoptBody,
    request: Request,
    user: User = Depends(_admin_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    try:
        rec = service.adopt(exp_id, body.variant, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _record_dict(rec)


@router.post("/{exp_id}/discard")
def discard_experiment(
    exp_id: int,
    request: Request,
    user: User = Depends(_admin_dep),
):
    if not _check_enabled(request):
        raise HTTPException(status_code=503, detail="feature_disabled")
    service = _get_service(request)
    try:
        rec = service.discard(exp_id, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _record_dict(rec)


def _record_dict(r) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "rule_name": r.rule_name,
        "variant_a_payload": r.variant_a_payload,
        "variant_b_payload": r.variant_b_payload,
        "traffic_split": r.traffic_split,
        "status": r.status,
        "created_at": r.created_at,
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "winner": r.winner,
        "adopted_rule_name": r.adopted_rule_name,
        "notes": r.notes,
    }


def _variant_dict(v) -> dict:
    return {
        "exposures": v.exposures,
        "hits": v.hits,
        "feedback_good": v.feedback_good,
        "feedback_bad": v.feedback_bad,
        "feedback_skip": v.feedback_skip,
        "precision": v.precision,
        "hit_rate": v.hit_rate,
    }


def _summary_dict(s) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "rule_name": s.rule_name,
        "status": s.status,
        "traffic_split": s.traffic_split,
        "started_at": s.started_at,
        "ended_at": s.ended_at,
        "winner": s.winner,
        "notes": s.notes,
        "variant_a": _variant_dict(s.variant_a),
        "variant_b": _variant_dict(s.variant_b),
        "sample_size_sufficient": s.sample_size_sufficient,
        "leading_variant": s.leading_variant,
        "lead_reason": s.lead_reason,
        "precision_delta": s.precision_delta,
        "hit_rate_delta": s.hit_rate_delta,
        "warnings": s.warnings,
    }
