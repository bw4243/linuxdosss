"""Second-pass enrichment pipeline (P1-4).

The scanner (P1-2) hands the pipeline a list of first-pass
candidates — items whose title / author already cleared the rule
threshold. The pipeline's job is to:

1. Fetch the full :class:`~ai_comment_core.api_scraper.TopicContent`
   for each candidate (body + capped reply list) via the dispatcher's
   selected collector.
2. Re-score the rules against the enriched payload — body and reply
   matches typically carry lower per-field weights but can stack
   into a stronger overall verdict.
3. Promote items whose post-enrichment score still meets at least
   one rule's threshold to :class:`~content_watch.models.WatchItem`
   instances with ``matched_rules`` and ``score`` populated.

Failure isolation (DoD: "单帖失败只记 warning，不中断整轮"):

- An exception fetching one topic logs a warning and skips that
  candidate; the rest of the batch continues.
- A topic whose content fetch returns ``None`` is treated the same
  way — the first-pass score is preserved and the candidate is
  emitted unchanged so the GUI status panel still sees it; this
  matches Discourse's behaviour where a topic can be temporarily
  unreadable but later recover.

Reply caps (DoD: "评论最大加载数受 WatchSettings 控制"):

- ``WatchSettings.max_replies_per_topic`` truncates the reply list
  *before* the rule engine evaluates the second pass. The cap is a
  cost control, not a feature: large topics on a downgraded GUI
  collector can have hundreds of replies and we don't want one
  slow topic to block the whole watch loop.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.settings import WatchSettings

from content_watch.collectors import Collector, CollectorDispatcher
from content_watch.models import WatchItem, WatchRule
from content_watch.rules import ItemScore, score_item
from content_watch.scanner import ScanCandidate
from content_watch.source_scope import filter_rules_for_source

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EnrichedHit:
    """A second-pass survivor.

    ``item`` is rebuilt from the first-pass :class:`WatchItem` with
    ``matched_rules`` / ``score`` populated by the second-pass
    scoring; the original ``ScanCandidate`` is preserved on
    ``first_pass`` so the dedup layer (P1-5) can hash the rule set
    without re-deriving it.
    """

    item: WatchItem
    first_pass: ScanCandidate
    second_pass: ItemScore
    content: Optional[TopicContent]


@dataclass(frozen=True)
class PipelineResult:
    """Outcome of running one batch through the pipeline."""

    hits: Tuple[EnrichedHit, ...]
    failed_topic_ids: Tuple[int, ...]
    skipped_no_match: int


class EnrichmentPipeline:
    """Drive candidates through full-content fetch + second-pass scoring.

    The pipeline does not own scheduling or persistence — those land
    in the runner (P3-4) and the repository (P2-2). It only owns the
    "candidate → enriched hit" transform.
    """

    def __init__(
        self,
        dispatcher: CollectorDispatcher,
        weights: WatchSettings,
    ) -> None:
        self._dispatcher = dispatcher
        self._weights = weights

    def update_settings(self, weights: WatchSettings) -> None:
        """Apply new scoring/reply-cap settings to subsequent enrich runs."""
        self._weights = weights

    async def enrich(
        self,
        candidates: Sequence[ScanCandidate],
        rules: Sequence[WatchRule],
        *,
        collector: Optional[Collector] = None,
    ) -> PipelineResult:
        """Fetch full content for every candidate and re-score.

        ``collector`` is optional — pass the same collector the
        scanner used (so a downgraded source stays on GUI for the
        whole pass), otherwise the pipeline asks the dispatcher
        per-topic. The per-topic path is cheaper to test in
        isolation but in production the scanner-provided collector
        keeps a run consistent.
        """
        hits: List[EnrichedHit] = []
        failed: List[int] = []
        skipped = 0
        active_rules = [rule for rule in rules if rule.enabled]

        for candidate in candidates:
            topic_id = candidate.item.topic_id
            candidate_rules = filter_rules_for_source(
                active_rules, candidate.item.source_key
            )
            if not candidate_rules:
                skipped += 1
                continue
            try:
                content = await self._fetch_topic_content(
                    candidate, collector
                )
            except Exception as exc:  # noqa: BLE001 — single-topic isolation
                # Per the DoD, one failed topic does not abort the
                # round. We log enough to debug but do not re-raise.
                logger.warning(
                    "Pipeline: topic %s fetch failed (%s); skipping",
                    topic_id,
                    exc,
                )
                failed.append(topic_id)
                continue

            # Title-only fallback: when content fetch fails, build a
            # minimal TopicContent from the title so the semantic judge
            # can still evaluate it instead of marking as skipped_no_content.
            if content is None:
                content = TopicContent(
                    topic_id=candidate.item.topic_id,
                    title=candidate.item.title,
                    content=candidate.item.title,
                    replies=[],
                    reply_count=0,
                )

            content = self._cap_replies(content)
            verdict = score_item(
                candidate_rules, candidate.item, self._weights, content=content
            )

            if verdict.blocked_by is not None:
                # Second-pass exposed a body / reply text that the
                # first pass couldn't see — typical case is an
                # exclude keyword that only appears in the OP body.
                # Drop the candidate.
                skipped += 1
                continue
            if not verdict.matched_rules:
                skipped += 1
                continue

            enriched_item = self._rebuild_item(candidate.item, verdict)
            hits.append(
                EnrichedHit(
                    item=enriched_item,
                    first_pass=candidate,
                    second_pass=verdict,
                    content=content,
                )
            )

        return PipelineResult(
            hits=tuple(hits),
            failed_topic_ids=tuple(failed),
            skipped_no_match=skipped,
        )

    # ----- internals ----------------------------------------------------

    async def _fetch_topic_content(
        self,
        candidate: ScanCandidate,
        collector: Optional[Collector],
    ) -> Optional[TopicContent]:
        if collector is not None:
            return await collector.fetch_topic_content(
                candidate.item.topic_id,
                max_replies=self._weights.max_replies_per_topic,
            )
        # No explicit collector → ask the dispatcher again. This may
        # pick a different collector if the source has downgraded
        # mid-run; that is acceptable and matches the dispatcher's
        # documented per-call selection contract.
        chosen = self._dispatcher.get_collector(self._fake_source(candidate))
        return await chosen.fetch_topic_content(
            candidate.item.topic_id,
            max_replies=self._weights.max_replies_per_topic,
        )

    @staticmethod
    def _fake_source(candidate: ScanCandidate):
        """Build a minimal MonitorSource shape for dispatcher selection.

        The dispatcher's ``get_collector`` only reads ``source.key``;
        constructing a real :class:`MonitorSource` here would require
        carrying source metadata through the pipeline, which we
        deliberately avoid — pipeline runs over already-built
        candidates and shouldn't reach for source config.
        """

        class _Source:
            key = candidate.item.source_key
            type = "latest"
            value = None
            interval_minutes = 10

        return _Source()

    def _cap_replies(
        self, content: Optional[TopicContent]
    ) -> Optional[TopicContent]:
        if content is None:
            return None
        cap = self._weights.max_replies_per_topic
        # ``0`` is an allowed config value meaning "skip replies" — keep
        # the OP body but clear the reply list before second-pass rule
        # evaluation. Positive values cap the loaded replies.
        if cap <= 0:
            content.replies = []
            content.reply_count = 0
            return content
        if len(content.replies) <= cap:
            return content
        # Mutate in place — TopicContent is a regular @dataclass (not
        # frozen) so we slice the list directly and update reply_count
        # to match. This avoids a redundant deep-copy of a potentially
        # large body string.
        content.replies = content.replies[:cap]
        content.reply_count = len(content.replies)
        return content

    @staticmethod
    def _rebuild_item(item: WatchItem, verdict: ItemScore) -> WatchItem:
        # WatchItem is frozen; produce a new instance carrying the
        # second-pass verdict so downstream layers (dedup, store,
        # notifier) see the enriched score.
        return WatchItem(
            topic_id=item.topic_id,
            source_key=item.source_key,
            title=item.title,
            url=item.url,
            author=item.author,
            created_at=item.created_at,
            excerpt=item.excerpt,
            matched_rules=verdict.matched_rules,
            score=verdict.total_score,
        )


__all__ = ["EnrichmentPipeline", "EnrichedHit", "PipelineResult"]
