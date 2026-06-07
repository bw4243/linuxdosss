from __future__ import annotations

from datetime import datetime, timezone

from content_watch.eval_sampling import observations_for_fetched_items, observation_for_hit
from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.scanner import ScanCandidate


NOW = datetime(2026, 6, 7, tzinfo=timezone.utc)


def _item(topic_id: int, title: str) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author="alice",
        created_at=NOW,
    )


def test_observations_for_fetched_items_samples_unmatched_only() -> None:
    items = [_item(1, "candidate"), _item(2, "missed"), _item(3, "also missed")]
    candidate = ScanCandidate(
        item=items[0],
        score_card=ItemScore(
            total_score=3.0,
            matched_rules=("r",),
            reasons=(),
            signal_score=3.0,
        ),
    )

    observations = observations_for_fetched_items(
        fetched=items,
        candidates=[candidate],
        limit=1,
    )

    assert len(observations) == 1
    assert observations[0].topic_id == 2
    assert observations[0].stage == "unmatched_sample"
    assert observations[0].disposition == "unmatched"


def test_observation_for_hit_carries_score_and_reasons() -> None:
    score = ItemScore(
        total_score=4.5,
        matched_rules=("r",),
        reasons=(
            Reason("r", "include_keyword", "title", "VPS", 3.0),
        ),
        signal_score=4.5,
    )

    observation = observation_for_hit(
        item=_item(10, "VPS deal"),
        score=score,
        reasons=("include_keyword[title]='VPS'",),
        rule_name="r",
        rule_hash="abc123",
        semantic_status="approved",
        semantic_confidence=0.9,
        semantic_reason="relevant",
        disposition="hit",
    )

    assert observation.topic_id == 10
    assert observation.stage == "enriched_hit"
    assert observation.rule_name == "r"
    assert observation.rule_hash == "abc123"
    assert observation.second_pass_score == 4.5
    assert observation.matched_rules == ("r",)
    assert observation.semantic_confidence == 0.9
