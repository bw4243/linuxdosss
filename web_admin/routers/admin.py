"""Admin-only endpoints for process-wide settings."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.settings import (
    REGISTRY,
    SettingsError,
    SettingsKeyError,
    SettingsService,
    SettingValue,
    mask_value,
)

router = APIRouter(prefix="/admin", tags=["admin"])

_admin_dep = require_role(Role.admin)
_read_dep = require_role(Role.viewer, Role.operator, Role.admin)


# ---------------------------------------------------------------------------


class SettingItem(BaseModel):
    key: str
    value: Any
    value_type: str
    source: str
    description: str = ""
    sensitive: bool = False


class SettingsListResponse(BaseModel):
    items: list[SettingItem]


class SettingUpdateRequest(BaseModel):
    value: Any


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_service(request: Request) -> SettingsService:
    service: Optional[SettingsService] = getattr(request.app.state, "settings", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Settings service not initialized")
    return service


def _to_item(resolved: SettingValue) -> SettingItem:
    descriptor = REGISTRY[resolved.key]
    value: Any = resolved.value
    if resolved.sensitive:
        value = mask_value(resolved.value)
    return SettingItem(
        key=resolved.key,
        value=value,
        value_type=resolved.value_type,
        source=resolved.source,
        description=descriptor.description,
        sensitive=resolved.sensitive,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/settings", response_model=SettingsListResponse)
def list_settings(request: Request, user: User = Depends(_admin_dep)) -> SettingsListResponse:
    service = _get_service(request)
    return SettingsListResponse(items=[_to_item(r) for r in service.list_resolved()])


@router.get("/settings/{key}", response_model=SettingItem)
def get_setting(
    key: str,
    request: Request,
    user: User = Depends(_admin_dep),
) -> SettingItem:
    service = _get_service(request)
    try:
        resolved = service.get_resolved(key)
    except SettingsKeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_item(resolved)


@router.put("/settings/{key}", response_model=SettingItem)
def update_setting(
    key: str,
    body: SettingUpdateRequest,
    request: Request,
    user: User = Depends(_admin_dep),
) -> SettingItem:
    service = _get_service(request)
    try:
        resolved = service.set(key, body.value, user=user.username)
    except SettingsKeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _to_item(resolved)


@router.delete("/settings/{key}", response_model=SettingItem)
def reset_setting(
    key: str,
    request: Request,
    user: User = Depends(_admin_dep),
) -> SettingItem:
    service = _get_service(request)
    try:
        resolved = service.reset(key, user=user.username)
    except SettingsKeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_item(resolved)


