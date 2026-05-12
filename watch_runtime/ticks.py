"""Scan + push tick implementations shared between GUI and Web Admin.

Extracted from ``linux_do_gui._watch_scan_tick`` / ``_watch_push_tick``
so any entry point can drive the watch loop. The ticks mutate the
store (rules/items/hits/runs) and update the caller-supplied
:class:`WatchService` telemetry. They do not touch the GUI.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping, Optional

from content_watch.semantic import SemanticVerdict
from content_watch.store import WatchStore

logger = logging.getLogger(__name__)

# Callable returning the current :class:`WatchService` (or ``None``
# before start). Indirected so a listener added *after* the service is
# constructed still sees telemetry updates.
ServiceProvider = Callable[[], Optional[Any]]

# Optional hook exposed so the GUI can tick a "log every fetched title"
# debug button. Pure read — returning ``True`` will cause the scan to
# emit an extra log line per source.
DebugTitlesProvider = Callable[[], bool]


async def run_scan_tick(
    *,
    runtime: Mapping[str, Any],
    store: WatchStore,
    service_provider: ServiceProvider,
    debug_titles: DebugTitlesProvider = lambda: False,
) -> None:
    """Run a single scan tick.

    Scans each configured source, enriches candidates through the
    pipeline, filters via dedup, optionally runs a batch LLM judge,
    persists hits, and dispatches instant pushes for survivors. Per-
    source errors are collected and raised at the end so the watch
    service records the failure without aborting the remaining
    sources.

    Contract matches the legacy GUI tick implementation so tests that
    patched the GUI method continue to work when pointed at this one.
    """
    # Local imports so this module can be imported without pulling all
    # of content_watch on to the import graph when it is not needed.
    from content_watch.dedup import should_dispatch
    from content_watch.explain import reason_lines

    if store is None:
        raise RuntimeError("内容监控存储未初始化（请检查 DB_PATH 配置）")

    sources = runtime["parse_sources"](runtime["sources_raw"])
    if not sources:
        logger.info("watch scan: no sources configured; skipping")
        return

    rules = store.list_rules(enabled_only=True)
    errors: list[str] = []
    service = service_provider()

    # --- Experiment snapshot (B1) ---
    # Feature flag check: if WATCH_EXPERIMENTS_ENABLED is off, skip entirely
    # (no extra DB query). When on, snapshot running experiments once per tick.
    _exp_map: dict | None = None
    _exp_service: Any = None
    _exp_seed: int = 0
    exp_service_factory = runtime.get("experiment_service")
    if exp_service_factory is not None:
        try:
            _exp_service = exp_service_factory()
            if _exp_service is not None:
                _exp_map = _exp_service.snapshot_running_rules()
                _exp_seed = int(runtime.get("experiment_split_seed", 0))
                if not _exp_map:
                    _exp_map = None  # empty → skip per-hit checks
        except Exception as exc:  # noqa: BLE001 - fail-open
            logger.warning("watch scan: experiment snapshot failed; disabling for this tick (%s)", exc)
            _exp_map = None
            _exp_service = None
    # --- End experiment snapshot ---
    debug_titles_enabled = False
    try:
        debug_titles_enabled = bool(debug_titles())
    except Exception:  # noqa: BLE001 — UI-side hook must never break scan
        logger.debug("watch scan: debug_titles hook raised; ignoring")

    logger.info(
        "watch scan: start (%d source(s), %d enabled rule(s))",
        len(sources),
        len(rules),
    )

    source_intervals = runtime.get("source_intervals") or {}
    for source in sources:
        if not _source_due(store, source, source_intervals):
            logger.info(
                "watch scan: source %s skipped; interval not due",
                getattr(source, "key", "<unknown>"),
            )
            continue
        scan_result = await runtime["scanner"].scan(source, rules)
        run_at = datetime.now(tz=timezone.utc)
        hit_count = 0
        notify_count = 0

        if scan_result.error:
            try:
                store.record_run(
                    runtime["watch_run_cls"](
                        run_at=run_at,
                        source_key=source.key,
                        collector=scan_result.collector_kind,
                        fetched_count=len(scan_result.fetched),
                        hit_count=0,
                        notify_count=0,
                        error=scan_result.error,
                    )
                )
            except Exception:
                logger.exception("watch scan: failed to record error run")
            errors.append(f"{source.key}: {scan_result.error}")
            continue

        if debug_titles_enabled:
            fetched_titles = [
                title
                for title in (
                    (getattr(item, "title", "") or "").strip()
                    for item in scan_result.fetched
                )
                if title
            ]
            logger.info(
                "watch scan: source %s fetched titles (%d)=%s",
                source.key,
                len(fetched_titles),
                fetched_titles,
            )

        try:
            collector = runtime["dispatcher"].get_collector(source)
            # Phase A: enrich (pure scoring, no LLM)
            pipeline_result = await runtime["pipeline"].enrich(
                scan_result.candidates,
                rules,
                collector=collector,
            )
            # Phase B: dedup — split into dispatchable vs suppressed
            dedup_hit_pairs: list = []
            for enriched_hit in pipeline_result.hits:
                verdicts = runtime["dedup"].evaluate(
                    enriched_hit.item,
                    rules,
                )
                if any(should_dispatch(v) for v in verdicts):
                    dedup_hit_pairs.append((enriched_hit, verdicts))
                else:
                    for v in verdicts:
                        runtime["dedup"].register(v)

            # Phase C: batch LLM judge (NEW/REFRESH only)
            sem_judge = runtime.get("semantic_judge")
            sem_verdicts: dict = {}
            if sem_judge is not None and dedup_hit_pairs:
                batch_size = max(
                    1, int(runtime["watch_settings"].llm_batch_size)
                )
                # Marginal-only filter: auto-approve/reject items outside band
                marginal_only = bool(runtime.get("marginal_only", False))
                marginal_band = float(runtime.get("marginal_band", 2.0))
                relevance_threshold = float(runtime.get("relevance_threshold", 0.0))
                if marginal_only:
                    filtered_pairs = []
                    for hit, verdicts in dedup_hit_pairs:
                        score_val = hit.second_pass.total_score
                        if score_val > relevance_threshold + marginal_band:
                            sem_verdicts[hit.item.topic_id] = _auto_verdict(True, "above marginal band")
                        elif score_val < relevance_threshold - marginal_band:
                            sem_verdicts[hit.item.topic_id] = _auto_verdict(False, "below marginal band")
                        else:
                            filtered_pairs.append((hit, verdicts))
                    dedup_hit_pairs_for_llm = filtered_pairs
                else:
                    dedup_hit_pairs_for_llm = dedup_hit_pairs
                try:
                    for chunk_start in range(0, len(dedup_hit_pairs_for_llm), batch_size):
                        chunk = dedup_hit_pairs_for_llm[chunk_start : chunk_start + batch_size]
                        batch_input = [
                            (h.item, h.content, h.second_pass) for h, _ in chunk
                        ]
                        sem_verdicts.update(await sem_judge.batch_judge(batch_input))
                except Exception as exc:  # noqa: BLE001 - LLM fail-open
                    logger.warning(
                        "watch scan: semantic batch judge failed; fail-open (%s)",
                        exc,
                    )
                    sem_verdicts = {}
                for hit, verdicts in dedup_hit_pairs:
                    sv = sem_verdicts.get(hit.item.topic_id)
                    if sv is not None and not sv.approved:
                        reason = sv.reason if sv is not None else "no verdict"
                        logger.info(
                            "watch scan: topic %s rejected by LLM (%s)",
                            hit.item.topic_id,
                            reason,
                        )

            # Phase D: persist + dispatch
            for enriched_hit, verdicts in dedup_hit_pairs:
                reasons = tuple(reason_lines(enriched_hit.second_pass))
                item_id = store.upsert_item(enriched_hit.item)
                semantic_verdict = sem_verdicts.get(enriched_hit.item.topic_id)
                semantic_approved = (
                    semantic_verdict is None or bool(semantic_verdict.approved)
                )
                hit_status = "pending" if semantic_approved else "skipped"
                hit_count += len(verdicts)
                for verdict in verdicts:
                    hit_id = store.record_hit(
                        verdict,
                        item_id=item_id,
                        score=enriched_hit.second_pass.total_score,
                        reasons=reasons,
                        status=hit_status,
                    )
                    if semantic_verdict is not None:
                        _persist_judge_status(store, hit_id, semantic_verdict)
                    # --- Experiment tracking (B1) ---
                    # When experiments are enabled, record exposure + hit variant.
                    # Performance: per-tick snapshot query + INSERT OR IGNORE per hit;
                    # minute-level tick interval makes this negligible.
                    if _exp_map is not None:
                        _record_experiment_hit(
                            _exp_service, _exp_map, _exp_seed,
                            verdict, enriched_hit, hit_id, source,
                        )
                    # --- End experiment tracking ---
                    if semantic_approved and should_dispatch(verdict):
                        outcome = runtime["push_strategy"].dispatch_one(
                            hit_id=hit_id,
                            item=enriched_hit.item,
                            score=enriched_hit.second_pass.total_score,
                            reasons=reasons,
                        )
                        notify_count += outcome.total_pushed
                    elif not semantic_approved:
                        logger.debug(
                            "watch scan: skipped LLM-rejected topic_id=%s rule=%s key=%s",
                            enriched_hit.item.topic_id,
                            verdict.rule.name,
                            verdict.dedup_key,
                        )
                    else:
                        logger.debug(
                            "watch scan: suppressed duplicate topic_id=%s rule=%s key=%s",
                            enriched_hit.item.topic_id,
                            verdict.rule.name,
                            verdict.dedup_key,
                        )
                    runtime["dedup"].register(verdict)

            if pipeline_result.failed_topic_ids:
                logger.warning(
                    "watch scan: source %s had %d topic fetch failure(s)",
                    source.key,
                    len(pipeline_result.failed_topic_ids),
                )

            store.record_run(
                runtime["watch_run_cls"](
                    run_at=run_at,
                    source_key=source.key,
                    collector=scan_result.collector_kind,
                    fetched_count=len(scan_result.fetched),
                    hit_count=hit_count,
                    notify_count=notify_count,
                )
            )
        except Exception as exc:  # noqa: BLE001 — per-source isolation
            logger.exception("watch scan: source %s failed", source.key)
            errors.append(f"{source.key}: {exc}")
            try:
                store.record_run(
                    runtime["watch_run_cls"](
                        run_at=run_at,
                        source_key=source.key,
                        collector=scan_result.collector_kind,
                        fetched_count=len(scan_result.fetched),
                        hit_count=0,
                        notify_count=0,
                        error=str(exc),
                    )
                )
            except Exception:
                logger.exception("watch scan: failed to record failed run")
        finally:
            summary = None
            try:
                summary = store.summarize_status()
                service = service_provider()
                if service is not None:
                    service.update_telemetry(
                        current_source=source.key,
                        hits_total=summary.hits_total,
                        pending_count=summary.pending_count,
                    )
            except Exception:
                logger.exception("watch scan: telemetry refresh failed")
            logger.info(
                "watch scan: source %s done (collector=%s, fetched=%d, candidates=%d, hits=%d, pushed=%d, pending=%d)",
                source.key,
                scan_result.collector_kind,
                len(scan_result.fetched),
                len(scan_result.candidates),
                hit_count,
                notify_count,
                summary.pending_count if summary is not None else -1,
            )

    if errors:
        raise RuntimeError("; ".join(errors))


def _auto_verdict(approved: bool, reason: str) -> SemanticVerdict:
    """Create a SemanticVerdict for marginal-band auto-decisions."""
    return SemanticVerdict(approved=approved, confidence=1.0, reason=reason)


def _semantic_status(verdict: Any) -> str:
    reason = (getattr(verdict, "reason", "") or "").lower()
    if "no content" in reason or "no full content" in reason:
        return "skipped_no_content"
    if (
        "unavailable" in reason
        or "fail-open" in reason
        or "non-array" in reason
        or "malformed" in reason
        or "not in batch response" in reason
    ):
        if "timeout" in reason:
            return "fail_open_timeout"
        if "parse" in reason or "json" in reason or "non-array" in reason:
            return "fail_open_parse"
        if "api" in reason or "http" in reason:
            return "fail_open_api_error"
        return "fail_open_unknown"
    return "approved" if bool(getattr(verdict, "approved", False)) else "rejected"


def _persist_judge_status(store: WatchStore, hit_id: int, verdict: Any) -> None:
    """Persist semantic judge metadata without breaking the watch tick."""
    try:
        store.set_hit_judge_status(
            hit_id,
            status=_semantic_status(verdict),
            confidence=verdict.confidence,
            reason=verdict.reason,
        )
    except Exception as exc:  # noqa: BLE001 - observability is fail-open
        logger.warning(
            "watch scan: failed to persist semantic judge status for hit_id=%s; continuing (%s)",
            hit_id,
            exc,
        )


def _source_due(store: WatchStore, source: Any, interval_map: Mapping[str, int]) -> bool:
    """Return whether ``source`` should run in this tick.

    Only explicit per-source intervals from schema-v2 config are
    enforced. Legacy/raw sources have no entry in ``interval_map`` and
    keep the existing global tick behavior.
    """
    key = getattr(source, "key", None)
    if not key or key not in interval_map:
        return True
    try:
        interval = int(interval_map[key])
    except (TypeError, ValueError):
        return True
    if interval < 1:
        return True
    try:
        recent = store.list_recent_runs(source_key=str(key), limit=1)
    except Exception as exc:  # noqa: BLE001 - health query must not block scans
        logger.debug("watch scan: source interval check failed for %s: %s", key, exc)
        return True
    if not recent:
        return True
    last_run_at = _coerce_datetime(getattr(recent[0], "run_at", None))
    if last_run_at is None:
        return True
    return datetime.now(tz=timezone.utc) - last_run_at >= timedelta(minutes=interval)


def _coerce_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def run_push_tick(
    *,
    runtime: Mapping[str, Any],
    store: WatchStore,
    service_provider: ServiceProvider,
) -> None:
    """Run a single batch-push tick.

    Drains pending hits through the push strategy and refreshes
    telemetry. Mirrors the legacy GUI implementation: the tick raises
    when the dispatcher reports failures so the service records the
    error.
    """
    if store is None:
        raise RuntimeError("内容监控存储未初始化（请检查 DB_PATH 配置）")

    outcome = runtime["push_strategy"].dispatch_pending()
    try:
        summary = store.summarize_status()
        service = service_provider()
        if service is not None:
            service.update_telemetry(
                hits_total=summary.hits_total,
                pending_count=summary.pending_count,
            )
        logger.info(
            "watch push: dispatched=%d failed=%d pending=%d",
            outcome.total_pushed,
            outcome.total_failed,
            summary.pending_count,
        )
    except Exception:
        logger.exception("watch push: telemetry refresh failed")

    if outcome.total_failed > 0:
        raise RuntimeError(
            f"watch batch push failed for {outcome.total_failed} hit(s)"
        )


def _record_experiment_hit(
    exp_service: Any,
    exp_map: dict,
    seed: int,
    verdict: Any,
    enriched_hit: Any,
    hit_id: int,
    source: Any,
) -> None:
    """Record experiment exposure + hit variant. Fail-open on any error."""
    rule_name = getattr(verdict.rule, "name", None) if hasattr(verdict, "rule") else None
    if not rule_name or rule_name not in exp_map:
        return
    experiments = exp_map[rule_name]
    if not experiments:
        return
    # Take first by id (defensive; MAX_PER_RULE=1 means only one)
    exp = experiments[0]
    try:
        topic_id = enriched_hit.item.topic_id
        source_key = getattr(source, "key", "") or enriched_hit.item.source_key
        variant = exp_service.pick_variant(
            exp.id, exp.traffic_split, topic_id, source_key, seed=seed
        )
        exp_service.record_exposure(exp.id, variant, topic_id, source_key)
        exp_service.record_hit_variant(hit_id, exp.id, variant)
    except Exception as exc:  # noqa: BLE001 - experiment tracking is fail-open
        logger.warning(
            "watch scan: experiment tracking failed for hit_id=%s exp_id=%s (%s)",
            hit_id, exp.id, exc,
        )


__all__ = ["run_scan_tick", "run_push_tick"]
