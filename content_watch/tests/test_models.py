"""Tests for content_watch.models (P0-2).

Covers the validation contract: every field that has a guard in
``__post_init__`` should reject at least one bogus value, and every
constructor with sane inputs should build cleanly.

Frozen dataclasses are also probed once for immutability so a future
refactor that loses the ``frozen=True`` flag is caught.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from content_watch.models import (
    WatchCollectorKind,
    WatchHit,
    WatchHitStatus,
    WatchItem,
    WatchRule,
    WatchRun,
)


NOW = datetime(2026, 5, 3, 12, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# WatchRule
# ---------------------------------------------------------------------------


class TestWatchRule:
    def test_minimal_valid(self) -> None:
        rule = WatchRule(name="vpn-deals", enabled=True, source_expr="latest")
        assert rule.name == "vpn-deals"
        assert rule.enabled is True
        assert rule.include_keywords == ()
        assert rule.threshold == pytest.approx(1.0)
        assert rule.weight == pytest.approx(1.0)

    def test_full_payload(self) -> None:
        rule = WatchRule(
            name="dev-tools",
            enabled=True,
            source_expr="latest,tag:deals",
            include_keywords=("vps", "ssd"),
            exclude_keywords=("游戏",),
            regex_patterns=(r"\bUSD\$\d+",),
            author_blacklist=("spammer",),
            threshold=2.5,
            weight=1.5,
        )
        assert rule.include_keywords == ("vps", "ssd")
        assert rule.author_blacklist == ("spammer",)

    def test_empty_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchRule.name"):
            WatchRule(name="", enabled=True, source_expr="latest")

    def test_whitespace_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchRule.name"):
            WatchRule(name="   ", enabled=True, source_expr="latest")

    def test_empty_source_expr_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchRule.source_expr"):
            WatchRule(name="r", enabled=True, source_expr="")

    def test_non_bool_enabled_rejected(self) -> None:
        with pytest.raises(ValueError, match="enabled"):
            WatchRule(name="r", enabled=1, source_expr="latest")  # type: ignore[arg-type]

    def test_negative_threshold_rejected(self) -> None:
        with pytest.raises(ValueError, match="threshold"):
            WatchRule(name="r", enabled=True, source_expr="latest", threshold=-0.1)

    def test_negative_weight_rejected(self) -> None:
        with pytest.raises(ValueError, match="weight"):
            WatchRule(name="r", enabled=True, source_expr="latest", weight=-1.0)

    def test_non_tuple_keywords_rejected(self) -> None:
        with pytest.raises(ValueError, match="include_keywords"):
            WatchRule(
                name="r",
                enabled=True,
                source_expr="latest",
                include_keywords=["vps"],  # type: ignore[arg-type]
            )

    def test_non_string_keyword_rejected(self) -> None:
        with pytest.raises(ValueError, match="include_keywords"):
            WatchRule(
                name="r",
                enabled=True,
                source_expr="latest",
                include_keywords=("vps", 42),  # type: ignore[arg-type]
            )


# ---------------------------------------------------------------------------
# WatchItem
# ---------------------------------------------------------------------------


class TestWatchItem:
    def _make(self, **overrides: object) -> WatchItem:
        defaults: dict[str, object] = {
            "topic_id": 12345,
            "source_key": "latest",
            "title": "VPS deal",
            "url": "https://linux.do/t/12345",
            "author": "alice",
            "created_at": NOW,
        }
        defaults.update(overrides)
        return WatchItem(**defaults)  # type: ignore[arg-type]

    def test_minimal_valid(self) -> None:
        item = self._make()
        assert item.topic_id == 12345
        assert item.matched_rules == ()
        assert item.score == pytest.approx(0.0)

    def test_negative_topic_id_rejected(self) -> None:
        with pytest.raises(ValueError, match="topic_id"):
            self._make(topic_id=-1)

    def test_topic_id_zero_allowed(self) -> None:
        # 0 is a legitimate placeholder for unscoped items (e.g. a URL
        # source where the forum id isn't yet known).
        item = self._make(topic_id=0)
        assert item.topic_id == 0

    def test_bool_topic_id_rejected(self) -> None:
        # bool is a subclass of int; the guard rejects it explicitly so
        # downstream serialization doesn't render True as the integer 1.
        with pytest.raises(ValueError, match="topic_id"):
            self._make(topic_id=True)

    def test_empty_title_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchItem.title"):
            self._make(title="")

    def test_empty_url_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchItem.url"):
            self._make(url="")

    def test_empty_source_key_rejected(self) -> None:
        with pytest.raises(ValueError, match="WatchItem.source_key"):
            self._make(source_key="")

    def test_naive_created_at_allowed(self) -> None:
        # Timezone awareness is a serialization concern (P2-1); the
        # model only requires a datetime instance.
        item = self._make(created_at=datetime(2026, 5, 3))
        assert item.created_at.tzinfo is None

    def test_non_datetime_created_at_rejected(self) -> None:
        with pytest.raises(ValueError, match="created_at"):
            self._make(created_at="2026-05-03")  # type: ignore[arg-type]

    def test_negative_score_rejected(self) -> None:
        with pytest.raises(ValueError, match="score"):
            self._make(score=-0.01)

    def test_empty_matched_rule_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="matched_rules"):
            self._make(matched_rules=("",))


# ---------------------------------------------------------------------------
# WatchHit
# ---------------------------------------------------------------------------


class TestWatchHit:
    def test_minimal_valid(self) -> None:
        hit = WatchHit(
            item_id=1,
            rule_id="vpn-deals",
            first_seen_at=NOW,
            last_seen_at=NOW,
        )
        assert hit.status == "pending"
        assert hit.notified_at is None

    def test_unpersisted_marker_allowed(self) -> None:
        hit = WatchHit(
            item_id=-1,
            rule_id="vpn-deals",
            first_seen_at=NOW,
            last_seen_at=NOW,
        )
        assert hit.item_id == -1

    def test_item_id_below_minus_one_rejected(self) -> None:
        with pytest.raises(ValueError, match="item_id"):
            WatchHit(
                item_id=-2,
                rule_id="vpn-deals",
                first_seen_at=NOW,
                last_seen_at=NOW,
            )

    def test_first_seen_after_last_seen_rejected(self) -> None:
        with pytest.raises(ValueError, match="first_seen_at"):
            WatchHit(
                item_id=1,
                rule_id="vpn-deals",
                first_seen_at=NOW + timedelta(seconds=1),
                last_seen_at=NOW,
            )

    def test_invalid_status_rejected(self) -> None:
        with pytest.raises(ValueError, match="status"):
            WatchHit(
                item_id=1,
                rule_id="vpn-deals",
                first_seen_at=NOW,
                last_seen_at=NOW,
                status="ARCHIVED",  # type: ignore[arg-type]
            )

    def test_notified_status_requires_timestamp(self) -> None:
        with pytest.raises(ValueError, match="notified_at"):
            WatchHit(
                item_id=1,
                rule_id="vpn-deals",
                first_seen_at=NOW,
                last_seen_at=NOW,
                status="notified",
                notified_at=None,
            )

    def test_notified_status_with_timestamp_ok(self) -> None:
        hit = WatchHit(
            item_id=1,
            rule_id="vpn-deals",
            first_seen_at=NOW,
            last_seen_at=NOW + timedelta(minutes=5),
            status="notified",
            notified_at=NOW + timedelta(minutes=6),
        )
        assert hit.status == "notified"


# ---------------------------------------------------------------------------
# WatchRun
# ---------------------------------------------------------------------------


class TestWatchRun:
    def test_minimal_valid(self) -> None:
        run = WatchRun(run_at=NOW, source_key="latest", collector="api")
        assert run.fetched_count == 0
        assert run.error is None

    def test_invalid_collector_rejected(self) -> None:
        with pytest.raises(ValueError, match="collector"):
            WatchRun(run_at=NOW, source_key="latest", collector="rss")  # type: ignore[arg-type]

    def test_browser_worker_collector_accepted(self) -> None:
        run = WatchRun(
            run_at=NOW,
            source_key="latest",
            collector="browser_worker",
            fetched_count=2,
        )
        assert run.collector == "browser_worker"

    def test_negative_fetched_count_rejected(self) -> None:
        with pytest.raises(ValueError, match="fetched_count"):
            WatchRun(
                run_at=NOW,
                source_key="latest",
                collector="api",
                fetched_count=-1,
            )

    def test_negative_hit_count_rejected(self) -> None:
        with pytest.raises(ValueError, match="hit_count"):
            WatchRun(
                run_at=NOW,
                source_key="latest",
                collector="gui",
                hit_count=-1,
            )

    def test_empty_source_key_rejected(self) -> None:
        with pytest.raises(ValueError, match="source_key"):
            WatchRun(run_at=NOW, source_key="", collector="api")

    def test_error_string_propagates(self) -> None:
        run = WatchRun(
            run_at=NOW,
            source_key="latest",
            collector="api",
            error="HTTP 503",
        )
        assert run.error == "HTTP 503"


# ---------------------------------------------------------------------------
# Cross-cutting
# ---------------------------------------------------------------------------


class TestImmutability:
    """Frozen dataclasses are part of the contract — guard against a
    future refactor accidentally removing ``frozen=True``."""

    def test_rule_is_frozen(self) -> None:
        rule = WatchRule(name="r", enabled=True, source_expr="latest")
        with pytest.raises(FrozenInstanceError):
            rule.threshold = 5.0  # type: ignore[misc]

    def test_item_is_frozen(self) -> None:
        item = WatchItem(
            topic_id=1,
            source_key="latest",
            title="t",
            url="u",
            author="a",
            created_at=NOW,
        )
        with pytest.raises(FrozenInstanceError):
            item.score = 99.0  # type: ignore[misc]


class TestLiteralExports:
    """Sanity-check the Literal aliases are exported and well-formed
    so call sites can reference them as type hints."""

    def test_status_alias_present(self) -> None:
        # Using a string variable typed as the alias should not raise.
        s: WatchHitStatus = "pending"
        assert s == "pending"

    def test_collector_alias_present(self) -> None:
        c: WatchCollectorKind = "api"
        assert c == "api"
