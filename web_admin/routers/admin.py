"""Admin-only endpoints for process-wide settings and LLM controls."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.llm_telemetry import LLMTelemetry
from ..services.runtime_settings import build_runtime_settings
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


# ---------------------------------------------------------------------------
# LLM config + telemetry
# ---------------------------------------------------------------------------


_LLM_CONFIG_KEYS = (
    "RELEVANCE_THRESHOLD",
    "WATCH_LLM_BATCH_SIZE",
    "INTEREST_PROMPT",
)


class LLMConfigResponse(BaseModel):
    backend: str
    model: str
    temperature: float
    timeout_seconds: float
    relevance_threshold: float
    batch_size: int
    interest_prompt: str
    judge_strategy: str = "keyword_then_llm"
    api_key: str = ""
    base_url: Optional[str] = None


class LLMConfigUpdate(BaseModel):
    backend: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    timeout_seconds: Optional[float] = None
    relevance_threshold: Optional[float] = None
    batch_size: Optional[int] = None
    interest_prompt: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None


def _get_telemetry(request: Request) -> LLMTelemetry:
    telemetry: Optional[LLMTelemetry] = getattr(request.app.state, "llm_telemetry", None)
    if telemetry is None:
        raise HTTPException(status_code=503, detail="LLM telemetry not initialized")
    return telemetry


def _resolve_llm_config(service: SettingsService) -> LLMConfigResponse:
    settings = build_runtime_settings(service)
    ai = settings.ai_reply
    api_key = ai.ai_api_key or ai.google_api_key
    base_url = ai.ai_base_url or ai.google_ai_endpoint
    return LLMConfigResponse(
        backend=ai.ai_backend,
        model=ai.ai_model_name,
        temperature=float(ai.ai_temperature),
        timeout_seconds=float(ai.ai_timeout_seconds),
        relevance_threshold=float(service.get("RELEVANCE_THRESHOLD")),
        batch_size=int(service.get("WATCH_LLM_BATCH_SIZE")),
        interest_prompt=str(service.get("INTEREST_PROMPT")),
        api_key=mask_value(api_key),
        base_url=str(base_url or "") or None,
    )


def _active_backend_name() -> str:
    try:
        from ai_comment_core.settings import get_settings

        cfg = get_settings()
        return (cfg.ai_reply.ai_backend or "").strip() or "gemini_native"
    except Exception:  # noqa: BLE001
        return "unknown"


def _active_model_name() -> str:
    try:
        from ai_comment_core.settings import get_settings

        cfg = get_settings()
        return (cfg.ai_reply.ai_model_name or "").strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


@router.get("/llm-config", response_model=LLMConfigResponse)
def get_llm_config(request: Request, user: User = Depends(_admin_dep)) -> LLMConfigResponse:
    return _resolve_llm_config(_get_service(request))


@router.put("/llm-config", response_model=LLMConfigResponse)
def update_llm_config(
    body: LLMConfigUpdate,
    request: Request,
    user: User = Depends(_admin_dep),
) -> LLMConfigResponse:
    service = _get_service(request)
    try:
        if body.backend is not None:
            backend = body.backend.strip().lower()
            if backend not in {"gemini_native", "openai_compatible"}:
                raise SettingsError("backend must be gemini_native or openai_compatible")
            service.set("AI_BACKEND", backend, user=user.username)
        if body.model is not None:
            service.set("AI_MODEL_NAME", body.model, user=user.username)
        if body.temperature is not None:
            if not 0.0 <= float(body.temperature) <= 2.0:
                raise SettingsError("temperature must be between 0.0 and 2.0")
            service.set("AI_TEMPERATURE", body.temperature, user=user.username)
        if body.timeout_seconds is not None:
            if float(body.timeout_seconds) <= 0:
                raise SettingsError("timeout_seconds must be positive")
            service.set("AI_TIMEOUT_SECONDS", body.timeout_seconds, user=user.username)
        if body.relevance_threshold is not None:
            if not 0.0 <= float(body.relevance_threshold) <= 1.0:
                raise SettingsError("relevance_threshold must be between 0.0 and 1.0")
            service.set("RELEVANCE_THRESHOLD", body.relevance_threshold, user=user.username)
        if body.batch_size is not None:
            if int(body.batch_size) <= 0:
                raise SettingsError("batch_size must be positive")
            service.set("WATCH_LLM_BATCH_SIZE", body.batch_size, user=user.username)
        if body.interest_prompt is not None:
            service.set("INTEREST_PROMPT", body.interest_prompt, user=user.username)
        if body.api_key is not None:
            service.set("AI_API_KEY", body.api_key, user=user.username)
        if body.base_url is not None:
            service.set("AI_BASE_URL", body.base_url, user=user.username)
    except SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _resolve_llm_config(service)


class LLMMetricsBucket(BaseModel):
    bucket: str
    calls: int
    success_count: int
    fail_count: int
    total_tokens: int
    avg_latency_ms: float
    judge_count: int


class LLMMetricsResponse(BaseModel):
    granularity: str
    buckets: list[LLMMetricsBucket]


class LLMRecentEntry(BaseModel):
    id: int
    timestamp: str
    backend: str
    model: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[int] = None
    success: bool
    error_kind: Optional[str] = None
    judge_count: int
    batch_size: int


class LLMRecentResponse(BaseModel):
    entries: list[LLMRecentEntry]


@router.get("/llm-metrics", response_model=LLMMetricsResponse)
def get_llm_metrics(
    request: Request,
    granularity: str = "hour",
    since: Optional[str] = None,
    until: Optional[str] = None,
    user: User = Depends(_read_dep),
) -> LLMMetricsResponse:
    telemetry = _get_telemetry(request)
    try:
        buckets = telemetry.aggregate(granularity=granularity, since=since, until=until)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return LLMMetricsResponse(
        granularity=granularity,
        buckets=[LLMMetricsBucket(**b.__dict__) for b in buckets],
    )


@router.get("/llm-recent", response_model=LLMRecentResponse)
def get_llm_recent(
    request: Request,
    limit: int = 50,
    user: User = Depends(_read_dep),
) -> LLMRecentResponse:
    telemetry = _get_telemetry(request)
    entries = telemetry.list_recent(limit=limit)
    return LLMRecentResponse(
        entries=[LLMRecentEntry(**e.__dict__) for e in entries],
    )


