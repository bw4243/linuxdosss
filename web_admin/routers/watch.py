"""Watch management API endpoints."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from content_watch.author_allowlist import display_rule_name

from ..auth.dependencies import get_current_user, require_role
from ..auth.models import Role, User

router = APIRouter(prefix="/watch", tags=["watch"])
logger = logging.getLogger(__name__)

# --- Pydantic schemas ---


class RuleCreate(BaseModel):
    name: str
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    regex_patterns: list[str] = Field(default_factory=list)
    author_blacklist: list[str] = Field(default_factory=list)
    threshold: float = 1.0
    weight: float = 1.0
    matching_mode: str = "keyword"
    llm_prompt: Optional[str] = None
    llm_must_match_keywords: bool = False


class RuleUpdate(BaseModel):
    enabled: Optional[bool] = None
    source_expr: Optional[str] = None
    include_keywords: Optional[list[str]] = None
    exclude_keywords: Optional[list[str]] = None
    regex_patterns: Optional[list[str]] = None
    author_blacklist: Optional[list[str]] = None
    threshold: Optional[float] = None
    weight: Optional[float] = None
    matching_mode: Optional[str] = None
    llm_prompt: Optional[str] = None
    llm_must_match_keywords: Optional[bool] = None


class RulePatch(RuleUpdate):
    """PATCH body: same as RuleUpdate but accepts an optional ``new_name``.

    When ``new_name`` is provided and differs from the path ``name``,
    the rule is renamed by deleting the old row and upserting the
    merged rule under the new name. RBAC stays at ``operator+`` to
    keep parity with PUT (rename is "edit", not "delete").
    """

    new_name: Optional[str] = None


class RuleResponse(BaseModel):
    name: str
    enabled: bool
    source_expr: str
    include_keywords: list[str]
    exclude_keywords: list[str]
    regex_patterns: list[str]
    author_blacklist: list[str]
    threshold: float
    weight: float
    matching_mode: str = "keyword"
    llm_prompt: Optional[str] = None
    llm_must_match_keywords: bool = False


class AuthorAllowlistResolveRequest(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = Field(default=None, ge=1)


class AuthorAllowlistCreate(AuthorAllowlistResolveRequest):
    enabled: bool = True
    note: str = ""


class AuthorAllowlistUpdate(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = Field(default=None, ge=1)
    enabled: Optional[bool] = None
    note: Optional[str] = None


class AuthorAllowlistResponse(BaseModel):
    id: int
    username: str
    username_normalized: str
    user_id: int
    enabled: bool
    note: str = ""
    created_at: str
    updated_at: str
    last_verified_at: str


class AuthorAllowlistResolveResponse(BaseModel):
    username: str
    user_id: int
    verified_at: str


class ScheduleResponse(BaseModel):
    scan_interval_minutes: int
    batch_push_interval_minutes: int
    restart_status: Optional[str] = None


class ScheduleUpdate(BaseModel):
    scan_interval_minutes: Optional[int] = None
    batch_push_interval_minutes: Optional[int] = None


class HealthResponse(BaseModel):
    overall_status: str = "unknown"
    sources: dict = Field(default_factory=dict)
    cookie: dict = Field(default_factory=dict)
    notifiers: dict = Field(default_factory=dict)
    scheduler: dict = Field(default_factory=dict)


class WatchStatusResponse(BaseModel):
    running: bool
    current_source: Optional[str] = None
    hits_total: int = 0
    pending_count: int = 0
    last_scan_at: Optional[str] = None
    last_error: Optional[str] = None
    health: HealthResponse = Field(default_factory=HealthResponse)


class ReloadResponse(BaseModel):
    status: str
    detail: str


class SourcesResponse(BaseModel):
    schema_version: int = 2
    raw: str
    normalized: list[str]
    sources: list["SourceResponse"] = Field(default_factory=list)


class SourcesUpdate(BaseModel):
    raw: Optional[str] = None
    sources: Optional[list["SourceConfigUpdate"]] = None


class SourceConfigUpdate(BaseModel):
    raw: str
    enabled: bool = True
    interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)


class SourcePatch(BaseModel):
    enabled: Optional[bool] = None
    interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)


class SourceResponse(BaseModel):
    raw: str
    key: str
    type: str
    value: Optional[str] = None
    enabled: bool
    interval_minutes: Optional[int] = None
    last_run_at: Optional[str] = None
    last_error: Optional[str] = None
    last_error_category: Optional[str] = None
    last_success_at: Optional[str] = None
    last_failure_at: Optional[str] = None
    health_status: str
    consecutive_failures: int = 0
    retry_after: Optional[str] = None


class HitResponse(BaseModel):
    id: int
    rule_name: str
    topic_id: int
    source_key: str
    title: str
    first_seen_at: str
    last_seen_at: str
    status: str
    score: float
    judge_status: Optional[str] = None


class PaginatedHitsResponse(BaseModel):
    items: list[HitResponse]
    total: int
    offset: int
    limit: int


class EvalObservationResponse(BaseModel):
    id: int
    created_at: str
    source_key: str
    topic_id: int
    url: str
    title: str
    excerpt: str = ""
    stage: str
    disposition: str
    rule_name: Optional[str] = None
    rule_hash: Optional[str] = None
    first_pass_score: Optional[float] = None
    second_pass_score: Optional[float] = None
    matched_rules: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    semantic_status: Optional[str] = None
    semantic_confidence: Optional[float] = None
    semantic_reason: Optional[str] = None


class PaginatedEvalObservationsResponse(BaseModel):
    items: list[EvalObservationResponse]
    offset: int
    limit: int


class EvalFeedbackRequest(BaseModel):
    label: str
    note: Optional[str] = None


class EvalFeedbackResponse(BaseModel):
    observation_id: int
    user: str
    label: str
    note: Optional[str] = None
    created_at: str


class RunResponse(BaseModel):
    run_at: str
    source_key: str
    collector: str
    fetched_count: int
    hit_count: int
    notify_count: int
    error: Optional[str] = None


class DryRunRunResponse(BaseModel):
    source_key: str
    collector: str
    fetched_count: int
    hit_count: int
    notify_count: int = 0
    error: Optional[str] = None


class DryRunScanResponse(BaseModel):
    dry_run: bool = True
    runs: list[DryRunRunResponse] = Field(default_factory=list)
    hit_count: int = 0
    notify_count: int = 0
    eval_observation_count: int = 0


class RuleSummaryResponse(BaseModel):
    name: str
    enabled: bool
    hit_count: int
    last_hit_at: Optional[str] = None


class LogEntry(BaseModel):
    timestamp: str
    level: str
    message: str


class ImportRequest(BaseModel):
    rules: list[dict]


class ExportResponse(BaseModel):
    version: int
    rules: list[dict]


# --- Batch / template schemas ---


class BulkRulesRequest(BaseModel):
    rules: list[dict]


class BulkDeleteRequest(BaseModel):
    names: list[str]


class ToggleItem(BaseModel):
    name: str
    enabled: bool


class BulkToggleRequest(BaseModel):
    rules: list[ToggleItem]


class TemplateApplyRequest(BaseModel):
    name: str
    overrides: dict = Field(default_factory=dict)


class RulePreviewRequest(BaseModel):
    topic_id: int
    rule: Optional[dict] = None
    llm_prompt: Optional[str] = None


class CDKeySettingsResponse(BaseModel):
    enabled: bool
    sources: str
    scan_interval_minutes: int
    mode: str
    claim_delay_seconds_min: int
    claim_delay_seconds_max: int
    claim_failure_cooldown_minutes: int
    daily_claim_limit: int
    dedup_cooldown_hours: int
    risk_acknowledged: bool
    configured_interval_minutes: int
    global_scan_interval_minutes: int
    effective_min_interval_minutes: int
    bounded_by_global_scan: bool
    cadence_note: str


class CDKeySettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    sources: Optional[str] = None
    scan_interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    mode: Optional[str] = None
    claim_delay_seconds_min: Optional[int] = Field(default=None, ge=0)
    claim_delay_seconds_max: Optional[int] = Field(default=None, ge=0)
    claim_failure_cooldown_minutes: Optional[int] = Field(default=None, ge=0)
    daily_claim_limit: Optional[int] = Field(default=None, ge=0)
    dedup_cooldown_hours: Optional[int] = Field(default=None, ge=0)
    risk_acknowledged: Optional[bool] = None


class CDKeyDetectionResponse(BaseModel):
    id: int
    receive_uuid: str
    receive_url: str
    topic_id: int
    topic_url: str
    topic_title: str
    source_key: str
    found_in: str
    first_seen_at: str
    last_seen_at: str
    push_status: str
    pushed_at: Optional[str] = None
    claim_status: str
    claim_attempted_at: Optional[str] = None
    claim_result_summary: Optional[str] = None
    error: Optional[str] = None


class PaginatedCDKeyHistoryResponse(BaseModel):
    items: list[CDKeyDetectionResponse]
    offset: int
    limit: int


class CDKeyRunResponse(BaseModel):
    run_at: str
    task_key: str
    source_key: str
    collector: str
    fetched_count: int
    candidate_count: int
    detected_count: int
    pushed_count: int
    claimed_count: int
    error: Optional[str] = None


class CDKeyClaimEventResponse(BaseModel):
    id: int
    event_at: str
    detection_id: Optional[int] = None
    event_type: str
    source: str
    status: Optional[str] = None
    summary: Optional[str] = None
    receive_uuid: Optional[str] = None
    receive_url: Optional[str] = None
    topic_title: Optional[str] = None
    topic_url: Optional[str] = None


class CDKeyGateSummaryResponse(BaseModel):
    decision: str
    has_live_har: bool
    auto_claim_default_enabled: bool


class CDKeyHealthResponse(BaseModel):
    severity: str = "ok"
    warnings: list[str] = Field(default_factory=list)


class CDKeySummaryResponse(BaseModel):
    manual_claim_queue_count: int
    manual_claim_ready: bool = False
    manual_claim_blockers: list[str] = Field(default_factory=list)
    detections_total: int = 0
    push_failed_count: int = 0
    claim_failed_count: int = 0
    risk_blocked_count: int = 0
    latest_scan_error: Optional[str] = None
    latest_claim_event: Optional[CDKeyClaimEventResponse] = None
    gate: CDKeyGateSummaryResponse
    health: CDKeyHealthResponse = Field(default_factory=CDKeyHealthResponse)


class CDKeyClaimActionResponse(BaseModel):
    id: int
    status: str
    detail: str


class OperatorEventResponse(BaseModel):
    id: str
    at: str
    kind: str
    source_key: Optional[str] = None
    status: str
    title: str
    detail: str
    target_type: str
    target_id: Optional[int | str] = None
    url: Optional[str] = None


class OperatorEventsResponse(BaseModel):
    items: list[OperatorEventResponse]


class KeywordFeedbackHitResponse(BaseModel):
    id: int
    rule_name: str
    topic_id: int
    source_key: str
    title: str
    last_seen_at: str
    judge_status: Optional[str] = None


class KeywordFalseNegativeCandidateResponse(BaseModel):
    id: int
    created_at: str
    source_key: str
    topic_id: int
    title: str
    stage: str
    disposition: str
    rule_name: Optional[str] = None
    semantic_status: Optional[str] = None


class KeywordFeedbackSummaryResponse(BaseModel):
    good: int
    bad: int
    unreviewed: int
    unreviewed_hits: list[KeywordFeedbackHitResponse]
    false_negative_candidates: list[KeywordFalseNegativeCandidateResponse] = Field(
        default_factory=list
    )


# --- Helpers ---


def _get_assembly(request: Request):
    assembly = getattr(request.app.state, "watch_assembly", None)
    if assembly is None:
        raise HTTPException(status_code=503, detail="Watch runtime not initialized")
    return assembly


def _rule_to_response(rule) -> RuleResponse:
    return RuleResponse(
        name=rule.name,
        enabled=rule.enabled,
        source_expr=rule.source_expr,
        include_keywords=list(rule.include_keywords),
        exclude_keywords=list(rule.exclude_keywords),
        regex_patterns=list(rule.regex_patterns),
        author_blacklist=list(rule.author_blacklist),
        threshold=rule.threshold,
        weight=rule.weight,
        matching_mode=rule.matching_mode,
        llm_prompt=rule.llm_prompt,
        llm_must_match_keywords=rule.llm_must_match_keywords,
    )


def _author_allowlist_row_to_response(row: dict) -> AuthorAllowlistResponse:
    return AuthorAllowlistResponse(**row)


def _resolve_author_allowlist_user(
    request: Request,
    *,
    username: Optional[str],
    user_id: Optional[int],
) -> tuple[str, int, str]:
    from datetime import datetime, timezone

    from content_watch.user_resolver import LinuxDoUserResolver, ResolveUserError

    assembly = _get_assembly(request)
    runtime = assembly.runtime()
    api_client = runtime.get("api_client")
    if api_client is None:
        raise HTTPException(status_code=503, detail="Linux.do API client unavailable")
    try:
        resolved = LinuxDoUserResolver(api_client).resolve(
            username=username,
            user_id=user_id,
        )
    except ResolveUserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return resolved.username, resolved.user_id, datetime.now(tz=timezone.utc).isoformat()


def _validate_rule_data(name: str, data: dict):
    """Construct a WatchRule directly from a dict payload.

    The Web Admin layer must not depend on the GUI's WatchRuleFormDraft —
    that controller's contract is ``CSV string in / WatchRule out``,
    while the API already receives proper lists. We construct
    :class:`WatchRule` directly and let its ``__post_init__`` enforce
    name / source_expr / numeric / tuple invariants.
    """
    from content_watch.models import WatchRule

    def _coerce_strings(value, field_name: str) -> tuple:
        if value is None:
            return ()
        if not isinstance(value, (list, tuple)):
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} must be a list of strings",
            )
        out = []
        for item in value:
            if not isinstance(item, str):
                raise HTTPException(
                    status_code=422,
                    detail=f"{field_name} entries must be strings",
                )
            stripped = item.strip()
            if stripped:
                out.append(stripped)
        return tuple(out)

    include_keywords = _coerce_strings(data.get("include_keywords"), "include_keywords")
    exclude_keywords = _coerce_strings(data.get("exclude_keywords"), "exclude_keywords")
    regex_patterns = _coerce_strings(data.get("regex_patterns"), "regex_patterns")
    author_blacklist = _coerce_strings(data.get("author_blacklist"), "author_blacklist")
    matching_mode = data.get("matching_mode", "keyword") or "keyword"
    if (
        matching_mode == "keyword"
        and not include_keywords
        and not exclude_keywords
        and not regex_patterns
        and not author_blacklist
    ):
        raise HTTPException(
            status_code=422,
            detail="keyword rule must define at least one matcher",
        )

    try:
        return WatchRule(
            name=name,
            enabled=bool(data.get("enabled", True)),
            source_expr=str(data.get("source_expr", "latest")),
            include_keywords=include_keywords,
            exclude_keywords=exclude_keywords,
            regex_patterns=regex_patterns,
            author_blacklist=author_blacklist,
            threshold=float(data.get("threshold", 1.0)),
            weight=float(data.get("weight", 1.0)),
            matching_mode=matching_mode,
            llm_prompt=data.get("llm_prompt") or None,
            llm_must_match_keywords=bool(data.get("llm_must_match_keywords", False)),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# --- Role dependencies ---

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)
_write_dep = require_role(Role.operator, Role.admin)
_admin_dep = require_role(Role.admin)


# --- Operator console ---


@router.get("/operator/events", response_model=OperatorEventsResponse)
def list_operator_events(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(50, ge=1, le=200),
    kind: Optional[str] = None,
    source_key: Optional[str] = None,
    status: Optional[str] = None,
):
    from web_admin.services.watch_operator import build_operator_events

    assembly = _get_assembly(request)
    push_log = getattr(request.app.state, "push_log", None)
    return {
        "items": build_operator_events(
            store=assembly.store(),
            push_log=push_log,
            limit=limit,
            kind=kind,
            source_key=source_key,
            status=status,
        )
    }


@router.get(
    "/operator/keyword-feedback-summary",
    response_model=KeywordFeedbackSummaryResponse,
)
def get_keyword_feedback_summary(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(20, ge=1, le=100),
    rule_name: Optional[str] = None,
    source_key: Optional[str] = None,
    judge_status: Optional[str] = None,
    false_negative_limit: int = Query(10, ge=0, le=50),
):
    assembly = _get_assembly(request)
    return assembly.store().keyword_feedback_summary(
        limit=limit,
        rule_name=rule_name,
        source_key=source_key,
        judge_status=judge_status,
        false_negative_limit=false_negative_limit,
    )


# --- CDKey monitor ---


def _with_cdkey_cadence(assembly, settings: dict) -> dict:
    try:
        profile = assembly.schedule_load()
        global_scan = profile.schedule.scan_interval_minutes
    except Exception:  # noqa: BLE001 - keep settings readable if profile is unavailable
        global_scan = 10
    from watch_runtime.cdkey_schedule import describe_cdkey_cadence

    return {
        **settings,
        **describe_cdkey_cadence(
            cdkey_scan_interval_minutes=settings.get("scan_interval_minutes", 2),
            global_scan_interval_minutes=global_scan,
        ),
    }


@router.get("/cdkey/settings", response_model=CDKeySettingsResponse)
def get_cdkey_settings(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    return _with_cdkey_cadence(assembly, assembly.store().get_cdkey_settings())


@router.put("/cdkey/settings", response_model=CDKeySettingsResponse)
def update_cdkey_settings(
    body: CDKeySettingsUpdate,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    store = assembly.store()
    payload = body.model_dump(exclude_unset=True)
    mode = payload.get("mode")
    if mode is not None and mode not in {"push_only", "auto_claim"}:
        raise HTTPException(status_code=422, detail="mode must be push_only or auto_claim")
    if mode == "auto_claim" and payload.get("risk_acknowledged") is not True:
        raise HTTPException(
            status_code=422,
            detail="auto_claim requires risk_acknowledged=true",
        )
    if mode == "auto_claim":
        from web_admin.services import watch_operator

        gate = watch_operator.cdkey_gate_summary(
            Path(__file__).resolve().parents[2],
            {**store.get_cdkey_settings(), **payload},
        )
        if gate.get("decision") != "go":
            blockers = ",".join(str(item) for item in gate.get("blockers", ()) or ())
            detail = "auto_claim requires release gate decision=go"
            if blockers:
                detail = f"{detail}; blockers={blockers}"
            raise HTTPException(status_code=422, detail=detail)
    try:
        saved = store.save_cdkey_settings(payload)
        assembly.reload_runtime()
        return _with_cdkey_cadence(assembly, saved)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/cdkey/history", response_model=PaginatedCDKeyHistoryResponse)
def list_cdkey_history(
    request: Request,
    user: User = Depends(_read_dep),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    push_status: Optional[str] = None,
    claim_status: Optional[str] = None,
    source_key: Optional[str] = None,
    q: Optional[str] = None,
):
    assembly = _get_assembly(request)
    rows = assembly.store().list_cdkey_detections(
        limit=limit,
        offset=offset,
        push_status=push_status,
        claim_status=claim_status,
        source_key=source_key,
        query=q,
    )
    return {"items": rows, "offset": offset, "limit": limit}


@router.get("/cdkey/runs", response_model=list[CDKeyRunResponse])
def list_cdkey_runs(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(20, ge=1, le=100),
):
    assembly = _get_assembly(request)
    return assembly.store().list_recent_cdkey_runs(limit=limit)


@router.get("/cdkey/claim-events", response_model=list[CDKeyClaimEventResponse])
def list_cdkey_claim_events(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(20, ge=1, le=100),
):
    assembly = _get_assembly(request)
    return assembly.store().list_recent_cdkey_claim_events(limit=limit)


@router.get("/cdkey/summary", response_model=CDKeySummaryResponse)
def get_cdkey_summary(request: Request, user: User = Depends(_read_dep)):
    from web_admin.services.watch_operator import cdkey_gate_summary

    assembly = _get_assembly(request)
    store = assembly.store()
    runs = store.list_recent_cdkey_runs(limit=10)
    events = store.list_recent_cdkey_claim_events(limit=1)
    status_summary = store.cdkey_detection_status_summary()
    settings = store.get_cdkey_settings()
    try:
        runtime = assembly.runtime()
    except Exception:  # noqa: BLE001
        runtime = {}
    executor_available = bool(runtime.get("cdkey_claim_executor"))
    manual_claim_blockers = []
    if not bool(settings.get("risk_acknowledged")):
        manual_claim_blockers.append("risk_acknowledgement_required")
    if not executor_available:
        manual_claim_blockers.append("claim_executor_unavailable")
    manual_claim_ready = not manual_claim_blockers
    latest_scan_error = runs[0].get("error") if runs else None
    candidate_misses = sum(
        1
        for run in runs
        if int(run.get("candidate_count") or 0) > 0
        and int(run.get("detected_count") or 0) == 0
    )
    health = {"severity": "ok", "warnings": []}
    if runs:
        latest_candidate_count = int(runs[0].get("candidate_count") or 0)
        latest_detected_count = int(runs[0].get("detected_count") or 0)
        if latest_candidate_count > 0 and latest_detected_count == 0:
            health["warnings"].append("cdkey_candidates_without_detection")
            health["severity"] = "info"
    if candidate_misses >= 3:
        health["warnings"].append("cdkey_repeated_candidates_without_detection")
        health["severity"] = "warning"
    gate = cdkey_gate_summary(Path(__file__).resolve().parents[2], settings)
    return {
        "manual_claim_queue_count": store.count_cdkey_manual_claim_queue(),
        "manual_claim_ready": manual_claim_ready,
        "manual_claim_blockers": manual_claim_blockers,
        "detections_total": status_summary.get("detections_total", 0),
        "push_failed_count": status_summary.get("push_failed", 0),
        "claim_failed_count": status_summary.get("claim_failed", 0),
        "risk_blocked_count": status_summary.get("risk_blocked", 0),
        "latest_scan_error": latest_scan_error,
        "latest_claim_event": events[0] if events else None,
        "gate": {
            "decision": gate.get("decision", "no_go"),
            "has_live_har": bool(gate.get("has_live_har")),
            "auto_claim_default_enabled": bool(gate.get("auto_claim_default_enabled")),
        },
        "health": health,
    }


@router.post("/cdkey/{detection_id}/claim", response_model=CDKeyClaimActionResponse)
async def claim_cdkey_once(
    detection_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    runtime = assembly.runtime()
    executor = runtime.get("cdkey_claim_executor")
    if executor is None:
        raise HTTPException(status_code=503, detail="cdkey claim executor unavailable")

    store = assembly.store()
    detection = store.get_cdkey_detection(detection_id)
    if detection is None:
        raise HTTPException(status_code=404, detail="cdkey detection not found")

    settings = store.get_cdkey_settings()
    if settings.get("risk_acknowledged") is not True:
        raise HTTPException(
            status_code=422,
            detail="manual claim requires risk_acknowledged=true",
        )

    queued = store.enqueue_cdkey_manual_claim(detection_id)
    return CDKeyClaimActionResponse(
        id=detection_id,
        status="queued",
        detail="manual claim queued" if queued else "manual claim already queued",
    )


# --- Author allowlist ---


@router.get("/author-allowlist", response_model=list[AuthorAllowlistResponse])
def list_author_allowlist(request: Request, user: User = Depends(_read_dep)):
    rows = _get_assembly(request).store().list_author_allowlist_entries()
    return [_author_allowlist_row_to_response(row) for row in rows]


@router.post(
    "/author-allowlist/resolve",
    response_model=AuthorAllowlistResolveResponse,
)
def resolve_author_allowlist_identity(
    body: AuthorAllowlistResolveRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    username, user_id, verified_at = _resolve_author_allowlist_user(
        request,
        username=body.username,
        user_id=body.user_id,
    )
    return AuthorAllowlistResolveResponse(
        username=username,
        user_id=user_id,
        verified_at=verified_at,
    )


@router.post(
    "/author-allowlist",
    response_model=AuthorAllowlistResponse,
    status_code=201,
)
def create_author_allowlist_entry(
    body: AuthorAllowlistCreate,
    request: Request,
    user: User = Depends(_write_dep),
):
    from datetime import datetime

    username, user_id, verified_at = _resolve_author_allowlist_user(
        request,
        username=body.username,
        user_id=body.user_id,
    )
    store = _get_assembly(request).store()
    try:
        entry_id = store.upsert_author_allowlist_entry(
            username=username,
            user_id=user_id,
            enabled=body.enabled,
            note=body.note,
            verified_at=datetime.fromisoformat(verified_at),
        )
    except Exception as exc:  # noqa: BLE001 - surface repository validation to API clients.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = store.get_author_allowlist_entry(entry_id)
    if row is None:
        raise HTTPException(
            status_code=500,
            detail="author allowlist entry missing after create",
        )
    return _author_allowlist_row_to_response(row)


@router.patch(
    "/author-allowlist/{entry_id}",
    response_model=AuthorAllowlistResponse,
)
def update_author_allowlist_entry(
    entry_id: int,
    body: AuthorAllowlistUpdate,
    request: Request,
    user: User = Depends(_write_dep),
):
    from datetime import datetime

    store = _get_assembly(request).store()
    existing = store.get_author_allowlist_entry(entry_id)
    if existing is None:
        raise HTTPException(
            status_code=404,
            detail="author allowlist entry not found",
        )

    identity_changed = body.username is not None or body.user_id is not None
    username = body.username
    user_id = body.user_id
    verified_at = None
    if identity_changed:
        username, user_id, verified_raw = _resolve_author_allowlist_user(
            request,
            username=(
                body.username
                if body.username is not None
                else existing["username"]
            ),
            user_id=(
                body.user_id
                if body.user_id is not None
                else existing["user_id"]
            ),
        )
        verified_at = datetime.fromisoformat(verified_raw)

    try:
        updated = store.update_author_allowlist_entry(
            entry_id,
            username=username,
            user_id=user_id,
            enabled=body.enabled,
            note=body.note,
            verified_at=verified_at,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=404,
            detail="author allowlist entry not found",
        )
    row = store.get_author_allowlist_entry(entry_id)
    if row is None:
        raise HTTPException(
            status_code=500,
            detail="author allowlist entry missing after update",
        )
    return _author_allowlist_row_to_response(row)


@router.delete("/author-allowlist/{entry_id}", status_code=204)
def delete_author_allowlist_entry(
    entry_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    deleted = _get_assembly(request).store().delete_author_allowlist_entry(entry_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="author allowlist entry not found",
        )


# --- Rules CRUD ---


@router.get("/rules", response_model=list[RuleResponse])
def list_rules(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    rules = assembly.store().list_rules()
    return [_rule_to_response(r) for r in rules]


# --- Batch operations (must be before /rules/{name} routes) ---


@router.post("/rules/bulk", status_code=200)
def bulk_upsert_rules(body: BulkRulesRequest, request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    created = 0
    updated = 0
    errors: list[dict] = []
    for rule_data in body.rules:
        name = rule_data.get("name", "")
        if not name:
            errors.append({"name": "", "error": "name is required"})
            continue
        try:
            rule = _validate_rule_data(name, rule_data)
        except HTTPException as exc:
            errors.append({"name": name, "error": exc.detail})
            continue
        existing = store.get_rule_by_name(name)
        store.upsert_rule(rule)
        if existing:
            updated += 1
        else:
            created += 1
    return {"created": created, "updated": updated, "errors": errors}


@router.delete("/rules/bulk", status_code=200)
def bulk_delete_rules(body: BulkDeleteRequest, request: Request, user: User = Depends(_admin_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    deleted = 0
    not_found: list[str] = []
    for name in body.names:
        if store.delete_rule(name):
            deleted += 1
        else:
            not_found.append(name)
    return {"deleted": deleted, "not_found": not_found}


@router.patch("/rules/bulk", status_code=200)
def bulk_toggle_rules(body: BulkToggleRequest, request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    updated = 0
    not_found: list[str] = []
    for item in body.rules:
        existing = store.get_rule_by_name(item.name)
        if existing is None:
            not_found.append(item.name)
            continue
        from dataclasses import replace
        toggled = replace(existing, enabled=item.enabled)
        store.upsert_rule(toggled)
        updated += 1
    return {"updated": updated, "not_found": not_found}


# --- Templates ---


@router.get("/templates")
def list_templates(user: User = Depends(_read_dep)):
    from ..templates import TEMPLATES
    return TEMPLATES


@router.post("/templates/{template_id}/apply", response_model=RuleResponse)
def apply_template(
    template_id: str,
    body: TemplateApplyRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    from ..templates import get_template_by_id

    tpl = get_template_by_id(template_id)
    if tpl is None:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
    rule_data = {**tpl["rule"], **body.overrides}
    rule = _validate_rule_data(body.name, rule_data)
    assembly = _get_assembly(request)
    assembly.store().upsert_rule(rule)
    return _rule_to_response(rule)


@router.post("/rules", response_model=RuleResponse, status_code=201)
def create_rule(body: RuleCreate, request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    if store.get_rule_by_name(body.name):
        raise HTTPException(status_code=409, detail=f"Rule '{body.name}' already exists")
    rule = _validate_rule_data(body.name, body.model_dump())
    store.upsert_rule(rule)
    return _rule_to_response(rule)


@router.post("/rules/preview", status_code=200)
async def preview_rule(body: RulePreviewRequest, request: Request, user: User = Depends(_write_dep)):
    """Preview llm_first judgment for a topic without persisting.

    Body includes ``topic_id`` and optionally a rule payload or just
    ``llm_prompt``. Returns the LLM judgment result + reasoning.
    """
    assembly = _get_assembly(request)
    runtime = assembly.runtime()
    sem_judge = runtime.get("semantic_judge")
    if sem_judge is None:
        raise HTTPException(status_code=503, detail="Semantic judge not available")

    # Determine prompt
    prompt = body.llm_prompt
    if body.rule and not prompt:
        prompt = body.rule.get("llm_prompt")
    if not prompt:
        raise HTTPException(status_code=422, detail="llm_prompt is required for preview")

    # Fetch topic content
    collector = runtime["dispatcher"].get_collector(
        type("_S", (), {"key": "latest", "type": "latest", "value": None, "interval_minutes": 10})()
    )
    try:
        content = await collector.fetch_topic_content(body.topic_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch topic: {exc}") from exc

    if content is None:
        raise HTTPException(status_code=404, detail=f"Topic {body.topic_id} not found or empty")

    from content_watch.models import WatchItem
    from content_watch.rules import ItemScore
    from datetime import datetime, timezone

    item = WatchItem(
        topic_id=body.topic_id,
        source_key="preview",
        title=getattr(content, "title", "") or f"Topic {body.topic_id}",
        url=f"https://linux.do/t/{body.topic_id}",
        author=getattr(content, "author", "") or "",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="",
    )
    dummy_score = ItemScore(
        total_score=0.0,
        matched_rules=(),
        reasons=(),
        blocked_by=None,
    )

    verdicts = await sem_judge.batch_judge(
        [(item, content, dummy_score)],
        prompt_override=prompt,
        fail_closed=True,
    )
    verdict = verdicts.get(body.topic_id)
    if verdict is None:
        return {"approved": False, "confidence": 0.0, "reason": "no verdict returned"}
    return {
        "approved": verdict.approved,
        "confidence": verdict.confidence,
        "reason": verdict.reason,
    }


@router.put("/rules/{name}", response_model=RuleResponse)
def update_rule(name: str, body: RuleUpdate, request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    existing = store.get_rule_by_name(name)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Rule '{name}' not found")
    merged = _merge_rule_update(existing, body)
    rule = _validate_rule_data(name, merged)
    store.upsert_rule(rule)
    return _rule_to_response(rule)


def _merge_rule_update(existing, body: "RuleUpdate") -> dict:
    """Build a dict suitable for :func:`_validate_rule_data` from
    an existing :class:`WatchRule` plus a partial update body.

    ``None`` fields on the body inherit the existing value; lists are
    replaced wholesale (matching the previous PUT semantics).
    """
    return {
        "enabled": body.enabled if body.enabled is not None else existing.enabled,
        "source_expr": body.source_expr if body.source_expr is not None else existing.source_expr,
        "include_keywords": body.include_keywords if body.include_keywords is not None else list(existing.include_keywords),
        "exclude_keywords": body.exclude_keywords if body.exclude_keywords is not None else list(existing.exclude_keywords),
        "regex_patterns": body.regex_patterns if body.regex_patterns is not None else list(existing.regex_patterns),
        "author_blacklist": body.author_blacklist if body.author_blacklist is not None else list(existing.author_blacklist),
        "threshold": body.threshold if body.threshold is not None else existing.threshold,
        "weight": body.weight if body.weight is not None else existing.weight,
        "matching_mode": body.matching_mode if body.matching_mode is not None else existing.matching_mode,
        "llm_prompt": body.llm_prompt if body.llm_prompt is not None else existing.llm_prompt,
        "llm_must_match_keywords": body.llm_must_match_keywords if body.llm_must_match_keywords is not None else existing.llm_must_match_keywords,
    }


@router.patch("/rules/{name}", response_model=RuleResponse)
def patch_rule(name: str, body: RulePatch, request: Request, user: User = Depends(_write_dep)):
    """Edit a rule with optional rename.

    If ``body.new_name`` is omitted or equals ``name``, the route
    behaves exactly like PUT. If ``new_name`` is non-empty and differs,
    the rule is renamed: the merged payload is validated under the new
    name, the old row is deleted, and the new one is upserted. A
    pre-existing rule under ``new_name`` returns 409. RBAC is
    ``operator+`` (semantics: edit, not delete).
    """
    assembly = _get_assembly(request)
    store = assembly.store()
    existing = store.get_rule_by_name(name)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Rule '{name}' not found")

    new_name = (body.new_name or "").strip() if body.new_name is not None else None
    rename_requested = new_name is not None and new_name != name

    merged = _merge_rule_update(existing, body)
    target_name = new_name if rename_requested else name

    if rename_requested:
        if not new_name:
            raise HTTPException(status_code=422, detail="new_name 不能为空")
        if store.get_rule_by_name(new_name) is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Rule '{new_name}' already exists",
            )

    rule = _validate_rule_data(target_name, merged)

    if rename_requested:
        store.delete_rule(name)
    store.upsert_rule(rule)
    return _rule_to_response(rule)


@router.delete("/rules/{name}", status_code=204)
def delete_rule(name: str, request: Request, user: User = Depends(_admin_dep)):
    """Delete a rule. Admin-only."""
    assembly = _get_assembly(request)
    deleted = assembly.store().delete_rule(name)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Rule '{name}' not found")


# --- Rule version history ---


class RuleVersionSummary(BaseModel):
    id: int
    rule_name: str
    event: str
    created_at: str
    hits_total: int = 0
    pending_count: int = 0
    notified_count: int = 0
    skipped_count: int = 0
    last_seen_at: Optional[str] = None


class RuleVersionDetail(BaseModel):
    id: int
    rule_name: str
    event: str
    created_at: str
    rule: dict


class RuleDiffResponse(BaseModel):
    version_id: int
    against: str
    changed_fields: list[str]
    tuple_changes: dict
    added_keywords: list[str] = Field(default_factory=list)
    removed_keywords: list[str] = Field(default_factory=list)
    before: dict
    after: dict


@router.get("/rules/{name}/versions", response_model=list[RuleVersionSummary])
def list_rule_versions(
    name: str,
    request: Request,
    limit: int = 50,
    user: User = Depends(_read_dep),
):
    """Return rule version snapshots with hit telemetry (newest first)."""
    assembly = _get_assembly(request)
    store = assembly.store()
    summaries = store.list_rule_version_summaries(name, limit=limit)
    if not summaries and store.get_rule_by_name(name) is None:
        raise HTTPException(status_code=404, detail=f"Rule {name!r} not found")
    return [
        RuleVersionSummary(
            id=s.id,
            rule_name=s.rule_name,
            event=s.event,
            created_at=s.created_at.isoformat() if hasattr(s.created_at, "isoformat") else str(s.created_at),
            hits_total=s.hits_total,
            pending_count=s.pending_count,
            notified_count=s.notified_count,
            skipped_count=s.skipped_count,
            last_seen_at=s.last_seen_at.isoformat() if s.last_seen_at else None,
        )
        for s in summaries
    ]


def _find_version_or_404(store, name: str, version_id: int):
    versions = store.list_rule_versions(name, limit=500)
    version = next((v for v in versions if v.id == int(version_id)), None)
    if version is None:
        raise HTTPException(
            status_code=404,
            detail=f"Rule version not found: name={name!r} id={version_id}",
        )
    return version


@router.get("/rules/{name}/versions/{version_id}", response_model=RuleVersionDetail)
def get_rule_version(
    name: str,
    version_id: int,
    request: Request,
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    version = _find_version_or_404(assembly.store(), name, version_id)
    from dataclasses import asdict

    return RuleVersionDetail(
        id=version.id,
        rule_name=version.rule_name,
        event=version.event,
        created_at=version.created_at.isoformat() if hasattr(version.created_at, "isoformat") else str(version.created_at),
        rule=asdict(version.rule),
    )


@router.get("/rules/{name}/versions/{version_id}/diff", response_model=RuleDiffResponse)
def diff_rule_version(
    name: str,
    version_id: int,
    request: Request,
    user: User = Depends(_read_dep),
    against: str = "current",
):
    """Return a structured diff between the named version and ``against``.

    ``against=current`` compares the stored snapshot against the rule
    currently active under the same name; if the current rule does not
    exist (rule was deleted), 404 is returned.
    """
    assembly = _get_assembly(request)
    store = assembly.store()
    version = _find_version_or_404(store, name, version_id)
    if against != "current":
        raise HTTPException(
            status_code=422,
            detail="only against=current is supported in this release",
        )
    current = store.get_rule_by_name(name)
    if current is None:
        raise HTTPException(
            status_code=404,
            detail=f"Current rule {name!r} not found; cannot diff against it",
        )
    from content_watch.rule_diff import diff_rules

    diff = diff_rules(version.rule, current)
    return RuleDiffResponse(
        version_id=version.id,
        against=against,
        **diff.to_dict(),
    )


@router.post(
    "/rules/{name}/versions/{version_id}/rollback",
    response_model=RuleResponse,
)
def rollback_rule_version(
    name: str,
    version_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    """Restore the rule named ``name`` to the snapshot at ``version_id``.

    The version's snapshot is upserted (event=rollback so a new history
    entry is created). If the snapshot carried a different name and that
    name is taken by another rule, 409.
    """
    assembly = _get_assembly(request)
    store = assembly.store()
    version = _find_version_or_404(store, name, version_id)
    target_name = version.rule.name
    if target_name != name:
        clash = store.get_rule_by_name(target_name)
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Rule {target_name!r} already exists; rollback would overwrite",
            )
    try:
        restored = store.rollback_rule_version(version.id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    # If rollback restored a different name, also delete the originally
    # named row so the user does not see two rules. ``upsert_rule``
    # already wrote the new-name row; we only need to clear the old one.
    if target_name != name:
        store.delete_rule(name)
    return _rule_to_response(restored)


# --- Sources ---


@router.get("/sources", response_model=SourcesResponse)
def get_sources(request: Request, user: User = Depends(_read_dep)):
    """Return current source profile plus per-source health."""
    assembly = _get_assembly(request)
    return _sources_response(assembly)


@router.put("/sources", response_model=SourcesResponse)
def update_sources(body: SourcesUpdate, request: Request, user: User = Depends(_write_dep)):
    """Replace source config from legacy raw input or schema-v2 sources."""
    assembly = _get_assembly(request)
    profile = _profile_from_sources_update(body)
    updater = getattr(assembly, "update_sources_profile", None)
    if callable(updater):
        updater(profile)
    else:
        assembly.update_sources(profile.enabled_raw())
    return _sources_response(assembly, profile=profile)


@router.patch("/sources/{source_key:path}", response_model=SourcesResponse)
def patch_source(
    source_key: str,
    body: SourcePatch,
    request: Request,
    user: User = Depends(_write_dep),
):
    """Update one source's enabled flag or explicit interval."""
    if body.enabled is None and body.interval_minutes is None:
        raise HTTPException(status_code=422, detail="No source changes provided")
    assembly = _get_assembly(request)
    profile = _load_sources_profile(assembly)
    matched = False
    updated_sources = []
    for entry in profile.sources:
        entry_key = _source_key_for_raw(entry.raw)
        if entry_key == source_key:
            matched = True
            from watch_runtime.sources_store import WatchSourceConfig

            updated_sources.append(
                WatchSourceConfig(
                    raw=entry.raw,
                    enabled=entry.enabled if body.enabled is None else body.enabled,
                    interval_minutes=(
                        entry.interval_minutes
                        if body.interval_minutes is None
                        else body.interval_minutes
                    ),
                )
            )
        else:
            updated_sources.append(entry)
    if not matched:
        raise HTTPException(status_code=404, detail="Source not found")
    from watch_runtime.sources_store import profile_from_sources

    updated = profile_from_sources(updated_sources)
    updater = getattr(assembly, "update_sources_profile", None)
    if callable(updater):
        updater(updated)
    else:
        assembly.update_sources(updated.enabled_raw())
    return _sources_response(assembly, profile=updated)


@router.get("/sources/health", response_model=list[SourceResponse])
def get_sources_health(request: Request, user: User = Depends(_read_dep)):
    """Return per-source health rows for a future health panel."""
    assembly = _get_assembly(request)
    return _source_rows(assembly, _load_sources_profile(assembly))


def _profile_from_sources_update(body: SourcesUpdate):
    from watch_runtime.sources_store import profile_from_raw, profile_from_sources

    if body.sources is not None:
        profile = profile_from_sources([_model_payload(item) for item in body.sources])
    elif body.raw is not None:
        profile = profile_from_raw(body.raw)
    else:
        raise HTTPException(status_code=422, detail="Either raw or sources is required")
    _validate_source_profile(profile)
    return profile


def _model_payload(model: BaseModel) -> dict:
    dump = getattr(model, "model_dump", None)
    return dump() if callable(dump) else model.dict()


def _load_sources_profile(assembly):
    from watch_runtime.sources_store import WatchSourcesProfile, profile_from_raw

    getter = getattr(assembly, "sources_profile", None)
    if callable(getter):
        try:
            profile = getter()
            if isinstance(profile, WatchSourcesProfile):
                return profile
        except Exception:  # noqa: BLE001 - fall back to legacy raw
            logger.debug("watch sources: assembly.sources_profile failed", exc_info=True)
    raw = getattr(getattr(assembly, "config", None), "sources_raw_override", None)
    return profile_from_raw(raw)


def _sources_response(assembly, *, profile=None) -> SourcesResponse:
    profile = profile or _load_sources_profile(assembly)
    rows = _source_rows(assembly, profile)
    raw = profile.enabled_raw()
    return SourcesResponse(
        schema_version=profile.schema_version,
        raw=raw,
        normalized=[row.key for row in rows if row.enabled],
        sources=rows,
    )


def _source_rows(assembly, profile) -> list[SourceResponse]:
    try:
        from watch_runtime.ticks import get_source_health
        health_counts = get_source_health()
    except Exception:
        health_counts = {}
    health_snapshot = {}
    health_getter = getattr(assembly, "health_snapshot", None)
    if callable(health_getter):
        try:
            candidate = health_getter()
            if isinstance(candidate, dict):
                health_snapshot = candidate
        except Exception:  # noqa: BLE001
            health_snapshot = {}
    source_health = (
        health_snapshot.get("sources") or {}
        if isinstance(health_snapshot, dict)
        else {}
    )
    persistent_state_store = None
    try:
        runtime = assembly.runtime()
        persistent_state_store = runtime.get("source_state_store") if isinstance(runtime, dict) else None
    except Exception:  # noqa: BLE001
        persistent_state_store = None

    rows: list[SourceResponse] = []
    for entry in profile.sources:
        parsed = _parse_one_source(entry.raw)
        key = getattr(parsed, "key", entry.raw)
        latest = _latest_run(assembly, key)
        last_run_at = _dt_to_iso(getattr(latest, "run_at", None)) if latest else None
        last_error = None if latest is None else getattr(latest, "error", None)
        consecutive = health_counts.get(key, 0)
        runtime_source = source_health.get(key, {}) if isinstance(source_health, dict) else {}
        if not isinstance(runtime_source, dict):
            runtime_source = {}
        persistent = persistent_state_store.state_for(key) if persistent_state_store is not None else None
        if not entry.enabled:
            health = "disabled"
        elif persistent is not None and persistent.status != "healthy":
            health = persistent.status
            last_error = persistent.detail or last_error
            consecutive = persistent.failure_count
        elif latest is None:
            health = "never_run"
        elif last_error:
            health = "error"
        elif consecutive > 0:
            health = "degraded"
        else:
            health = "ok"
        rows.append(
            SourceResponse(
                raw=entry.raw,
                key=key,
                type=getattr(parsed, "type", "unknown"),
                value=getattr(parsed, "value", None),
                enabled=entry.enabled,
                interval_minutes=entry.interval_minutes,
                last_run_at=last_run_at,
                last_error=None if last_error is None else str(last_error),
                last_error_category=(persistent.category if persistent is not None else runtime_source.get("last_error_category")),
                last_success_at=runtime_source.get("last_success_at"),
                last_failure_at=runtime_source.get("last_failure_at"),
                health_status=health,
                consecutive_failures=consecutive,
                retry_after=_dt_to_iso(persistent.retry_after) if persistent is not None else None,
            )
        )
    return rows


def _validate_source_profile(profile) -> None:
    for entry in profile.sources:
        parsed = _parse_sources(entry.raw)
        if len(parsed) != 1:
            raise HTTPException(
                status_code=422,
                detail=f"Source entry raw must resolve to exactly one source: {entry.raw}",
            )


def _source_key_for_raw(raw: str) -> str:
    parsed = _parse_one_source(raw)
    return getattr(parsed, "key", raw)


def _parse_one_source(raw: str):
    parsed = _parse_sources(raw)
    return parsed[0] if parsed else type("UnknownSource", (), {"key": raw, "type": "unknown", "value": None})()


def _parse_sources(raw: str):
    from ai_comment_core.monitor_source_parser import parse_sources

    return parse_sources(raw)


def _latest_run(assembly, source_key: str):
    try:
        runs = assembly.store().list_recent_runs(source_key=source_key, limit=1)
    except Exception:  # noqa: BLE001 - health should not break source view
        return None
    if not isinstance(runs, (list, tuple)) or not runs:
        return None
    return runs[0]


def _dt_to_iso(value) -> Optional[str]:
    return value.isoformat() if hasattr(value, "isoformat") else None


def _hit_response(row: dict) -> HitResponse:
    payload = dict(row)
    payload["rule_name"] = display_rule_name(str(payload.get("rule_name") or ""))
    return HitResponse(**payload)


# --- Schedule ---


@router.get("/schedule", response_model=ScheduleResponse)
def get_schedule(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    profile = assembly.schedule_load()
    return ScheduleResponse(
        scan_interval_minutes=profile.schedule.scan_interval_minutes,
        batch_push_interval_minutes=profile.schedule.batch_push_interval_minutes,
    )


@router.put("/schedule", response_model=ScheduleResponse)
def update_schedule(body: ScheduleUpdate, request: Request, user: User = Depends(_write_dep)):
    """Update schedule and restart watch service if running.

    The ``restart_status`` field reports which branch was taken so
    callers can distinguish "schedule saved but service was idle" from
    "schedule saved AND service restarted" from "schedule saved but
    restart failed". A failed restart no longer silently swallows;
    schedule_save has succeeded so the HTTP response stays 200, but
    the field surfaces the failure.
    """
    assembly = _get_assembly(request)
    from content_watch.watch_profile import replace_schedule, WatchProfileError

    profile = assembly.schedule_load()
    try:
        updated = replace_schedule(
            profile,
            scan_interval_minutes=body.scan_interval_minutes,
            batch_push_interval_minutes=body.batch_push_interval_minutes,
        )
    except WatchProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    assembly.schedule_save(updated)

    restart_status = "not_running"
    try:
        service = assembly.service()
        if service.is_running():
            try:
                service.restart()
                restart_status = "restarted"
                logger.info("Watch service restarted after schedule update")
            except Exception as exc:  # noqa: BLE001
                restart_status = "failed"
                logger.warning("Schedule saved but service restart failed: %s", exc)
    except Exception as exc:  # noqa: BLE001
        # service() itself unavailable (e.g. WatchRuntimeError); schedule
        # is still persisted so we keep 200 + report the state.
        restart_status = "not_running"
        logger.debug("Schedule saved but service unavailable: %s", exc)

    return ScheduleResponse(
        scan_interval_minutes=updated.schedule.scan_interval_minutes,
        batch_push_interval_minutes=updated.schedule.batch_push_interval_minutes,
        restart_status=restart_status,
    )


# --- Lifecycle ---


@router.get("/status", response_model=WatchStatusResponse)
def get_status(request: Request, user: User = Depends(_read_dep)):
    """Return current watch state.

    If the runtime fails to initialize (network client unreachable,
    settings load error, etc.) the assembly raises ``WatchRuntimeError``
    on first ``service()`` access. Surface that as 503 + ``last_error``
    instead of letting it bubble up as a generic 500.
    """
    from watch_runtime.assembly import WatchRuntimeError

    assembly = _get_assembly(request)
    try:
        snap = assembly.service().snapshot()
    except WatchRuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "state": "error",
                "last_error": assembly.last_error or str(exc),
            },
        ) from exc
    health = {}
    health_getter = getattr(assembly, "health_snapshot", None)
    if callable(health_getter):
        try:
            candidate = health_getter()
            if isinstance(candidate, dict):
                health = candidate
        except Exception:  # noqa: BLE001
            logger.debug("watch status: health_snapshot failed", exc_info=True)
    return WatchStatusResponse(
        running=snap.state == "running",
        current_source=snap.current_source,
        hits_total=snap.hits_total,
        pending_count=snap.pending_count,
        last_scan_at=snap.last_run_at.isoformat() if snap.last_run_at else None,
        last_error=snap.last_error,
        health=HealthResponse(**health) if isinstance(health, dict) else HealthResponse(),
    )


@router.post("/start", status_code=200)
def start_watch(request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    assembly.service().start()
    return {"detail": "Watch started"}


@router.post("/stop", status_code=200)
def stop_watch(request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    assembly.service().stop()
    return {"detail": "Watch stopped"}


@router.post("/restart", status_code=200)
def restart_watch(request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    assembly.service().restart()
    return {"detail": "Watch restarted"}


@router.post("/scan/dry-run", response_model=DryRunScanResponse, status_code=200)
async def dry_run_scan(request: Request, user: User = Depends(_write_dep)):
    """Run one safe keyword scan without scheduler start or notifications."""
    assembly = _get_assembly(request)
    runner = getattr(assembly, "run_dry_run_scan", None)
    if not callable(runner):
        raise HTTPException(status_code=503, detail="Watch dry-run is unavailable")
    try:
        result = await runner()
    except Exception as exc:  # noqa: BLE001 - surface diagnostic to operator
        logger.exception("watch dry-run scan failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result


@router.post("/reload", response_model=ReloadResponse)
def reload_watch_runtime(request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    try:
        assembly.reload_runtime()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return ReloadResponse(
        status="reloaded",
        detail="Watch runtime reloaded",
    )


# --- Observability ---


@router.get("/runs", response_model=list[RunResponse])
def list_runs(
    request: Request,
    source_key: Optional[str] = None,
    limit: int = 50,
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    runs = assembly.store().list_recent_runs(source_key=source_key, limit=limit)
    return [
        RunResponse(
            run_at=r.run_at.isoformat(),
            source_key=r.source_key,
            collector=r.collector,
            fetched_count=r.fetched_count,
            hit_count=r.hit_count,
            notify_count=r.notify_count,
            error=r.error,
        )
        for r in runs
    ]


@router.get("/hits", response_model=PaginatedHitsResponse)
def list_hits(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(_read_dep),
):
    """Return recent hit history with pagination support."""
    assembly = _get_assembly(request)
    store = assembly.store()
    hits = store.list_recent_hits_with_details(limit=limit, offset=offset)
    total = store.count_hits()
    return PaginatedHitsResponse(
        items=[_hit_response(h) for h in hits],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/eval/observations", response_model=PaginatedEvalObservationsResponse)
def list_eval_observations(
    request: Request,
    stage: Optional[str] = None,
    source_key: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    rows = assembly.store().list_eval_observations(
        stage=stage,
        source_key=source_key,
        limit=limit,
        offset=offset,
    )
    return PaginatedEvalObservationsResponse(
        items=[EvalObservationResponse(**row) for row in rows],
        offset=offset,
        limit=limit,
    )


@router.post(
    "/eval/observations/{observation_id}/feedback",
    response_model=EvalFeedbackResponse,
)
def post_eval_observation_feedback(
    observation_id: int,
    body: EvalFeedbackRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    try:
        row = assembly.store().upsert_eval_feedback(
            observation_id=observation_id,
            user=user.username,
            label=body.label,
            note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return EvalFeedbackResponse(**row)


# --- LLM telemetry read aliases (PRD path: /watch/llm/*) ---


@router.get("/llm/metrics")
def get_watch_llm_metrics(
    request: Request,
    granularity: str = "hour",
    since: Optional[str] = None,
    until: Optional[str] = None,
    user: User = Depends(_read_dep),
):
    telemetry = getattr(request.app.state, "llm_telemetry", None)
    if telemetry is None:
        raise HTTPException(status_code=503, detail="LLM telemetry not initialized")
    try:
        buckets = telemetry.aggregate(granularity=granularity, since=since, until=until)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "granularity": granularity,
        "buckets": [b.__dict__ for b in buckets],
    }


@router.get("/llm/recent")
def get_watch_llm_recent(
    request: Request,
    limit: int = 50,
    user: User = Depends(_read_dep),
):
    telemetry = getattr(request.app.state, "llm_telemetry", None)
    if telemetry is None:
        raise HTTPException(status_code=503, detail="LLM telemetry not initialized")
    return {"entries": [entry.__dict__ for entry in telemetry.list_recent(limit=limit)]}


@router.get("/push/log")
def get_watch_push_log(
    request: Request,
    channel: Optional[str] = None,
    since: Optional[str] = None,
    limit: int = 50,
    user: User = Depends(_read_dep),
):
    push_log = getattr(request.app.state, "push_log", None)
    if push_log is None:
        raise HTTPException(status_code=503, detail="Push log not initialized")
    return {
        "entries": [
            entry.__dict__
            for entry in push_log.list_recent(channel=channel, since=since, limit=limit)
        ]
    }


# --- Hit details + feedback (#4) ---


class HitDetail(BaseModel):
    id: int
    rule_name: str
    rule_hash: str
    topic_id: int
    source_key: str
    title: str
    url: str
    author: str
    excerpt: str
    first_seen_at: str
    last_seen_at: str
    status: str
    notified_at: Optional[str] = None
    score: float
    # ``reasons`` is stored as a flat ``list[str]`` (post-render lines)
    # by ``bulk_record_hits``. Structured per-matcher reasons live in
    # the rule engine's ``ItemScore.reasons`` but are not persisted in
    # the hit row today; future schema bump can swap this to dicts.
    reasons: list[str]
    judge_status: Optional[str] = None
    judge_confidence: Optional[float] = None
    judge_reason: Optional[str] = None
    item: dict = Field(default_factory=dict)
    push_history: list[dict] = Field(default_factory=list)
    feedback: list[dict] = Field(default_factory=list)


class HitFeedbackRequest(BaseModel):
    label: str
    note: Optional[str] = None


class HitFeedbackResponse(BaseModel):
    hit_id: int
    user: str
    label: str
    note: Optional[str] = None
    created_at: Optional[str] = None


@router.get("/hits/{hit_id}", response_model=HitDetail)
def get_hit_detail(
    hit_id: int,
    request: Request,
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    detail = assembly.store().get_hit_detail(hit_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Hit {hit_id} not found")
    detail["item"] = {
        "topic_id": detail["topic_id"],
        "source_key": detail["source_key"],
        "title": detail["title"],
        "url": detail["url"],
        "author": detail["author"],
        "excerpt": detail["excerpt"],
    }
    push_log = getattr(request.app.state, "push_log", None)
    if push_log is not None:
        detail["push_history"] = [
            entry.__dict__ for entry in push_log.list_recent(limit=50)
            if entry.hit_id == hit_id
        ]
    detail["feedback"] = assembly.store().list_hit_feedback(hit_id)
    return HitDetail(**detail)


@router.post("/hits/{hit_id}/feedback", response_model=HitFeedbackResponse)
def post_hit_feedback(
    hit_id: int,
    body: HitFeedbackRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    if body.label not in ("good", "bad"):
        raise HTTPException(status_code=422, detail="label must be 'good' or 'bad'")
    assembly = _get_assembly(request)
    store = assembly.store()
    if store.get_hit_detail(hit_id) is None:
        raise HTTPException(status_code=404, detail=f"Hit {hit_id} not found")
    try:
        row = store.upsert_hit_feedback(
            hit_id=hit_id, user=user.username, label=body.label, note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return HitFeedbackResponse(**row)


@router.get("/hits/{hit_id}/feedback", response_model=list[HitFeedbackResponse])
def get_hit_feedback(
    hit_id: int,
    request: Request,
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    return [HitFeedbackResponse(**f) for f in assembly.store().list_hit_feedback(hit_id)]


@router.post("/hits/{hit_id}/skip", status_code=200)
def skip_hit(
    hit_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    ok = assembly.store().mark_hit_skipped(hit_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Hit {hit_id} not found")
    return {"id": hit_id, "status": "skipped"}


@router.post("/hits/{hit_id}/repush", status_code=200)
def repush_hit(
    hit_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    ok = assembly.store().mark_hit_pending(hit_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Hit {hit_id} not found")
    return {"id": hit_id, "status": "pending"}


@router.get("/logs", response_model=list[LogEntry])
def list_logs(
    request: Request,
    limit: int = 100,
    user: User = Depends(_read_dep),
):
    """Return recent watch log entries from the in-memory log buffer."""
    from web_admin._log_buffer import get_recent_logs
    entries = get_recent_logs(limit=limit)
    return [LogEntry(**e) for e in entries]


@router.get("/summary", response_model=list[RuleSummaryResponse])
def get_summary(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    summaries = assembly.store().list_rule_summaries()
    return [
        RuleSummaryResponse(
            name=s.rule_name,
            enabled=s.enabled,
            hit_count=s.hits_total,
            last_hit_at=s.last_seen_at.isoformat() if s.last_seen_at else None,
        )
        for s in summaries
    ]


@router.get("/export", response_model=ExportResponse)
def export_rules(request: Request, user: User = Depends(_read_dep)):
    from content_watch.rule_io import export_rules_payload

    assembly = _get_assembly(request)
    rules = assembly.store().list_rules()
    payload = export_rules_payload(rules)
    return ExportResponse(version=payload["version"], rules=payload["rules"])


@router.post("/import", status_code=200)
def import_rules(body: ImportRequest, request: Request, user: User = Depends(_write_dep)):
    from content_watch.rule_io import rules_from_export_payload

    assembly = _get_assembly(request)
    store = assembly.store()
    parsed = rules_from_export_payload(body.rules)
    for rule in parsed:
        store.upsert_rule(rule)
    return {"imported": len(parsed)}
