"""Tests for content_watch.pipeline (P1-4).

The DoD requires ≥1 end-to-end integration test; we exceed that to
lock the failure-isolation and reply-cap contracts in.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.config import Config
from ai_comment_core.monitor_source_parser import MonitorSource
from ai_comment_core.settings import WatchSettings, build_settings_for_test

from content_watch.collectors import CollectorDispatcher
from content_watch.models import WatchItem, WatchRule
from content_watch.pipeline import EnrichmentPipeline
from content_watch.semantic import SemanticVerdict
from content_watch.rules import score_item
from content_watch.scanner import ScanCandidate, Scanner


SOURCE = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
NOW = datetime(2026, 5, 3, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def weights():
    cfg = Config.from_env()
    return build_settings_for_test(cfg).watch


def _item(topic_id: int, title: str, **kw) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author=kw.get("author", "alice"),
        created_at=NOW,
    )


def _candidate(item: WatchItem, weights: WatchSettings) -> ScanCandidate:
    # Pre-build a first-pass verdict so the candidate looks like one
    # the scanner would actually produce.
    rule = WatchRule(
        name="vps", enabled=True, source_expr="latest",
        include_keywords=("vps",), threshold=0.5,
    )
    return ScanCandidate(item=item, score_card=score_item([rule], item, weights))


def _content(
    topic_id: int,
    *,
    body: str = "",
    replies: Optional[List[Reply]] = None,
    title: Optional[str] = None,
) -> TopicContent:
    rs = replies or []
    return TopicContent(
        topic_id=topic_id,
        title=title or "VPS deal",
        content=body,
        replies=rs,
        reply_count=len(rs),
    )


class _FakeCollector:
    KIND = "api"

    def __init__(
        self,
        topics_response: Optional[List[WatchItem]] = None,
        *,
        method: str = "json",
        contents: Optional[dict] = None,
        content_errors: Optional[dict] = None,
    ) -> None:
        self._topics = topics_response or []
        self._method = method
        self._contents = contents or {}
        self._content_errors = content_errors or {}
        self.fetch_topic_content_calls: List[int] = []

    async def fetch_topics(
        self, source: MonitorSource
    ) -> Tuple[List[WatchItem], str]:
        return list(self._topics), self._method

    async def fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]:
        self.fetch_topic_content_calls.append(topic_id)
        if topic_id in self._content_errors:
            raise self._content_errors[topic_id]
        return self._contents.get(topic_id)

    async def fetch_topic_replies(self, topic_id: int) -> List[Reply]:
        content = self._contents.get(topic_id)
        return list(content.replies) if content else []


class _FakeSemanticJudge:
    def __init__(self, *, approved: bool = True) -> None:
        self.approved = approved
        self.calls: List[int] = []

    async def judge(self, *, item: WatchItem, content: TopicContent | None, score):
        self.calls.append(item.topic_id)
        return SemanticVerdict(
            approved=self.approved,
            confidence=0.91 if self.approved else 0.12,
            reason="fake semantic verdict",
        )


def _run(coro):
    import asyncio

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# End-to-end: scanner → pipeline → enriched hits
# ---------------------------------------------------------------------------


class TestEndToEnd:
    def test_scanner_then_pipeline_produces_enriched_hits(self, weights) -> None:
        """Integration test required by the DoD.

        Two topics in the source list — only one is a first-pass
        candidate ('VPS' in title). The enrichment payload for that
        topic carries a body that introduces a stronger match and a
        couple of replies. After the pipeline the surviving item
        should carry both rule names in ``matched_rules`` and a
        score that exceeds the first-pass score alone.
        """
        items = [
            _item(101, "VPS deal in HK"),
            _item(102, "Random off-topic"),
        ]
        body_match = "0day RCE in widget proxy — patch your VPS today"
        contents = {
            101: _content(
                101,
                body=body_match,
                replies=[
                    Reply(
                        user_id=1,
                        username="bob",
                        content="thanks!",
                        created_at="2026-01-01T00:00:00Z",
                    ),
                ],
            ),
        }
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)

        rules = [
            WatchRule(
                name="vps",
                enabled=True,
                source_expr="latest",
                include_keywords=("vps",),
                threshold=0.5,
            ),
            WatchRule(
                name="security",
                enabled=True,
                source_expr="latest",
                include_keywords=("0day", "rce"),
                threshold=0.5,
                weight=2.0,
            ),
        ]
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, rules, now=NOW))
        assert len(scan.candidates) == 1

        pipeline = EnrichmentPipeline(dispatcher, weights)
        result = _run(pipeline.enrich(scan.candidates, rules))

        assert result.failed_topic_ids == ()
        assert len(result.hits) == 1
        hit = result.hits[0]
        assert hit.item.topic_id == 101
        # Both rules fire post-enrichment.
        assert set(hit.item.matched_rules) == {"vps", "security"}
        # Second-pass score must be >= first-pass (more matchers fired).
        assert hit.item.score >= scan.candidates[0].score_card.total_score


# ---------------------------------------------------------------------------
# Failure isolation
# ---------------------------------------------------------------------------


class TestFailureIsolation:
    def test_per_topic_exception_does_not_abort_round(self, weights, caplog) -> None:
        items = [_item(1, "VPS deal A"), _item(2, "VPS deal B")]
        contents = {2: _content(2, body="cheap VPS in HK")}
        errors = {1: RuntimeError("topic 1 unavailable")}
        collector = _FakeCollector(
            items, contents=contents, content_errors=errors
        )
        dispatcher = CollectorDispatcher(collector)

        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        assert len(scan.candidates) == 2

        pipeline = EnrichmentPipeline(dispatcher, weights)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert 1 in result.failed_topic_ids
        # Topic 2 still produced an enriched hit.
        assert {hit.item.topic_id for hit in result.hits} == {2}

    def test_none_content_keeps_first_pass_match_alive(self, weights) -> None:
        """When content fetch returns None we should NOT silently drop
        an item that already matched on first pass. The rule engine
        re-runs with content=None which is equivalent to first-pass
        scoring; if the rule still fires we keep the candidate."""
        items = [_item(7, "VPS amazing")]
        # Note: contents map has no entry for 7 → returns None.
        collector = _FakeCollector(items, contents={})
        dispatcher = CollectorDispatcher(collector)

        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        pipeline = EnrichmentPipeline(dispatcher, weights)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert result.failed_topic_ids == ()
        assert len(result.hits) == 1
        assert "vps" in result.hits[0].item.matched_rules


# ---------------------------------------------------------------------------
# Reply cap
# ---------------------------------------------------------------------------


class TestReplyCap:
    def test_max_replies_per_topic_truncates(self, weights) -> None:
        items = [_item(50, "VPS deal")]
        many_replies = [
            Reply(
                user_id=i,
                username=f"u{i}",
                content=f"reply {i}",
                created_at="2026-01-01T00:00:00Z",
            )
            for i in range(weights.max_replies_per_topic + 5)
        ]
        contents = {50: _content(50, body="cheap VPS", replies=many_replies)}
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)

        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        pipeline = EnrichmentPipeline(dispatcher, weights)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert len(result.hits) == 1
        capped_content = result.hits[0].content
        assert capped_content is not None
        assert len(capped_content.replies) == weights.max_replies_per_topic
        assert capped_content.reply_count == weights.max_replies_per_topic

    def test_max_replies_per_topic_zero_skips_replies(self, weights) -> None:
        zero_reply_weights = replace(weights, max_replies_per_topic=0)
        items = [_item(51, "VPS deal")]
        replies = [
            Reply(
                user_id=1,
                username="u1",
                content="reply 1",
                created_at="2026-01-01T00:00:00Z",
            ),
            Reply(
                user_id=2,
                username="u2",
                content="reply 2",
                created_at="2026-01-02T00:00:00Z",
            ),
        ]
        contents = {51: _content(51, body="cheap VPS", replies=replies)}
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)

        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, zero_reply_weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        pipeline = EnrichmentPipeline(dispatcher, zero_reply_weights)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert len(result.hits) == 1
        capped_content = result.hits[0].content
        assert capped_content is not None
        assert capped_content.replies == []
        assert capped_content.reply_count == 0


class TestSemanticJudge:
    def test_title_only_hit_survives_when_semantic_judge_approves(self, weights) -> None:
        items = [_item(60, "VPS deal")]
        contents = {60: _content(60, body="this is unrelated")}
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        assert len(scan.candidates) == 1

        judge = _FakeSemanticJudge(approved=True)
        pipeline = EnrichmentPipeline(dispatcher, weights, semantic_judge=judge)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert len(result.hits) == 1
        assert judge.calls == [60]

    def test_title_only_hit_can_be_rejected_by_semantic_judge(self, weights) -> None:
        items = [_item(61, "VPS deal")]
        contents = {61: _content(61, body="this is unrelated")}
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)
        rule = WatchRule(
            name="vps",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps",),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        assert len(scan.candidates) == 1

        judge = _FakeSemanticJudge(approved=False)
        pipeline = EnrichmentPipeline(dispatcher, weights, semantic_judge=judge)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert result.hits == ()
        assert judge.calls == [61]

    def test_strong_title_only_hit_skips_semantic_judge(self, weights) -> None:
        items = [_item(62, "VPS deal")]
        contents = {62: _content(62, body="this is unrelated")}
        collector = _FakeCollector(items, contents=contents)
        dispatcher = CollectorDispatcher(collector)
        rule = WatchRule(
            name="strong-title",
            enabled=True,
            source_expr="latest",
            include_keywords=("vps", "deal"),
            threshold=0.5,
        )
        scanner = Scanner(dispatcher, weights)
        scan = _run(scanner.scan(SOURCE, [rule], now=NOW))
        assert len(scan.candidates) == 1
        assert scan.candidates[0].score_card.total_score >= weights.instant_push_score_threshold

        judge = _FakeSemanticJudge(approved=False)
        pipeline = EnrichmentPipeline(dispatcher, weights, semantic_judge=judge)
        result = _run(pipeline.enrich(scan.candidates, [rule]))

        assert len(result.hits) == 1
        assert judge.calls == []
