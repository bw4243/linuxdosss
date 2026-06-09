"""Read-only Web Monitor operator console read models."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class OperatorEvent:
    id: str
    at: str
    kind: str
    source_key: str | None
    status: str
    title: str
    detail: str
    target_type: str
    target_id: int | str | None
    url: str | None = None


def operator_event_payload(event: OperatorEvent) -> dict[str, Any]:
    return asdict(event)


def build_operator_events(
    *,
    store: Any,
    push_log: Any | None = None,
    repo_root: Path | None = None,
    limit: int = 50,
    kind: str | None = None,
    source_key: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    gate_settings = _get_cdkey_settings(store)
    events: list[OperatorEvent] = []
    events.extend(_keyword_scan_events(store))
    events.extend(_keyword_push_events(push_log))
    events.extend(_cdkey_scan_events(store))
    events.extend(_cdkey_push_events(store))
    events.extend(_cdkey_claim_events(store))
    events.append(
        _cdkey_gate_event(
            repo_root or Path(__file__).resolve().parents[2],
            gate_settings,
        )
    )

    filtered = [
        event
        for event in events
        if (kind is None or event.kind == kind)
        and (source_key is None or event.source_key == source_key)
        and (status is None or event.status == status)
    ]
    filtered.sort(key=lambda event: (_event_sort_at(event.at), event.id), reverse=True)
    return [operator_event_payload(event) for event in filtered[: max(0, int(limit))]]


def _keyword_scan_events(store: Any) -> Iterable[OperatorEvent]:
    try:
        runs = store.list_recent_runs(limit=50)
    except Exception as exc:  # noqa: BLE001 - diagnostic feed should degrade
        return [_source_error_event("keyword_runs", str(exc))]

    events: list[OperatorEvent] = []
    for run in runs:
        at = _coerce_iso(getattr(run, "run_at", None))
        source = getattr(run, "source_key", None)
        error = getattr(run, "error", None)
        hit_count = int(getattr(run, "hit_count", 0) or 0)
        fetched_count = int(getattr(run, "fetched_count", 0) or 0)
        notify_count = int(getattr(run, "notify_count", 0) or 0)
        events.append(
            OperatorEvent(
                id=f"keyword_scan:{at}:{source or 'unknown'}",
                at=at,
                kind="keyword_scan",
                source_key=source,
                status="error" if error else "ok",
                title=f"Keyword scan {source or 'unknown'}",
                detail=(
                    str(error)
                    if error
                    else f"fetched={fetched_count}, hits={hit_count}, notified={notify_count}"
                ),
                target_type="none",
                target_id=None,
            )
        )
    return events


def _keyword_push_events(push_log: Any | None) -> Iterable[OperatorEvent]:
    if push_log is None:
        return []
    try:
        rows = push_log.list_recent(limit=50)
    except Exception as exc:  # noqa: BLE001
        return [_source_error_event("push_log", str(exc))]

    events: list[OperatorEvent] = []
    for row in rows:
        hit_id = getattr(row, "hit_id", None)
        if hit_id is None:
            continue
        at = str(getattr(row, "timestamp", ""))
        status = "ok" if getattr(row, "status", None) == "delivered" else "error"
        channel = str(getattr(row, "channel", "") or "unknown")
        title = str(getattr(row, "payload_title", "") or "Keyword push")
        error = getattr(row, "error", None)
        events.append(
            OperatorEvent(
                id=f"keyword_push:{getattr(row, 'id', hit_id)}",
                at=at,
                kind="keyword_push",
                source_key=None,
                status=status,
                title=title,
                detail=str(error) if error else f"channel={channel}",
                target_type="hit",
                target_id=int(hit_id),
            )
        )
    return events


def _cdkey_scan_events(store: Any) -> Iterable[OperatorEvent]:
    try:
        runs = store.list_recent_cdkey_runs(limit=50)
    except Exception as exc:  # noqa: BLE001
        return [_source_error_event("cdkey_runs", str(exc))]

    events: list[OperatorEvent] = []
    for run in runs:
        at = str(run.get("run_at") or "")
        source = run.get("source_key")
        error = run.get("error")
        events.append(
            OperatorEvent(
                id=f"cdkey_scan:{at}:{source or 'unknown'}",
                at=at,
                kind="cdkey_scan",
                source_key=source,
                status="error" if error else "ok",
                title=f"CDKey scan {source or 'unknown'}",
                detail=(
                    str(error)
                    if error
                    else (
                        f"candidates={int(run.get('candidate_count') or 0)}, "
                        f"detected={int(run.get('detected_count') or 0)}, "
                        f"pushed={int(run.get('pushed_count') or 0)}, "
                        f"claimed={int(run.get('claimed_count') or 0)}"
                    )
                ),
                target_type="cdkey_run",
                target_id=run.get("task_key"),
            )
        )
    return events


def _cdkey_push_events(store: Any) -> Iterable[OperatorEvent]:
    try:
        rows = store.list_cdkey_detections(limit=50)
    except Exception as exc:  # noqa: BLE001
        return [_source_error_event("cdkey_pushes", str(exc))]

    events: list[OperatorEvent] = []
    for row in rows:
        push_status = str(row.get("push_status") or "")
        if push_status not in {"pushed", "push_failed"}:
            continue
        detection_id = row.get("id")
        error = row.get("error")
        events.append(
            OperatorEvent(
                id=f"cdkey_push:{detection_id}",
                at=str(
                    row.get("pushed_at")
                    or row.get("updated_at")
                    or row.get("last_seen_at")
                    or ""
                ),
                kind="cdkey_push",
                source_key=row.get("source_key"),
                status="error" if push_status == "push_failed" else "ok",
                title=f"CDKey push {row.get('topic_title') or row.get('receive_uuid') or detection_id}",
                detail=str(error or push_status),
                target_type="cdkey_detection",
                target_id=detection_id,
                url=row.get("topic_url") or row.get("receive_url"),
            )
        )
    return events


def _cdkey_claim_events(store: Any) -> Iterable[OperatorEvent]:
    try:
        rows = store.list_recent_cdkey_claim_events(limit=50)
    except Exception as exc:  # noqa: BLE001
        return [_source_error_event("cdkey_claim_events", str(exc))]

    events: list[OperatorEvent] = []
    for row in rows:
        event_id = row.get("id")
        event_type = str(row.get("event_type") or "claim")
        raw_status = str(row.get("status") or event_type)
        topic_title = row.get("topic_title")
        summary = row.get("summary")
        events.append(
            OperatorEvent(
                id=f"cdkey_claim:{event_id}",
                at=str(row.get("event_at") or ""),
                kind="cdkey_claim",
                source_key=row.get("source_key"),
                status=_claim_status(raw_status),
                title=f"CDKey claim {event_type}",
                detail=str(summary or topic_title or raw_status),
                target_type="claim_event",
                target_id=event_id,
                url=row.get("topic_url") or row.get("receive_url"),
            )
        )
    return events


def cdkey_gate_summary(repo_root: Path, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        from scripts.check_cdkey_auto_claim_gate import evaluate_gate

        gate = evaluate_gate(repo_root, default_settings=settings)
    except Exception as exc:  # noqa: BLE001
        return {
            "decision": "no_go",
            "has_live_har": False,
            "auto_claim_default_enabled": False,
            "error": f"gate evaluation failed: {exc}",
        }
    return {
        "decision": str(gate.get("decision") or "no_go"),
        "has_live_har": bool(gate.get("has_live_har")),
        "auto_claim_default_enabled": bool(gate.get("auto_claim_default_enabled")),
    }


def _cdkey_gate_event(repo_root: Path, settings: dict[str, Any] | None) -> OperatorEvent:
    gate = cdkey_gate_summary(repo_root, settings)
    decision = str(gate.get("decision") or "no_go")
    unsafe_default = bool(gate.get("auto_claim_default_enabled"))
    status = "ok" if decision == "go" and not unsafe_default else "blocked"
    detail = str(gate.get("error") or (
        f"decision={decision}, live_har={bool(gate.get('has_live_har'))}, "
        f"auto_claim_default={unsafe_default}"
    ))
    return OperatorEvent(
        id="cdkey_gate:current",
        at="1970-01-01T00:00:00+00:00",
        kind="cdkey_gate",
        source_key=None,
        status=status,
        title=f"CDKey gate {decision}",
        detail=detail,
        target_type="none",
        target_id=None,
    )


def _source_error_event(source: str, detail: str) -> OperatorEvent:
    return OperatorEvent(
        id=f"error:{source}",
        at=datetime.now(tz=timezone.utc).isoformat(),
        kind="error",
        source_key=None,
        status="error",
        title=f"Operator feed source failed: {source}",
        detail=detail,
        target_type="none",
        target_id=None,
    )


def _claim_status(raw_status: str) -> str:
    lowered = raw_status.lower()
    if "blocked" in lowered or "risk" in lowered:
        return "blocked"
    if "fail" in lowered or "error" in lowered:
        return "error"
    if lowered in {"claimed", "success", "succeeded"}:
        return "ok"
    if lowered in {"queued", "claim_pending", "pending"}:
        return "warning"
    if lowered in {
        "duplicate_or_already_claimed",
        "expired_or_unavailable",
        "already_claimed",
        "unavailable",
        "expired",
    }:
        return "warning"
    return "unknown"


def _get_cdkey_settings(store: Any) -> dict[str, Any] | None:
    try:
        settings = store.get_cdkey_settings()
    except Exception:  # noqa: BLE001
        return None
    return settings if isinstance(settings, dict) else None


def _coerce_iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if value:
        return str(value)
    return "1970-01-01T00:00:00+00:00"


def _event_sort_at(value: str) -> datetime:
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed
    except Exception:  # noqa: BLE001
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
