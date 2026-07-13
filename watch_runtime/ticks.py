"""Scan + push tick implementations shared between GUI and Web Admin.

Extracted from ``linux_do_gui._watch_scan_tick`` / ``_watch_push_tick``
so any entry point can drive the watch loop. The ticks mutate the
store (rules/items/hits/runs) and update the caller-supplied
:class:`WatchService` telemetry. They do not touch the GUI.
"""

from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Callable, Mapping, Optional

from content_watch.semantic import SemanticVerdict
from content_watch.models import WatchItem
from content_watch.store import WatchStore
from watch_runtime.health import SourceHealthState, WatchHealthSnapshot

logger = logging.getLogger(__name__)

# Per-source consecutive failure counter. Tracks how many times in a row
# a source returned fetched=0 or method="failed". Reset on success.
# Module-level so it persists across tick invocations within one process.
_source_consecutive_failures: dict[str, int] = {}
_source_health_states: dict[str, SourceHealthState] = {}

# Default threshold before upgrading to WARNING. Can be overridden via
# runtime["consecutive_fail_threshold"].
_DEFAULT_CONSECUTIVE_FAIL_THRESHOLD = 3

# Callable returning the current :class:`WatchService` (or ``None``
# before start). Indirected so a listener added *after* the service is
# constructed still sees telemetry updates.
ServiceProvider = Callable[[], Optional[Any]]

# Optional hook exposed so the GUI can tick a "log every fetched title"
# debug button. Pure read — returning ``True`` will cause the scan to
# emit an extra log line per source.
DebugTitlesProvider = Callable[[], bool]


class _DryRunStoreProxy:
    """In-memory write sink for a scan tick.

    Dry-run scans should exercise the real collector/rule/pipeline/LLM
    path, but must not create pending hits or mutate persistent dedup
    history. Read methods delegate to the real store; write methods
    only update the returned summary.
    """

    def __init__(self, real_store: WatchStore) -> None:
        self._real_store = real_store
        self._next_item_id = 1
        self._next_hit_id = 1
        self.runs: list[dict[str, Any]] = []
        self.hit_count = 0
        self.notify_count = 0
        self.eval_observation_count = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real_store, name)

    def upsert_item(self, item: WatchItem) -> int:  # noqa: ARG002
        item_id = self._next_item_id
        self._next_item_id += 1
        return item_id

    def record_hit(
        self,
        verdict: Any,  # noqa: ARG002
        *,
        item_id: int,  # noqa: ARG002
        score: float = 0.0,  # noqa: ARG002
        reasons: Any = (),  # noqa: ARG002
        status: str = "pending",  # noqa: ARG002
        notified_at: Any = None,  # noqa: ARG002
    ) -> int:
        hit_id = self._next_hit_id
        self._next_hit_id += 1
        self.hit_count += 1
        return hit_id

    def record_run(self, run: Any) -> None:
        self.runs.append(
            {
                "source_key": str(getattr(run, "source_key", "")),
                "collector": str(getattr(run, "collector", "")),
                "fetched_count": int(getattr(run, "fetched_count", 0) or 0),
                "hit_count": int(getattr(run, "hit_count", 0) or 0),
                "notify_count": 0,
                "error": getattr(run, "error", None),
            }
        )

    def record_eval_observation(self, observation: Any) -> int:  # noqa: ARG002
        self.eval_observation_count += 1
        return self.eval_observation_count

    def bulk_record_eval_observations(self, observations: Any) -> list[int]:
        batch = tuple(observations)
        start = self.eval_observation_count + 1
        self.eval_observation_count += len(batch)
        return list(range(start, self.eval_observation_count + 1))

    def set_hit_judge_status(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
        return None

    def summarize_status(self) -> Any:
        return SimpleNamespace(hits_total=self.hit_count, pending_count=0)


class _DryRunPushStrategy:
    """PushStrategy stand-in that records intent but never notifies."""

    def __init__(self, summary_store: _DryRunStoreProxy) -> None:
        self._summary_store = summary_store

    def dispatch_one(
        self,
        *,
        hit_id: int,  # noqa: ARG002
        item: WatchItem,  # noqa: ARG002
        score: float,  # noqa: ARG002
        reasons: Any,  # noqa: ARG002
        notify_channels: Any = (),  # noqa: ARG002
    ) -> Any:
        return SimpleNamespace(total_pushed=0, instant_pushed=0, batch_pushed=0)

    def dispatch_pending(self, *, max_hits: int = 200) -> Any:  # noqa: ARG002
        return SimpleNamespace(total_pushed=0, instant_pushed=0, batch_pushed=0)


async def run_scan_dry_run_tick(
    *,
    runtime: Mapping[str, Any],
    store: WatchStore,
    service_provider: ServiceProvider,
    debug_titles: DebugTitlesProvider = lambda: False,
    force: bool = True,
) -> dict[str, Any]:
    """Run one isolated keyword scan tick without persistent writes or pushes."""
    dry_store = _DryRunStoreProxy(store)
    dry_runtime = dict(runtime)
    if "dedup" in dry_runtime:
        try:
            dry_runtime["dedup"] = copy.deepcopy(dry_runtime["dedup"])
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"dry-run dedup isolation failed: {exc}") from exc
    dry_runtime["push_strategy"] = _DryRunPushStrategy(dry_store)
    dry_runtime.pop("system_alert_dispatcher", None)
    if force:
        dry_runtime["source_intervals"] = {}

    try:
        await run_scan_tick(
            runtime=dry_runtime,
            store=dry_store,  # type: ignore[arg-type]
            service_provider=service_provider,
            debug_titles=debug_titles,
        )
    except RuntimeError:
        if not dry_store.runs:
            raise

    return {
        "dry_run": True,
        "runs": list(dry_store.runs),
        "hit_count": sum(int(run.get("hit_count") or 0) for run in dry_store.runs),
        "notify_count": 0,
        "eval_observation_count": dry_store.eval_observation_count,
    }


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
    from content_watch.eval_sampling import (
        observation_for_hit,
        observations_for_candidates,
        observations_for_fetched_items,
    )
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
    source_state_store = runtime.get("source_state_store")
    for source in sources:
        if source_state_store is not None and not source_state_store.may_attempt(source.key):
            logger.info("watch scan: source %s skipped; retry cooldown active", source.key)
            continue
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
            threshold = int(
                runtime.get("consecutive_fail_threshold", _DEFAULT_CONSECUTIVE_FAIL_THRESHOLD)
            )
            category = getattr(scan_result, "error_category", None) or "unknown"
            if source_state_store is not None:
                source_state_store.record_failure(source.key, category, scan_result.error, now=run_at)
            state = record_source_failure(
                source.key,
                run_at=run_at,
                category=category,
                detail=scan_result.error,
                collector=scan_result.collector_kind,
                threshold=threshold,
            )
            if state.consecutive_failures >= threshold:
                logger.warning(
                    "watch scan: source %s has %d consecutive failures "
                    "(threshold=%d) — possible cookie expiry or network issue: %s",
                    source.key,
                    state.consecutive_failures,
                    threshold,
                    scan_result.error,
                )
            alert_dispatcher = runtime.get("system_alert_dispatcher")
            if alert_dispatcher is not None:
                from .system_alerts import SystemAlertEvent

                alert_dispatcher.maybe_alert(
                    SystemAlertEvent(
                        component="source",
                        key=source.key,
                        status=state.status,
                        category=state.last_error_category,
                        detail=state.last_error_detail or "",
                        consecutive_failures=state.consecutive_failures,
                    )
                )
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
            allowlist_hit_count, allowlist_notify_count, allowlist_topic_ids = (
                _process_author_allowlist_fast_lane(
                    store=store,
                    runtime=runtime,
                    fetched_items=scan_result.fetched,
                )
            )
            hit_count += allowlist_hit_count
            notify_count += allowlist_notify_count

            normal_fetched = tuple(
                item
                for item in scan_result.fetched
                if item.topic_id not in allowlist_topic_ids
            )
            normal_candidates = tuple(
                candidate
                for candidate in scan_result.candidates
                if candidate.item.topic_id not in allowlist_topic_ids
            )

            collector = runtime["dispatcher"].get_collector(source)

            # Separate rules by matching mode
            keyword_rules = [r for r in rules if r.matching_mode == "keyword"]
            llm_first_rules = [r for r in rules if r.matching_mode == "llm_first"]

            try:
                sample_limit = int(
                    getattr(runtime["watch_settings"], "eval_sample_limit", 0) or 0
                )
                store.bulk_record_eval_observations(
                    [
                        *observations_for_fetched_items(
                            fetched=normal_fetched,
                            candidates=normal_candidates,
                            limit=sample_limit,
                        ),
                        *observations_for_candidates(normal_candidates),
                    ]
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "watch scan: failed to record eval candidate observations"
                )

            # --- Experiment pre-scoring split (B1) ---
            # Build experiment plan: split keyword rules into normal + variant jobs.
            # Each candidate is assigned to a variant BEFORE scoring so that the
            # variant's rule config (keywords, threshold) actually participates.
            experiment_assignment: dict[tuple[int, str], tuple[int, str, Any]] = {}
            effective_keyword_rules = keyword_rules
            experiment_jobs: list[dict] = []

            if _exp_map is not None and _exp_service is not None:
                try:
                    effective_keyword_rules, experiment_jobs, experiment_assignment = (
                        _build_experiment_plan(
                            exp_service=_exp_service,
                            exp_map=_exp_map,
                            seed=_exp_seed,
                            source=source,
                            fetched_items=normal_fetched,
                            watch_settings=runtime["watch_settings"],
                            keyword_rules=keyword_rules,
                        )
                    )
                except Exception as exc:  # noqa: BLE001 - fail-open
                    logger.warning(
                        "watch scan: experiment plan build failed; using live rules (%s)", exc
                    )
                    effective_keyword_rules = keyword_rules
                    experiment_jobs = []
                    experiment_assignment = {}
            # --- End experiment pre-scoring split ---

            # Phase A: enrich (pure scoring, no LLM) — effective keyword rules
            if effective_keyword_rules and normal_candidates:
                pipeline_result = await runtime["pipeline"].enrich(
                    normal_candidates,
                    effective_keyword_rules,
                    collector=collector,
                )
            else:
                pipeline_result = _empty_pipeline_result()

            # Phase A2: enrich experiment variant jobs
            for job in experiment_jobs:
                if job["candidates"]:
                    try:
                        job_result = await runtime["pipeline"].enrich(
                            job["candidates"],
                            [job["rule"]],
                            collector=collector,
                        )
                        for hit in job_result.hits:
                            topic_id = hit.item.topic_id
                            rule_name = job["rule"].name
                            experiment_assignment[(topic_id, rule_name)] = (
                                job["exp"].id, job["variant"], job["rule"]
                            )
                        pipeline_result = _merge_pipeline_results(pipeline_result, job_result)
                    except Exception as exc:  # noqa: BLE001 - fail-open
                        logger.warning(
                            "watch scan: experiment variant enrich failed for exp %s variant %s (%s)",
                            job["exp"].id, job["variant"], exc,
                        )
            # Phase B: dedup — split into dispatchable vs suppressed
            dedup_hit_pairs: list = []
            for enriched_hit in pipeline_result.hits:
                dedup_rules = _rules_for_enriched_hit(
                    enriched_hit, keyword_rules, experiment_assignment
                )
                verdicts = runtime["dedup"].evaluate(
                    enriched_hit.item,
                    dedup_rules,
                )
                if any(should_dispatch(v) for v in verdicts):
                    dedup_hit_pairs.append((enriched_hit, verdicts))
                else:
                    for v in verdicts:
                        runtime["dedup"].register(v)

            # Phase C: batch LLM judge for keyword-mode hits (NEW/REFRESH only)
            sem_judge = runtime.get("semantic_judge")
            sem_verdicts: dict[tuple[int, str], Any] = {}
            if sem_judge is not None and dedup_hit_pairs:
                batch_size = max(
                    1, int(runtime["watch_settings"].llm_batch_size)
                )
                # Marginal-only filter: auto-approve/reject items outside band
                marginal_only = bool(runtime.get("marginal_only", False))
                marginal_band = float(runtime.get("marginal_band", 2.0))
                relevance_threshold = float(runtime.get("relevance_threshold", 0.0))
                semantic_jobs_by_rule: dict[str, list[tuple[Any, Any, Any]]] = {}
                for hit, verdicts in dedup_hit_pairs:
                    for verdict in verdicts:
                        key = _semantic_key(hit.item.topic_id, verdict.rule_hash)
                        score_val = hit.second_pass.total_score
                        if marginal_only and score_val > relevance_threshold + marginal_band:
                            sem_verdicts[key] = _auto_verdict(True, "above marginal band")
                            continue
                        if marginal_only and score_val < relevance_threshold - marginal_band:
                            sem_verdicts[key] = _auto_verdict(False, "below marginal band")
                            continue
                        semantic_jobs_by_rule.setdefault(verdict.rule_hash, []).append(
                            (hit, verdict, _score_for_rule(hit.second_pass, verdict.rule.name))
                        )
                try:
                    for jobs in semantic_jobs_by_rule.values():
                        for chunk_start in range(0, len(jobs), batch_size):
                            chunk = jobs[chunk_start : chunk_start + batch_size]
                            batch_input = [
                                (h.item, h.content, score) for h, _verdict, score in chunk
                            ]
                            chunk_verdicts = await sem_judge.batch_judge(batch_input)
                            for h, verdict, _score in chunk:
                                semantic_verdict = chunk_verdicts.get(h.item.topic_id)
                                if semantic_verdict is not None:
                                    sem_verdicts[
                                        _semantic_key(h.item.topic_id, verdict.rule_hash)
                                    ] = semantic_verdict
                except Exception as exc:  # noqa: BLE001 - LLM fail-open
                    logger.warning(
                        "watch scan: semantic batch judge failed; fail-open (%s)",
                        exc,
                    )
                    sem_verdicts = {}
                for hit, verdicts in dedup_hit_pairs:
                    for verdict in verdicts:
                        sv = sem_verdicts.get(_semantic_key(hit.item.topic_id, verdict.rule_hash))
                        if sv is not None and not sv.approved:
                            reason = sv.reason if sv is not None else "no verdict"
                            logger.info(
                                "watch scan: topic %s rejected by LLM for rule %s (%s)",
                                hit.item.topic_id,
                                verdict.rule.name,
                                reason,
                            )

            # Phase C2: llm_first rules — feed candidates directly to LLM
            if sem_judge is not None and llm_first_rules and normal_candidates:
                await _process_llm_first_rules(
                    llm_first_rules=llm_first_rules,
                    candidates=normal_candidates,
                    collector=collector,
                    runtime=runtime,
                    sem_judge=sem_judge,
                    dedup_hit_pairs=dedup_hit_pairs,
                    sem_verdicts=sem_verdicts,
                    store=store,
                )

            # Phase D: persist + dispatch
            for enriched_hit, verdicts in dedup_hit_pairs:
                reasons = tuple(reason_lines(enriched_hit.second_pass))
                item_id = store.upsert_item(enriched_hit.item)
                hit_count += len(verdicts)
                for verdict in verdicts:
                    semantic_verdict = sem_verdicts.get(
                        _semantic_key(enriched_hit.item.topic_id, verdict.rule_hash)
                    )
                    semantic_status = (
                        _semantic_status(semantic_verdict)
                        if semantic_verdict is not None
                        else None
                    )
                    semantic_approved = (
                        semantic_verdict is None
                        or (
                            bool(semantic_verdict.approved)
                            and semantic_status != "skipped_no_content"
                        )
                    )
                    hit_status = "pending" if semantic_approved else "skipped"
                    hit_id = store.record_hit(
                        verdict,
                        item_id=item_id,
                        score=enriched_hit.second_pass.total_score,
                        reasons=reasons,
                        status=hit_status,
                    )
                    try:
                        store.record_eval_observation(
                            observation_for_hit(
                                item=enriched_hit.item,
                                score=enriched_hit.second_pass,
                                reasons=reasons,
                                rule_name=verdict.rule.name,
                                rule_hash=verdict.rule_hash,
                                content=enriched_hit.content,
                                semantic_status=semantic_status,
                                semantic_confidence=(
                                    semantic_verdict.confidence
                                    if semantic_verdict is not None
                                    else None
                                ),
                                semantic_reason=(
                                    semantic_verdict.reason
                                    if semantic_verdict is not None
                                    else None
                                ),
                                disposition="hit" if semantic_approved else "skipped",
                            )
                        )
                    except Exception:  # noqa: BLE001
                        logger.exception(
                            "watch scan: failed to record eval hit observation"
                        )
                    if semantic_verdict is not None:
                        _persist_judge_status(store, hit_id, semantic_verdict)
                    # --- Experiment tracking (B1) ---
                    # Use pre-scoring assignment instead of post-hoc pick_variant.
                    if _exp_map is not None and experiment_assignment:
                        rule_name = getattr(verdict.rule, "name", None) if hasattr(verdict, "rule") else None
                        if rule_name:
                            assignment = experiment_assignment.get(
                                (enriched_hit.item.topic_id, rule_name)
                            )
                            if assignment is not None:
                                _record_experiment_hit_variant(
                                    _exp_service, hit_id, assignment[0], assignment[1]
                                )
                    # --- End experiment tracking ---
                    if semantic_approved and should_dispatch(verdict):
                        outcome = runtime["push_strategy"].dispatch_one(
                            hit_id=hit_id,
                            item=enriched_hit.item,
                            score=enriched_hit.second_pass.total_score,
                            reasons=reasons,
                            notify_channels=verdict.rule.notify_channels,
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
            if not scan_result.error:
                record_source_success(
                    source.key,
                    run_at=run_at,
                    fetched_count=len(scan_result.fetched),
                    hit_count=hit_count,
                    collector=scan_result.collector_kind,
                )
                if source_state_store is not None:
                    source_state_store.record_success(source.key, now=run_at)
                alert_dispatcher = runtime.get("system_alert_dispatcher")
                if alert_dispatcher is not None:
                    from .system_alerts import SystemAlertEvent

                    alert_dispatcher.maybe_alert(
                        SystemAlertEvent(
                            component="source",
                            key=source.key,
                            status="ok",
                            category=None,
                            detail="source recovered",
                            consecutive_failures=0,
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
            # Reset consecutive failure counter on successful fetch
            if len(scan_result.fetched) > 0:
                _source_consecutive_failures.pop(source.key, None)
            else:
                # fetched=0 without error is suspicious for "latest" source
                _source_consecutive_failures[source.key] = (
                    _source_consecutive_failures.get(source.key, 0) + 1
                )
                fail_count = _source_consecutive_failures[source.key]
                threshold = int(
                    runtime.get("consecutive_fail_threshold", _DEFAULT_CONSECUTIVE_FAIL_THRESHOLD)
                )
                if fail_count >= threshold:
                    logger.warning(
                        "watch scan: source %s returned 0 topics for %d consecutive scans "
                        "(threshold=%d) — possible cookie expiry or source misconfiguration",
                        source.key,
                        fail_count,
                        threshold,
                    )

    service = service_provider()
    if service is not None:
        try:
            service.update_telemetry(current_source=None)
        except Exception:
            logger.exception("watch scan: failed to clear current source telemetry")

    if errors:
        raise RuntimeError("; ".join(errors))


def _auto_verdict(approved: bool, reason: str) -> SemanticVerdict:
    """Create a SemanticVerdict for marginal-band auto-decisions."""
    return SemanticVerdict(approved=approved, confidence=1.0, reason=reason)


def _semantic_key(topic_id: int, rule_hash: str) -> tuple[int, str]:
    return int(topic_id), str(rule_hash)


def _process_author_allowlist_fast_lane(
    *,
    store: WatchStore,
    runtime: Mapping[str, Any],
    fetched_items: tuple[WatchItem, ...],
) -> tuple[int, int, set[int]]:
    """Persist and dispatch author-allowlist hits before normal filtering."""
    list_entries = getattr(store, "list_author_allowlist_entries", None)
    if not callable(list_entries) or not fetched_items:
        return 0, 0, set()

    try:
        entries = tuple(list_entries(enabled_only=True))
    except Exception as exc:  # noqa: BLE001 - fail-open to ordinary watch flow
        logger.warning(
            "watch scan: failed to load author allowlist; using normal filters (%s)",
            exc,
        )
        return 0, 0, set()
    if not entries:
        return 0, 0, set()

    from content_watch.author_allowlist import (
        build_author_allowlist_matches,
        system_rule_for_author_entry,
    )
    from content_watch.dedup import should_dispatch

    hit_count = 0
    notify_count = 0
    matched_topic_ids: set[int] = set()

    for match in build_author_allowlist_matches(fetched_items, entries):
        matched_topic_ids.add(match.item.topic_id)
        try:
            rule = system_rule_for_author_entry(match.entry)
            score = float(rule.threshold)
            matched_item = WatchItem(
                topic_id=match.item.topic_id,
                source_key=match.item.source_key,
                title=match.item.title,
                url=match.item.url,
                author=match.item.author,
                created_at=match.item.created_at,
                excerpt=match.item.excerpt,
                matched_rules=(rule.name,),
                score=score,
            )
            verdicts = runtime["dedup"].evaluate(matched_item, [rule])
            if not verdicts:
                continue
            dispatchable = [verdict for verdict in verdicts if should_dispatch(verdict)]
            if not dispatchable:
                for verdict in verdicts:
                    runtime["dedup"].register(verdict)
                continue

            item_id = store.upsert_item(matched_item)
            reasons = (match.reason,)
            for verdict in dispatchable:
                hit_id = store.record_hit(
                    verdict,
                    item_id=item_id,
                    score=score,
                    reasons=reasons,
                    status="pending",
                )
                hit_count += 1
                outcome = runtime["push_strategy"].dispatch_one(
                    hit_id=hit_id,
                    item=matched_item,
                    score=score,
                    reasons=reasons,
                    notify_channels=verdict.rule.notify_channels,
                )
                notify_count += outcome.total_pushed
                runtime["dedup"].register(verdict)
        except Exception as exc:  # noqa: BLE001 - isolate one allowlist hit
            logger.warning(
                "watch scan: author allowlist fast-lane failed for topic_id=%s (%s)",
                match.item.topic_id,
                exc,
            )

    return hit_count, notify_count, matched_topic_ids


def _score_for_rule(score: Any, rule_name: str) -> Any:
    """Return an ItemScore-like object scoped to one matched rule."""
    from content_watch.rules import ItemScore

    filtered_reasons = tuple(
        reason
        for reason in getattr(score, "reasons", ()) or ()
        if getattr(reason, "rule_name", rule_name) == rule_name
    )
    return ItemScore(
        total_score=float(getattr(score, "total_score", 0.0) or 0.0),
        matched_rules=(rule_name,),
        reasons=filtered_reasons,
        blocked_by=getattr(score, "blocked_by", None),
        signal_score=float(getattr(score, "signal_score", 0.0) or 0.0),
    )


def get_source_health() -> dict[str, int]:
    """Return a snapshot of per-source consecutive failure counts.

    Used by the /watch/sources/health endpoint to expose runtime
    health without requiring persistent storage.
    """
    return dict(_source_consecutive_failures)


def record_source_success(
    source_key: str,
    *,
    run_at: datetime,
    fetched_count: int,
    hit_count: int,
    collector: str,
) -> None:
    _source_consecutive_failures.pop(source_key, None)
    _source_health_states[source_key] = SourceHealthState(
        source_key=source_key,
        enabled=True,
        status="ok",
        last_success_at=run_at,
        last_failure_at=None,
        consecutive_failures=0,
        last_error_category=None,
        last_error_detail=None,
        last_fetched_count=fetched_count,
        last_hit_count=hit_count,
        collector=collector,
    )


def record_source_failure(
    source_key: str,
    *,
    run_at: datetime,
    category: str,
    detail: str,
    collector: str,
    threshold: int,
) -> SourceHealthState:
    failures = _source_consecutive_failures.get(source_key, 0) + 1
    _source_consecutive_failures[source_key] = failures
    status = "degraded" if failures >= threshold else "warning"
    previous = _source_health_states.get(source_key)
    state = SourceHealthState(
        source_key=source_key,
        enabled=True,
        status=status,
        last_success_at=previous.last_success_at if previous is not None else None,
        last_failure_at=run_at,
        consecutive_failures=failures,
        last_error_category=category,
        last_error_detail=detail,
        collector=collector,
    )
    _source_health_states[source_key] = state
    return state


def get_source_health_snapshot() -> dict[str, dict]:
    return {key: state.to_dict() for key, state in _source_health_states.items()}


def get_watch_health_snapshot(runtime: Mapping[str, Any] | None = None) -> dict:
    cookie = {}
    if runtime is not None:
        api_client = runtime.get("api_client")
        snapshot = getattr(api_client, "cookie_health_snapshot", None)
        if callable(snapshot):
            cookie = snapshot()
    return WatchHealthSnapshot(
        sources=dict(_source_health_states),
        cookie=cookie,
        notifiers={},
        scheduler={},
    ).to_dict()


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


def _build_experiment_plan(
    *,
    exp_service: Any,
    exp_map: dict,
    seed: int,
    source: Any,
    fetched_items: list,
    watch_settings: Any,
    keyword_rules: list,
) -> tuple[list, list[dict], dict[tuple[int, str], tuple[int, str, Any]]]:
    """Build experiment plan: split rules into normal + variant jobs.

    Returns:
        effective_rules: rules not under experiment (used for normal pipeline).
        experiment_jobs: list of {exp, variant, rule, candidates} dicts.
        experiment_assignment: pre-computed {(topic_id, rule_name): (exp_id, variant, rule)}.
    """
    from content_watch.rules import score_item
    from content_watch.scanner import ScanCandidate
    from content_watch.source_scope import rule_applies_to_source

    effective_rules: list = []
    experiment_jobs: list[dict] = []
    experiment_assignment: dict[tuple[int, str], tuple[int, str, Any]] = {}

    source_key = getattr(source, "key", "") or ""

    for rule in keyword_rules:
        rule_name = rule.name
        if rule_name not in exp_map:
            effective_rules.append(rule)
            continue

        experiments = exp_map[rule_name]
        if not experiments:
            effective_rules.append(rule)
            continue

        exp = experiments[0]

        # Only support keyword-mode experiments for now
        if rule.matching_mode != "keyword":
            logger.warning(
                "watch scan: experiment %s targets non-keyword rule %s; skipping experiment split",
                exp.id, rule_name,
            )
            effective_rules.append(rule)
            continue

        if not rule_applies_to_source(rule, source):
            continue

        # Parse variant payloads into WatchRule objects
        try:
            from web_admin.services.experiments import parse_variant_payload
            variant_a_rule = parse_variant_payload(exp.variant_a_payload, rule_name, live_rule=rule)
            variant_b_rule = parse_variant_payload(exp.variant_b_payload, rule_name, live_rule=rule)
            if (
                variant_a_rule.matching_mode != "keyword"
                or variant_b_rule.matching_mode != "keyword"
            ):
                raise ValueError("experiment variant rules must use keyword matching_mode")
        except Exception as exc:
            logger.warning(
                "watch scan: failed to parse experiment %s variant payloads; using live rule (%s)",
                exp.id, exc,
            )
            effective_rules.append(rule)
            continue

        # Split candidates by variant assignment
        a_candidates: list = []
        b_candidates: list = []
        for item in fetched_items:
            item = item if not hasattr(item, "item") else item.item
            topic_id = item.topic_id
            item_source_key = source_key or getattr(item, "source_key", "")
            variant = exp_service.pick_variant(
                exp.id, exp.traffic_split, topic_id, item_source_key, seed=seed
            )
            variant_rule = variant_a_rule if variant == "a" else variant_b_rule
            if not rule_applies_to_source(variant_rule, item_source_key):
                continue
            # Record exposure for all split topics, including those that do
            # not become first-pass candidates or second-pass hits.
            try:
                exp_service.record_exposure(exp.id, variant, topic_id, item_source_key)
            except Exception:  # noqa: BLE001
                pass
            # Pre-record assignment for later dedup + hit tracking.
            experiment_assignment[(topic_id, rule_name)] = (exp.id, variant, variant_rule)

            first_pass = score_item([variant_rule], item, watch_settings)
            if first_pass.blocked_by is not None or first_pass.signal_score <= 0:
                continue
            candidate = ScanCandidate(item=item, score_card=first_pass)
            if variant == "a":
                a_candidates.append(candidate)
            else:
                b_candidates.append(candidate)

        if a_candidates:
            experiment_jobs.append({
                "exp": exp,
                "variant": "a",
                "rule": variant_a_rule,
                "candidates": a_candidates,
            })
        if b_candidates:
            experiment_jobs.append({
                "exp": exp,
                "variant": "b",
                "rule": variant_b_rule,
                "candidates": b_candidates,
            })

    return effective_rules, experiment_jobs, experiment_assignment


def _empty_pipeline_result():
    """Return an empty PipelineResult-like object."""
    from types import SimpleNamespace
    return SimpleNamespace(hits=(), failed_topic_ids=(), skipped_no_match=0)


def _merge_pipeline_results(base, addition):
    """Merge two pipeline results (SimpleNamespace-like) into one."""
    from types import SimpleNamespace
    merged_hits = list(base.hits) + list(addition.hits)
    merged_failed = list(base.failed_topic_ids) + list(getattr(addition, "failed_topic_ids", []))
    skipped_no_match = int(getattr(base, "skipped_no_match", 0)) + int(
        getattr(addition, "skipped_no_match", 0)
    )
    return SimpleNamespace(
        hits=tuple(merged_hits),
        failed_topic_ids=tuple(merged_failed),
        skipped_no_match=skipped_no_match,
    )


def _rules_for_enriched_hit(
    enriched_hit: Any,
    keyword_rules: list,
    experiment_assignment: dict[tuple[int, str], tuple[int, str, Any]],
) -> list:
    """Return the exact rules dedup should use for this enriched hit."""
    topic_id = enriched_hit.item.topic_id
    live_rule_index = {rule.name: rule for rule in keyword_rules}
    rules: list = []

    for rule_name in getattr(enriched_hit.item, "matched_rules", ()):
        assignment = experiment_assignment.get((topic_id, rule_name))
        if assignment is not None:
            rules.append(assignment[2])
            continue
        rule = live_rule_index.get(rule_name)
        if rule is not None:
            rules.append(rule)
    return rules


def _record_experiment_hit_variant(
    exp_service: Any, hit_id: int, exp_id: int, variant: str
) -> None:
    """Record hit variant using pre-computed assignment. Fail-open."""
    try:
        exp_service.record_hit_variant(hit_id, exp_id, variant)
    except Exception as exc:  # noqa: BLE001 - experiment tracking is fail-open
        logger.warning(
            "watch scan: experiment hit tracking failed for hit_id=%s exp_id=%s (%s)",
            hit_id, exp_id, exc,
        )


async def _process_llm_first_rules(
    *,
    llm_first_rules: list,
    candidates: list,
    collector: Any,
    runtime: Mapping[str, Any],
    sem_judge: Any,
    dedup_hit_pairs: list,
    sem_verdicts: dict,
    store: Any,
) -> None:
    """Process llm_first rules: skip keyword scoring, feed to LLM directly.

    For each llm_first rule:
    - If llm_must_match_keywords: filter candidates by keyword first, then LLM.
    - Otherwise: feed all candidates to LLM with the rule's per-rule prompt.
    - Budget exhausted → skip (fail-closed), never approve.
    """
    from content_watch.pipeline import EnrichedHit
    from content_watch.rules import ItemScore, score_item
    from content_watch.dedup import should_dispatch
    from content_watch.source_scope import rule_applies_to_source

    batch_size = max(1, int(runtime["watch_settings"].llm_batch_size))

    for rule in llm_first_rules:
        # Determine which candidates to evaluate for this rule
        rule_candidates = []
        for candidate in candidates:
            item = candidate.item
            if not rule_applies_to_source(rule, item.source_key):
                continue
            # If llm_must_match_keywords, do keyword pre-filter
            if rule.llm_must_match_keywords:
                kw_score = score_item([rule], item, runtime["watch_settings"])
                if not kw_score.matched_rules:
                    continue
            rule_candidates.append(candidate)

        if not rule_candidates:
            continue

        # Fetch content for candidates (reuse pipeline's content fetch)
        items_for_judge: list[tuple] = []
        for candidate in rule_candidates:
            try:
                content = await collector.fetch_topic_content(
                    candidate.item.topic_id,
                    max_replies=runtime["watch_settings"].max_replies_per_topic,
                )
            except Exception:  # noqa: BLE001
                content = None
            # Build a minimal ItemScore for the judge
            dummy_score = ItemScore(
                total_score=0.0,
                matched_rules=(rule.name,),
                reasons=(),
                blocked_by=None,
            )
            items_for_judge.append((candidate.item, content, dummy_score))

        if not items_for_judge:
            continue

        # Call LLM judge with per-rule prompt, fail-closed
        llm_verdicts: dict = {}
        try:
            for chunk_start in range(0, len(items_for_judge), batch_size):
                chunk = items_for_judge[chunk_start: chunk_start + batch_size]
                chunk_verdicts = await sem_judge.batch_judge(
                    chunk,
                    prompt_override=rule.llm_prompt,
                    fail_closed=True,
                )
                llm_verdicts.update(chunk_verdicts)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "watch scan: llm_first judge failed for rule %s; fail-closed (%s)",
                rule.name, exc,
            )
            # fail-closed: skip all
            for item, _, _ in items_for_judge:
                llm_verdicts[item.topic_id] = _auto_verdict(False, f"llm_first judge error; fail-closed: {exc}")

        # Count budget-skipped items and log audit event
        budget_skipped = sum(
            1 for v in llm_verdicts.values()
            if not v.approved and "budget exhausted" in (v.reason or "")
        )
        if budget_skipped > 0:
            logger.warning(
                "watch scan: llm_first rule %s skipped %d item(s) due to budget (fail-closed)",
                rule.name, budget_skipped,
            )
            _record_llm_first_budget_skip(runtime, rule.name, budget_skipped)

        # Process verdicts: only approved items become hits
        for item, content, dummy_score in items_for_judge:
            verdict = llm_verdicts.get(item.topic_id)
            if verdict is None or not verdict.approved:
                continue
            # Build an EnrichedHit-like entry for the dedup/persist phase
            enriched_score = ItemScore(
                total_score=verdict.confidence,
                matched_rules=(rule.name,),
                reasons=(),
                blocked_by=None,
            )
            enriched_item = WatchItem(
                topic_id=item.topic_id,
                source_key=item.source_key,
                title=item.title,
                url=item.url,
                author=item.author,
                created_at=item.created_at,
                excerpt=item.excerpt,
                matched_rules=(rule.name,),
                score=verdict.confidence,
            )
            # Check dedup
            dedup_verdicts = runtime["dedup"].evaluate(enriched_item, [rule])
            dispatchable = [v for v in dedup_verdicts if should_dispatch(v)]
            if not dispatchable:
                for v in dedup_verdicts:
                    runtime["dedup"].register(v)
                continue
            # Add to dedup_hit_pairs for Phase D processing
            from content_watch.scanner import ScanCandidate
            fake_first_pass = ScanCandidate(item=item, score_card=enriched_score)
            enriched_hit = EnrichedHit(
                item=enriched_item,
                first_pass=fake_first_pass,
                second_pass=enriched_score,
                content=content,
            )
            dedup_hit_pairs.append((enriched_hit, dispatchable))
            # Mark as semantically approved
            for dedup_verdict in dispatchable:
                sem_verdicts[_semantic_key(item.topic_id, dedup_verdict.rule_hash)] = verdict


def _record_llm_first_budget_skip(runtime: Mapping[str, Any], rule_name: str, skipped: int) -> None:
    """Record llm_first budget-skip event via audit log hook if available."""
    try:
        audit_hook = runtime.get("audit_hook")
        if audit_hook is not None:
            audit_hook(
                method="SYSTEM",
                path="/watch/scan/llm_first_budget_skip",
                target_kind="watch_rule",
                target_id=rule_name,
                action="llm_first_budget_skip",
                status_code=200,
                payload=f'{{"rule": "{rule_name}", "skipped_count": {skipped}}}',
            )
    except Exception:  # noqa: BLE001
        logger.debug("watch scan: failed to record llm_first audit event")


__all__ = ["run_scan_tick", "run_push_tick"]
