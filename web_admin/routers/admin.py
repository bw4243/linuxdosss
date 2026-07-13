"""Admin-only endpoints (settings, llm-config, notifier, audit log, ...).

This router groups admin-level operations that affect process-wide
behaviour rather than individual rules / hits. RBAC is uniformly
``require_role(Role.admin)`` — operators read the watch surface,
admins tune the runtime.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.audit_log import AuditLog, AuditLogQueue
from ..services.backup import BackupService
from ..services.llm_telemetry import LLMTelemetry
from ..services.notifier_service import NotifierService
from ..services.push_log import PushLog
from ..services.retention import RetentionService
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
logger = logging.getLogger(__name__)

_admin_dep = require_role(Role.admin)
_read_dep = require_role(Role.viewer, Role.operator, Role.admin)


# ---------------------------------------------------------------------------
# Schemas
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


class PromptPreviewRequest(BaseModel):
    system_prompt: Optional[str] = None
    user_prompt_template: Optional[str] = None


class PromptPreviewResponse(BaseModel):
    system_prompt: str
    user_prompt: str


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


@router.post("/prompt-preview", response_model=PromptPreviewResponse)
def preview_prompt(
    body: PromptPreviewRequest,
    request: Request,
    user: User = Depends(_admin_dep),
) -> PromptPreviewResponse:
    from content_watch.semantic import DEFAULT_SYSTEM_PROMPT, DEFAULT_USER_PROMPT_TEMPLATE

    system_prompt = body.system_prompt or DEFAULT_SYSTEM_PROMPT
    user_prompt_template = body.user_prompt_template or DEFAULT_USER_PROMPT_TEMPLATE
    sample_items_text = (
        "[帖子] topic_id: 123\n"
        "标题: 示例帖子标题\n"
        "命中关键词: GPU, coupon\n"
        "规则分数: 4.50\n"
        "命中规则: gpu_keyword\n"
        "正文: 这是一个示例帖子正文内容...\n"
        "回复样本:\n  - user1: 示例回复内容"
    )
    try:
        user_prompt = user_prompt_template.format(count=1, items_text=sample_items_text)
    except (KeyError, IndexError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Template render error: {exc}") from exc
    return PromptPreviewResponse(system_prompt=system_prompt, user_prompt=user_prompt)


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
            if backend not in {"gemini_native", "openai_compatible", "anthropic_compatible"}:
                raise SettingsError(
                    "backend must be gemini_native, openai_compatible, or anthropic_compatible"
                )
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
    budget_remaining: Optional[int] = None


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
    # Budget remaining
    budget_remaining: Optional[int] = None
    try:
        service = _get_service(request)
        daily_budget = int(service.get("WATCH_LLM_DAILY_TOKEN_BUDGET"))
        budget_remaining = telemetry.budget_remaining(daily_budget)
    except Exception:  # noqa: BLE001
        pass
    return LLMMetricsResponse(
        granularity=granularity,
        buckets=[LLMMetricsBucket(**b.__dict__) for b in buckets],
        budget_remaining=budget_remaining,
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


# ---------------------------------------------------------------------------
# Notifier config + test (#6)
# ---------------------------------------------------------------------------


def _get_notifier_service(request: Request) -> NotifierService:
    svc = getattr(request.app.state, "notifier_service", None)
    if svc is None:
        raise HTTPException(status_code=503, detail="Notifier service not initialized")
    return svc


def _get_push_log(request: Request) -> PushLog:
    log = getattr(request.app.state, "push_log", None)
    if log is None:
        raise HTTPException(status_code=503, detail="Push log not initialized")
    return log


class ChannelStatusItem(BaseModel):
    name: str
    enabled: bool
    available: bool
    config_summary: dict


class NotifierStatusResponse(BaseModel):
    channels: list[ChannelStatusItem]


class NotifierConfigUpdate(BaseModel):
    url: Optional[str] = None
    webhook_url: Optional[str] = None
    corp_id: Optional[str] = None
    corp_secret: Optional[str] = None
    agent_id: Optional[int] = None
    to_user: Optional[str] = None
    to_party: Optional[str] = None
    to_tag: Optional[str] = None
    message_type: Optional[str] = None
    enabled: Optional[bool] = None
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    use_tls: Optional[bool] = None
    use_ssl: Optional[bool] = None
    from_address: Optional[str] = None
    from_name: Optional[str] = None


class TestPushResponse(BaseModel):
    delivered: bool
    attempts: int
    error: Optional[str] = None


class PushLogEntry(BaseModel):
    id: int
    timestamp: str
    hit_id: Optional[int] = None
    channel: str
    status: str
    attempts: int
    error: Optional[str] = None
    payload_title: Optional[str] = None
    request_id: Optional[str] = None


class PushLogResponse(BaseModel):
    entries: list[PushLogEntry]


@router.get("/notifier", response_model=NotifierStatusResponse)
def get_notifier_status(
    request: Request,
    user: User = Depends(_admin_dep),
) -> NotifierStatusResponse:
    svc = _get_notifier_service(request)
    return NotifierStatusResponse(
        channels=[ChannelStatusItem(**c.__dict__) for c in svc.status()],
    )


@router.put("/notifier/{channel}", response_model=NotifierStatusResponse)
def update_notifier_config(
    channel: str,
    body: NotifierConfigUpdate,
    request: Request,
    user: User = Depends(_admin_dep),
) -> NotifierStatusResponse:
    service = _get_service(request)
    try:
        _write_notifier_channel(service, channel, body, user.username)
    except SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return get_notifier_status(request, user)


@router.post("/notifier/{channel}/enable", response_model=NotifierStatusResponse)
def enable_notifier_channel(
    channel: str,
    request: Request,
    user: User = Depends(_admin_dep),
) -> NotifierStatusResponse:
    service = _get_service(request)
    if channel == "email":
        service.set("EMAIL_ENABLED", True, user=user.username)
    elif channel in {"webhook", "wecom_app"}:
        service.set("NOTIFY_CHANNEL", channel, user=user.username)
    else:
        raise HTTPException(status_code=404, detail=f"unknown channel: {channel}")
    return get_notifier_status(request, user)


@router.post("/notifier/{channel}/disable", response_model=NotifierStatusResponse)
def disable_notifier_channel(
    channel: str,
    request: Request,
    user: User = Depends(_admin_dep),
) -> NotifierStatusResponse:
    service = _get_service(request)
    if channel == "email":
        service.set("EMAIL_ENABLED", False, user=user.username)
    elif channel == "webhook":
        service.set("WECHAT_WEBHOOK", "", user=user.username)
    elif channel == "wecom_app":
        if service.get("NOTIFY_CHANNEL") == "wecom_app":
            service.set("NOTIFY_CHANNEL", "webhook", user=user.username)
    else:
        raise HTTPException(status_code=404, detail=f"unknown channel: {channel}")
    return get_notifier_status(request, user)


def _write_notifier_channel(
    service: SettingsService,
    channel: str,
    body: NotifierConfigUpdate,
    username: str,
) -> None:
    if channel == "webhook":
        url = body.webhook_url if body.webhook_url is not None else body.url
        if url is not None:
            service.set("WECHAT_WEBHOOK", url, user=username)
        if body.message_type is not None:
            _set_message_type(service, body.message_type, username)
        if body.enabled is True:
            service.set("NOTIFY_CHANNEL", "webhook", user=username)
        if body.enabled is False:
            service.set("WECHAT_WEBHOOK", "", user=username)
        return
    if channel == "wecom_app":
        mapping = {
            "corp_id": "WECOM_CORP_ID",
            "corp_secret": "WECOM_CORP_SECRET",
            "agent_id": "WECOM_AGENT_ID",
            "to_user": "WECOM_TO_USER",
            "to_party": "WECOM_TO_PARTY",
            "to_tag": "WECOM_TO_TAG",
        }
        for attr, key in mapping.items():
            value = getattr(body, attr)
            if value is not None:
                service.set(key, value, user=username)
        if body.message_type is not None:
            _set_message_type(service, body.message_type, username)
        if body.enabled is True:
            service.set("NOTIFY_CHANNEL", "wecom_app", user=username)
        if body.enabled is False and service.get("NOTIFY_CHANNEL") == "wecom_app":
            service.set("NOTIFY_CHANNEL", "webhook", user=username)
        return
    if channel == "email":
        mapping = {
            "enabled": "EMAIL_ENABLED",
            "host": "SMTP_HOST",
            "port": "SMTP_PORT",
            "username": "SMTP_USERNAME",
            "password": "SMTP_PASSWORD",
            "use_tls": "SMTP_USE_TLS",
            "use_ssl": "SMTP_USE_SSL",
            "from_address": "EMAIL_FROM_ADDRESS",
            "from_name": "EMAIL_FROM_NAME",
        }
        for attr, key in mapping.items():
            value = getattr(body, attr)
            if value is not None:
                service.set(key, value, user=username)
        return
    raise HTTPException(status_code=404, detail=f"unknown channel: {channel}")


def _set_message_type(service: SettingsService, value: str, username: str) -> None:
    normalized = value.strip().lower()
    if normalized not in {"markdown", "text"}:
        raise HTTPException(status_code=422, detail="message_type must be markdown or text")
    service.set("WECOM_MESSAGE_TYPE", normalized, user=username)


@router.post("/notifier/{channel}/test", response_model=TestPushResponse)
def test_notifier(
    channel: str,
    request: Request,
    user: User = Depends(_admin_dep),
) -> TestPushResponse:
    svc = _get_notifier_service(request)
    if channel not in ("webhook", "wecom_app", "email"):
        raise HTTPException(status_code=404, detail=f"unknown channel: {channel}")
    try:
        result = svc.test_push(channel, user=user.username)
    except Exception as exc:  # noqa: BLE001 - surface as 500 detail
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if not result.outcomes:
        return TestPushResponse(delivered=False, attempts=0, error="no outcome")
    outcome = result.outcomes[0]
    return TestPushResponse(
        delivered=outcome.delivered, attempts=outcome.attempts, error=outcome.error,
    )


@router.get("/push-log", response_model=PushLogResponse)
def get_push_log(
    request: Request,
    channel: Optional[str] = None,
    since: Optional[str] = None,
    limit: int = 50,
    user: User = Depends(_read_dep),
) -> PushLogResponse:
    log = _get_push_log(request)
    rows = log.list_recent(channel=channel, since=since, limit=limit)
    return PushLogResponse(
        entries=[PushLogEntry(**r.__dict__) for r in rows],
    )


# ---------------------------------------------------------------------------
# Audit log (#5)
# ---------------------------------------------------------------------------


def _get_audit_log(request: Request) -> AuditLog | AuditLogQueue:
    log = getattr(request.app.state, "audit_log", None)
    if log is None:
        raise HTTPException(status_code=503, detail="Audit log not initialized")
    return log


class AuditEntry(BaseModel):
    id: int
    timestamp: str
    user: Optional[str] = None
    role: Optional[str] = None
    method: str
    path: str
    target_kind: Optional[str] = None
    target_id: Optional[str] = None
    action: Optional[str] = None
    before: Optional[str] = None
    after: Optional[str] = None
    status_code: int
    payload: Optional[str] = None
    request_id: Optional[str] = None


class AuditLogResponse(BaseModel):
    entries: list[AuditEntry]
    total: int
    limit: int
    offset: int


@router.get("/audit-log", response_model=AuditLogResponse)
def get_audit_log(
    request: Request,
    user_filter: Optional[str] = Query(None, alias="user"),
    legacy_user_filter: Optional[str] = Query(None, alias="user_filter"),
    target_kind: Optional[str] = None,
    action: Optional[str] = None,
    since: Optional[str] = None,
    until: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(_admin_dep),
) -> AuditLogResponse:
    log = _get_audit_log(request)
    filter_user = user_filter or legacy_user_filter
    safe_limit = max(1, min(int(limit), 500))
    safe_offset = max(0, int(offset))
    rows = log.query(
        user=filter_user,
        target_kind=target_kind,
        action=action,
        since=since,
        until=until,
        limit=safe_limit,
        offset=safe_offset,
    )
    total = log.count(
        user=filter_user,
        target_kind=target_kind,
        action=action,
        since=since,
        until=until,
    )
    return AuditLogResponse(
        entries=[AuditEntry(**r.__dict__) for r in rows],
        total=total,
        limit=safe_limit,
        offset=safe_offset,
    )


# ---------------------------------------------------------------------------
# Retention & Backup (#7)
# ---------------------------------------------------------------------------


@router.post("/retention/run")
def run_retention(request: Request, user: User = Depends(_admin_dep)):
    service = _get_service(request)
    svc = RetentionService(db_path=request.app.state.config.db_path)
    result = svc.run(
        runs_days=int(service.get("WATCH_RETENTION_DAYS_RUNS")),
        hits_days=int(service.get("WATCH_RETENTION_DAYS_HITS")),
        audit_days=int(service.get("WATCH_RETENTION_DAYS_AUDIT")),
        cache_days=int(service.get("WATCH_RETENTION_DAYS_LLM_CACHE")),
    )
    return result


@router.post("/backup")
def create_backup(request: Request, user: User = Depends(_admin_dep)):
    service = _get_service(request)
    backup_dir = str(service.get("WEB_ADMIN_BACKUP_DIR"))
    svc = BackupService(db_path=request.app.state.config.db_path, backup_dir=backup_dir)
    return svc.create_backup()


@router.get("/backups")
def list_backups(request: Request, user: User = Depends(_admin_dep)):
    service = _get_service(request)
    backup_dir = str(service.get("WEB_ADMIN_BACKUP_DIR"))
    svc = BackupService(db_path=request.app.state.config.db_path, backup_dir=backup_dir)
    return svc.list_backups()


# ---------------------------------------------------------------------------
# User management (#user-mgmt)
# ---------------------------------------------------------------------------

from ..auth.service import list_users, create_user, update_role, update_password, deactivate_user
from ..auth.passwords import verify_password


class UserResponse(BaseModel):
    username: str
    role: str
    created_at: str
    is_active: bool


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str


class UpdateRoleRequest(BaseModel):
    role: str


class UpdatePasswordRequest(BaseModel):
    password: str


def _check_password_strength(password: str, request: Request) -> None:
    config = request.app.state.config
    if not config.dev_mode and len(password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")


@router.get("/users", response_model=list[UserResponse])
def admin_list_users(request: Request, user: User = Depends(_admin_dep)) -> list[UserResponse]:
    config = request.app.state.config
    users = list_users(config.db_path)
    return [UserResponse(username=u.username, role=u.role.value, created_at=u.created_at, is_active=u.is_active) for u in users]


@router.post("/users", response_model=UserResponse, status_code=201)
def admin_create_user(body: CreateUserRequest, request: Request, user: User = Depends(_admin_dep)) -> UserResponse:
    _check_password_strength(body.password, request)
    config = request.app.state.config
    from ..auth.service import get_user_by_username
    if get_user_by_username(config.db_path, body.username):
        raise HTTPException(status_code=409, detail="User already exists")
    try:
        role = Role(body.role)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid role: {body.role}")
    new_user = create_user(config.db_path, body.username, body.password, role)
    return UserResponse(username=new_user.username, role=new_user.role.value, created_at=new_user.created_at, is_active=new_user.is_active)


@router.put("/users/{username}/role", response_model=UserResponse)
def admin_update_role(username: str, body: UpdateRoleRequest, request: Request, user: User = Depends(_admin_dep)) -> UserResponse:
    try:
        role = Role(body.role)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid role: {body.role}")
    config = request.app.state.config
    if not update_role(config.db_path, username, role):
        raise HTTPException(status_code=404, detail="User not found")
    from ..auth.service import get_user_by_username
    u = get_user_by_username(config.db_path, username)
    return UserResponse(username=u.username, role=u.role.value, created_at=u.created_at, is_active=u.is_active)


@router.put("/users/{username}/password")
def admin_update_password(username: str, body: UpdatePasswordRequest, request: Request, user: User = Depends(_admin_dep)):
    _check_password_strength(body.password, request)
    config = request.app.state.config
    if not update_password(config.db_path, username, body.password):
        raise HTTPException(status_code=404, detail="User not found")
    return {"detail": "Password updated"}


@router.delete("/users/{username}")
def admin_deactivate_user(username: str, request: Request, user: User = Depends(_admin_dep)):
    if user.username == username:
        raise HTTPException(status_code=409, detail="Cannot deactivate yourself")
    config = request.app.state.config
    if not deactivate_user(config.db_path, username):
        raise HTTPException(status_code=404, detail="User not found")
    return {"detail": "User deactivated"}


# ---------------------------------------------------------------------------
# Dashboard (#dashboard)
# ---------------------------------------------------------------------------


@router.get("/dashboard")
def get_dashboard(request: Request, user: User = Depends(_read_dep)):
    from ..services.dashboard import get_dashboard as _get_dashboard

    assembly = getattr(request.app.state, "watch_assembly", None)
    if assembly is None:
        raise HTTPException(status_code=503, detail="Watch runtime not initialized")
    telemetry = getattr(request.app.state, "llm_telemetry", None)
    settings_service = getattr(request.app.state, "settings", None)
    return _get_dashboard(
        db_path=request.app.state.config.db_path,
        assembly=assembly,
        telemetry=telemetry,
        settings_service=settings_service,
    )


__all__ = ["router"]


# ---------------------------------------------------------------------------
# Admin session management (#sessions)
# ---------------------------------------------------------------------------

from ..auth.sessions import SessionStore
from ..auth import session_metrics as _session_metrics
from ..auth.service import increment_token_version as _increment_tv


class AdminSessionResponse(BaseModel):
    id: str
    device_label: Optional[str] = None
    created_at: str
    last_used_at: str
    expires_at: str


@router.get("/users/{username}/sessions", response_model=list[AdminSessionResponse])
def admin_list_user_sessions(username: str, request: Request, user: User = Depends(_admin_dep)):
    config = request.app.state.config
    from ..auth.service import get_user_by_username
    target = get_user_by_username(config.db_path, username)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    store = SessionStore(config.db_path)
    sessions = store.list_by_user(target.id, active_only=True)
    return [
        AdminSessionResponse(
            id=s.id, device_label=s.device_label,
            created_at=s.created_at, last_used_at=s.last_used_at, expires_at=s.expires_at,
        )
        for s in sessions
    ]


@router.post("/users/{username}/revoke-sessions")
def admin_revoke_user_sessions(username: str, request: Request, user: User = Depends(_admin_dep)):
    config = request.app.state.config
    from ..auth.service import get_user_by_username
    target = get_user_by_username(config.db_path, username)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    store = SessionStore(config.db_path)
    store.revoke_all_user(target.id)
    _increment_tv(config.db_path, username)
    _session_metrics.inc_sessions_revoked("admin_force")
    return {"detail": f"All sessions revoked for {username}"}
