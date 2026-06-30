"""CDKey monitor ticks shared by GUI and Web Admin runtime."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from content_watch.cdkey import (
    CDKeyDetection,
    extract_api_key_tokens,
    extract_cdkey_links,
    is_cdkey_candidate_text,
)
from content_watch.cdkey_claim import should_attempt_claim
from content_watch.notifier import (
    render_cdkey_claim_payload,
    render_cdkey_detection_payload,
)

logger = logging.getLogger(__name__)


async def run_cdkey_scan_tick(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    now: datetime | None = None,
) -> None:
    """Run one Stage 1 CDKey detection scan.

    The scan has its own settings and per-source due checks, but reuses
    the watch runtime dispatcher, collectors, and notifier.
    """

    settings = store.get_cdkey_settings()
    if not settings.get("enabled", False):
        logger.info("cdkey scan: disabled; skipping")
        return

    anchor = now or datetime.now(tz=timezone.utc)
    sources = runtime["parse_sources"](settings.get("sources") or "latest")
    if not sources:
        logger.info("cdkey scan: no sources configured; skipping")
        return

    interval = int(settings.get("scan_interval_minutes", 2) or 2)
    for source in sources:
        source_key = getattr(source, "key", "")
        if not store.is_cdkey_source_due(
            source_key,
            interval_minutes=interval,
            now=anchor,
        ):
            logger.info("cdkey scan: source %s skipped; interval not due", source_key)
            continue
        await _scan_source(
            runtime=runtime,
            store=store,
            source=source,
            settings=settings,
            now=anchor,
        )


async def run_cdkey_claim_tick(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    now: datetime | None = None,
) -> None:
    """Run one Stage 2 CDKey auto-claim pass over persisted detections."""

    settings = store.get_cdkey_settings()
    anchor = now or datetime.now(tz=timezone.utc)
    executor = runtime.get("cdkey_claim_executor")
    if executor is None:
        logger.info("cdkey claim: executor unavailable; skipping")
        return
    if (
        not settings.get("enabled", False)
        or settings.get("mode") != "auto_claim"
        or not settings.get("risk_acknowledged", False)
    ):
        logger.info("cdkey claim: disabled by settings; skipping")
        return

    sleep = runtime.get("cdkey_claim_sleep", asyncio.sleep)
    random_uniform = runtime.get("cdkey_claim_random_uniform", random.uniform)
    delay_min = float(settings.get("claim_delay_seconds_min", 0) or 0)
    delay_max = float(settings.get("claim_delay_seconds_max", delay_min) or delay_min)
    failure_cooldown = timedelta(
        minutes=int(settings.get("claim_failure_cooldown_minutes", 0) or 0)
    )
    claimed_today = store.count_cdkey_claimed_today(now=anchor)
    attempted_count = 0
    claimed_count = 0
    error: str | None = None

    try:
        for detection_id in store.drain_cdkey_manual_claims(limit=20):
            detection = store.get_cdkey_detection(detection_id)
            if detection is None:
                continue
            if _claim_failed_within_cooldown(
                store=store,
                detection=detection,
                now=anchor,
                cooldown=failure_cooldown,
            ):
                continue
            decision = should_attempt_claim(
                settings=settings,
                detection=detection,
                claimed_today=claimed_today,
                now=anchor,
            )
            if not decision.allowed:
                continue
            status, _summary = await _attempt_claim(
                runtime=runtime,
                store=store,
                detection=detection,
                now=anchor,
                sleep=sleep,
                random_uniform=random_uniform,
                delay_min=delay_min,
                delay_max=delay_max,
                source="manual",
            )
            attempted_count += 1
            if status == "claimed":
                claimed_today += 1
                claimed_count += 1
            if status == "blocked_by_risk_control":
                _record_risk_stop(store=store, detection=detection, now=anchor)
                logger.warning("cdkey claim: stopping current run after risk-control block")
                return

        for detection in store.list_cdkey_detections(limit=50, offset=0):
            if _claim_failed_within_cooldown(
                store=store,
                detection=detection,
                now=anchor,
                cooldown=failure_cooldown,
            ):
                continue
            decision = should_attempt_claim(
                settings=settings,
                detection=detection,
                claimed_today=claimed_today,
                now=anchor,
            )
            if not decision.allowed:
                continue

            status, _summary = await _attempt_claim(
                runtime=runtime,
                store=store,
                detection=detection,
                now=anchor,
                sleep=sleep,
                random_uniform=random_uniform,
                delay_min=delay_min,
                delay_max=delay_max,
            )
            attempted_count += 1
            if status == "claimed":
                claimed_today += 1
                claimed_count += 1
            if status == "blocked_by_risk_control":
                _record_risk_stop(store=store, detection=detection, now=anchor)
                logger.warning("cdkey claim: stopping current run after risk-control block")
                break
    except Exception as exc:  # noqa: BLE001 - persist claim tick telemetry
        error = str(exc) or exc.__class__.__name__
        raise
    finally:
        _record_claim_run(
            store=store,
            now=anchor,
            attempted_count=attempted_count,
            claimed_count=claimed_count,
            error=error,
        )


async def _scan_source(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    source: Any,
    settings: Mapping[str, Any],
    now: datetime,
) -> None:
    source_key = getattr(source, "key", "")
    collector_kind = _collector_kind(runtime, source)
    fetched_count = 0
    candidate_count = 0
    detected_count = 0
    pushed_count = 0
    error: str | None = None

    try:
        dispatcher = runtime["dispatcher"]
        items, _method, collector_kind = await dispatcher.fetch_topics(source)
        fetched_count = len(items)
        collector = dispatcher.get_collector(source)
        max_replies = getattr(runtime["watch_settings"], "max_replies_per_topic", None)
        candidates: list[tuple[Any, Any]] = []
        title_candidates = [
            item
            for item in items
            if is_cdkey_candidate_text(getattr(item, "title", ""))
            or is_cdkey_candidate_text(getattr(item, "excerpt", ""))
        ]
        candidate_count = len(title_candidates)
        seen_topic_ids = {getattr(item, "topic_id", None) for item in title_candidates}
        for item in title_candidates:
            content = await collector.fetch_topic_content(
                item.topic_id,
                max_replies=max_replies,
            )
            candidates.append((item, content))
        sample_limit = int(runtime.get("cdkey_body_sample_limit", 3) or 0)
        if sample_limit > 0:
            sampled = 0
            for item in items:
                if getattr(item, "topic_id", None) in seen_topic_ids:
                    continue
                if sampled >= sample_limit:
                    break
                content = await collector.fetch_topic_content(
                    item.topic_id,
                    max_replies=max_replies,
                )
                detections = _detections_for_item(item, content)
                if not detections:
                    sampled += 1
                    continue
                candidates.append((item, content))
                candidate_count += 1
                sampled += 1

        cooldown_hours = int(settings.get("dedup_cooldown_hours", 24) or 0)
        for item, content in candidates:
            for detection in _detections_for_item(item, content):
                detected_count += 1
                detection_id, inserted = store.upsert_cdkey_detection(
                    receive_uuid=detection.receive_uuid,
                    receive_url=detection.receive_url,
                    topic_id=item.topic_id,
                    topic_url=item.url,
                    topic_title=item.title,
                    source_key=item.source_key,
                    found_in=detection.found_in,
                    seen_at=now,
                )
                should_push = inserted or _should_push_existing_detection(
                    store=store,
                    detection_id=detection_id,
                    now=now,
                    cooldown_hours=cooldown_hours,
                )
                if should_push and _push_detection(
                    runtime=runtime,
                    store=store,
                    detection_id=detection_id,
                    detection=detection,
                    item=item,
                    found_at=now,
                    is_repeat=not inserted,
                ):
                    pushed_count += 1
    except Exception as exc:  # noqa: BLE001 - isolate source failures
        logger.exception("cdkey scan: source %s failed", source_key or "<unknown>")
        error = str(exc) or exc.__class__.__name__
        collector_kind = getattr(exc, "collector_kind", collector_kind)
    finally:
        store.record_cdkey_run(
            run_at=now,
            task_key=f"cdkey::{source_key}",
            source_key=source_key,
            collector=collector_kind,
            fetched_count=fetched_count,
            candidate_count=candidate_count,
            detected_count=detected_count,
            pushed_count=pushed_count,
            claimed_count=0,
            error=error,
        )


def _detections_for_item(item: Any, content: Any) -> tuple[CDKeyDetection, ...]:
    detections: list[CDKeyDetection] = [
        *extract_cdkey_links(getattr(item, "title", ""), found_in="title"),
        *extract_cdkey_links(getattr(item, "excerpt", ""), found_in="excerpt"),
        *extract_api_key_tokens(
            getattr(item, "title", ""),
            found_in="title",
            topic_url=getattr(item, "url", ""),
        ),
        *extract_api_key_tokens(
            getattr(item, "excerpt", ""),
            found_in="excerpt",
            topic_url=getattr(item, "url", ""),
        ),
    ]
    if content is not None:
        detections.extend(
            extract_cdkey_links(getattr(content, "title", ""), found_in="title")
        )
        detections.extend(
            extract_api_key_tokens(
                getattr(content, "title", ""),
                found_in="title",
                topic_url=getattr(item, "url", ""),
            )
        )
        # Prefer content_html (cooked HTML) for body scanning — it preserves
        # <a href> and <aside data-onebox-src> attributes that the plain-text
        # content field strips.  Fall back to plain text when HTML is absent
        # (e.g. browser-fallback path).
        body_html = getattr(content, "content_html", "") or ""
        body_text = getattr(content, "content", "") or ""
        detections.extend(
            extract_cdkey_links(body_html or body_text, found_in="body")
        )
        detections.extend(
            extract_api_key_tokens(
                body_html or body_text,
                found_in="body",
                topic_url=getattr(item, "url", ""),
            )
        )
        for reply in getattr(content, "replies", ()) or ():
            detections.extend(
                extract_cdkey_links(_reply_content(reply), found_in="reply")
            )
            detections.extend(
                extract_api_key_tokens(
                    _reply_content(reply),
                    found_in="reply",
                    topic_url=getattr(item, "url", ""),
                )
            )
    return _dedupe_detections(detections)


def _dedupe_detections(
    detections: Iterable[CDKeyDetection],
) -> tuple[CDKeyDetection, ...]:
    seen: set[str] = set()
    unique: list[CDKeyDetection] = []
    for detection in detections:
        if detection.receive_uuid in seen:
            continue
        seen.add(detection.receive_uuid)
        unique.append(detection)
    return tuple(unique)


def _reply_content(reply: Any) -> str:
    if isinstance(reply, Mapping):
        return str(reply.get("content", ""))
    return str(getattr(reply, "content", ""))


def _push_detection(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    detection_id: int,
    detection: CDKeyDetection,
    item: Any,
    found_at: datetime,
    is_repeat: bool,
) -> bool:
    payload = render_cdkey_detection_payload(
        topic_title=item.title,
        topic_url=item.url,
        receive_url=detection.receive_url,
        source_key=item.source_key,
        found_at=found_at.isoformat(),
        is_repeat=is_repeat,
    )
    try:
        result = runtime["notifier"].notify(payload)
    except Exception as exc:  # noqa: BLE001 - push failure is row state
        store.mark_cdkey_push_failed(detection_id, error=str(exc) or exc.__class__.__name__)
        return False

    if _notify_succeeded(result):
        store.mark_cdkey_pushed(detection_id, pushed_at=found_at)
        return True

    store.mark_cdkey_push_failed(detection_id, error="notifier returned no delivery")
    return False


def _notify_succeeded(result: Any) -> bool:
    any_delivered = getattr(result, "any_delivered", None)
    if any_delivered is not None:
        return bool(any_delivered) or bool(getattr(result, "all_delivered", False))
    if hasattr(result, "delivered_count"):
        return bool(getattr(result, "delivered_count", 0)) or bool(
            getattr(result, "all_delivered", False)
        )
    if hasattr(result, "all_delivered"):
        return bool(getattr(result, "all_delivered"))
    return bool(result)


def _should_push_existing_detection(
    *,
    store: Any,
    detection_id: int,
    now: datetime,
    cooldown_hours: int,
) -> bool:
    checker = getattr(store, "should_push_cdkey_detection", None)
    if checker is None:
        return False
    return bool(
        checker(
            detection_id,
            now=now,
            cooldown_hours=cooldown_hours,
        )
    )


def _record_claim_run(
    *,
    store: Any,
    now: datetime,
    attempted_count: int,
    claimed_count: int,
    error: str | None,
) -> None:
    recorder = getattr(store, "record_cdkey_run", None)
    if recorder is None:
        return
    recorder(
        run_at=now,
        task_key="cdkey::claim",
        source_key="claim",
        collector="api",
        fetched_count=int(attempted_count),
        candidate_count=int(attempted_count),
        detected_count=0,
        pushed_count=0,
        claimed_count=int(claimed_count),
        error=error,
    )


def _push_claim_result(
    *,
    runtime: Mapping[str, Any],
    detection: Mapping[str, Any],
    status: str,
    summary: str,
) -> None:
    notifier = runtime.get("notifier")
    if notifier is None:
        return
    payload = render_cdkey_claim_payload(
        topic_title=str(detection.get("topic_title", "")),
        topic_url=str(detection.get("topic_url", "")),
        receive_url=str(detection.get("receive_url", "")),
        claim_status=status,
        result_summary=summary,
    )
    try:
        notifier.notify(payload)
    except Exception:  # noqa: BLE001 - notification must not undo claim state
        logger.exception("cdkey claim: result notification failed")


def _record_claim_event(
    *,
    store: Any,
    detection: Mapping[str, Any],
    event_type: str,
    now: datetime,
    source: str,
    status: str,
    summary: str,
) -> None:
    recorder = getattr(store, "record_cdkey_claim_event", None)
    if recorder is None:
        return
    recorder(
        detection_id=int(detection["id"]),
        event_type=event_type,
        event_at=now,
        source=source,
        status=status,
        summary=summary,
    )


def _record_risk_stop(
    *,
    store: Any,
    detection: Mapping[str, Any],
    now: datetime,
) -> None:
    _record_claim_event(
        store=store,
        detection=detection,
        event_type="risk_stop",
        now=now,
        source="system",
        status="blocked_by_risk_control",
        summary="stopped current claim run after risk-control block",
    )


async def _attempt_claim(
    *,
    runtime: Mapping[str, Any],
    store: Any,
    detection: Mapping[str, Any],
    now: datetime,
    sleep: Any,
    random_uniform: Any,
    delay_min: float,
    delay_max: float,
    source: str = "auto",
) -> tuple[str, str]:
    executor = runtime["cdkey_claim_executor"]
    if delay_max > 0:
        await sleep(float(random_uniform(delay_min, delay_max)))

    detection_id = int(detection["id"])
    store.mark_cdkey_claim_status(
        detection_id,
        status="claim_pending",
        attempted_at=now,
        result_summary="attempting",
    )
    _record_claim_event(
        store=store,
        detection=detection,
        event_type="attempting",
        now=now,
        source=source,
        status="claim_pending",
        summary="attempting",
    )
    try:
        status, summary = await executor.claim(detection)
    except Exception as exc:  # noqa: BLE001 - claim outcome belongs in row state
        status, summary = "claim_failed", str(exc) or exc.__class__.__name__

    store.mark_cdkey_claim_status(
        detection_id,
        status=status,
        attempted_at=now,
        result_summary=summary,
    )
    _record_claim_event(
        store=store,
        detection=detection,
        event_type=status,
        now=now,
        source=source,
        status=status,
        summary=summary,
    )
    _push_claim_result(runtime=runtime, detection=detection, status=status, summary=summary)
    return status, summary


def _claim_failed_within_cooldown(
    *,
    store: Any,
    detection: Mapping[str, Any],
    now: datetime,
    cooldown: timedelta,
) -> bool:
    if str(detection.get("claim_status") or "") != "claim_failed":
        return False
    if cooldown <= timedelta(0):
        return False
    checker = getattr(store, "cdkey_claim_failed_within_cooldown", None)
    if checker is not None:
        return bool(checker(detection, now=now))
    attempted_at = _parse_datetime(detection.get("claim_attempted_at"))
    if attempted_at is None:
        return False
    return now - attempted_at < cooldown


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif value:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _collector_kind(runtime: Mapping[str, Any], source: Any) -> str:
    try:
        return str(getattr(runtime["dispatcher"].get_collector(source), "KIND", "api"))
    except Exception:  # noqa: BLE001 - telemetry fallback only
        return "api"


__all__ = ["run_cdkey_claim_tick", "run_cdkey_scan_tick"]
