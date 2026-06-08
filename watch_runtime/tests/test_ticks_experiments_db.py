"""Real-DB integration tests for A/B experiment tick flow (AC1-AC6).

Uses real WatchStore + ExperimentService + SQLite temp file DB.
Fakes: scanner, pipeline (with real score_item), dispatcher, push strategy.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_comment_core.settings import WatchSettings
from content_watch.dedup import Deduplicator
from content_watch.models import WatchItem, WatchRule, WatchRun
from content_watch.rules import score_item
from content_watch.scanner import ScanCandidate
from content_watch.store import WatchStore
from watch_runtime.ticks import run_scan_tick
from web_admin.services.experiments import ExperimentService


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _settings() -> WatchSettings:
    return WatchSettings(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=24.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=1.0,
        generic_keywords=(),
        generic_keyword_floor=2.0,
        llm_batch_size=10,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )


class _FakeSettings:
    """Fake settings service for ExperimentService."""

    def __init__(self):
        self._data = {
            "WATCH_EXPERIMENTS_ENABLED": True,
            "WATCH_EXPERIMENTS_MIN_HITS": 30,
            "WATCH_EXPERIMENTS_SPLIT_SEED": 0,
            "WATCH_EXPERIMENTS_MAX_PER_RULE": 1,
        }

    def get(self, key):
        return self._data.get(key)

    def subscribe(self, cb):
        pass


def _item(topic_id: int, title: str) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/{topic_id}",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="excerpt",
    )


def _ensure_experiment_tables(db_path: str) -> None:
    """Ensure experiment tables + feedback table exist (idempotent)."""
    conn = sqlite3.connect(db_path)
    # Check if experiment tables already exist (from migrator)
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_admin_experiments'"
    ).fetchone()
    if row is None:
        migration_path = (
            Path(__file__).parent.parent.parent
            / "ai_comment_core"
            / "migrations"
            / "019_add_web_admin_experiments.sql"
        )
        conn.executescript(migration_path.read_text())
    # Also ensure web_admin_hit_feedback exists for metrics tests
    conn.execute("""
        CREATE TABLE IF NOT EXISTS web_admin_hit_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hit_id INTEGER NOT NULL,
            user TEXT,
            label TEXT NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


class _Scanner:
    """Fake scanner that returns pre-set items, using real score_item for candidates."""

    def __init__(self, items: list[WatchItem], settings: WatchSettings):
        self.items = tuple(items)
        self.settings = settings

    async def scan(self, source, rules):
        candidates = []
        for item in self.items:
            first_pass = score_item(rules, item, self.settings)
            if first_pass.blocked_by is not None or first_pass.signal_score <= 0:
                continue
            candidates.append(ScanCandidate(item=item, score_card=first_pass))
        return SimpleNamespace(
            error=None,
            fetched=self.items,
            candidates=tuple(candidates),
            collector_kind="api",
        )


class _Pipeline:
    """Fake pipeline that uses real score_item for second-pass scoring."""

    def __init__(self, settings: WatchSettings):
        self.settings = settings

    async def enrich(self, candidates, rules, *, collector=None):
        hits = []
        for candidate in candidates:
            item = candidate.item if hasattr(candidate, "item") else candidate
            second_pass = score_item(rules, item, self.settings)
            if second_pass.blocked_by is not None or not second_pass.matched_rules:
                continue
            enriched_item = replace(
                item,
                matched_rules=second_pass.matched_rules,
                score=second_pass.total_score,
            )
            hits.append(
                SimpleNamespace(
                    item=enriched_item,
                    content=SimpleNamespace(content="body", replies=[]),
                    second_pass=second_pass,
                )
            )
        return SimpleNamespace(
            hits=tuple(hits),
            failed_topic_ids=(),
            skipped_no_match=0,
        )


class _Dispatcher:
    def get_collector(self, source):
        return object()


class _PushStrategy:
    def __init__(self):
        self.dispatched: list[int] = []

    def dispatch_one(self, *, hit_id, item, score, reasons, notify_channels=()):
        self.dispatched.append(hit_id)
        return SimpleNamespace(total_pushed=1)


def _make_runtime(items, settings, store, exp_service, push_strategy=None):
    if push_strategy is None:
        push_strategy = _PushStrategy()
    runtime = {
        "parse_sources": lambda raw: [SimpleNamespace(key="latest")],
        "sources_raw": "latest",
        "scanner": _Scanner(items, settings),
        "dispatcher": _Dispatcher(),
        "pipeline": _Pipeline(settings),
        "dedup": Deduplicator(settings),
        "watch_settings": settings,
        "semantic_judge": None,
        "push_strategy": push_strategy,
        "watch_run_cls": WatchRun,
        "experiment_service": lambda: exp_service,
        "experiment_split_seed": 0,
    }
    return runtime


@pytest.fixture
def db_env(tmp_path):
    """Create a real SQLite file DB with WatchStore + ExperimentService."""
    db_path = str(tmp_path / "test.db")
    store = WatchStore(db_path, ensure_schema=True)
    _ensure_experiment_tables(db_path)
    settings = _FakeSettings()
    exp_service = ExperimentService(db_path, settings)
    return SimpleNamespace(
        db_path=db_path,
        store=store,
        exp_service=exp_service,
        settings=_settings(),
    )


# ---------------------------------------------------------------------------
# AC1: Running experiment from real DB snapshot is read by tick
# AC2: Variant B can hit topics missed by live rule
# ---------------------------------------------------------------------------


class TestVariantHitsLiveRuleMiss:
    """AC1+AC2: real DB experiment snapshot + variant B hits topic live rule misses."""

    def test_variant_b_hits_topic_missed_by_live_rule(self, db_env):
        # Live rule only matches "gpt"
        live_rule = WatchRule(
            name="r1", enabled=True, source_expr="latest",
            include_keywords=("gpt",),
        )
        db_env.store.upsert_rule(live_rule, event="save")

        # Experiment: variant A = live (gpt), variant B = broader (ai)
        va_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        vb_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["ai"], "threshold": 1.0, "weight": 1.0,
        })
        exp = db_env.exp_service.create("exp1", "r1", va_payload, vb_payload)
        db_env.exp_service.start(exp.id)

        # Verify snapshot works from real DB
        snapshot = db_env.exp_service.snapshot_running_rules()
        assert "r1" in snapshot
        assert snapshot["r1"][0].status == "running"

        # Topic with "ai" in title - live rule won't match, but variant B will
        item = _item(topic_id=500, title="ai release today")

        # Force variant assignment to "b" by finding a topic_id that maps to "b"
        # We'll try a few topic_ids until we get one assigned to "b"
        assigned_variant = ExperimentService.pick_variant(
            exp.id, 0.5, 500, "latest", seed=0
        )
        if assigned_variant != "b":
            # Use topic_id 501 instead
            item = _item(topic_id=501, title="ai release today")
            assigned_variant = ExperimentService.pick_variant(
                exp.id, 0.5, 501, "latest", seed=0
            )
            if assigned_variant != "b":
                # Brute force find a topic_id that gives "b"
                for tid in range(500, 600):
                    if ExperimentService.pick_variant(exp.id, 0.5, tid, "latest", seed=0) == "b":
                        item = _item(topic_id=tid, title="ai release today")
                        assigned_variant = "b"
                        break

        assert assigned_variant == "b", "Could not find topic_id assigned to variant b"

        push = _PushStrategy()
        runtime = _make_runtime([item], db_env.settings, db_env.store, db_env.exp_service, push)

        asyncio.run(run_scan_tick(
            runtime=runtime,
            store=db_env.store,
            service_provider=lambda: None,
        ))

        # Verify hit was written to watch_hits
        conn = sqlite3.connect(db_env.db_path)
        hits = conn.execute("SELECT * FROM watch_hits").fetchall()
        assert len(hits) >= 1

        # Verify hit_experiment record
        hit_exp = conn.execute(
            "SELECT * FROM watch_hits_experiment WHERE experiment_id = ?",
            (exp.id,),
        ).fetchall()
        assert len(hit_exp) == 1
        assert hit_exp[0][2] == "b"  # variant

        # Verify exposure was recorded
        exposures = conn.execute(
            "SELECT * FROM web_admin_experiment_exposures WHERE experiment_id = ?",
            (exp.id,),
        ).fetchall()
        assert len(exposures) >= 1
        conn.close()


# ---------------------------------------------------------------------------
# AC3: Non-hit topics still record exposure
# ---------------------------------------------------------------------------


class TestExposureWithoutHit:
    """AC3: topics that don't match any variant still get exposure recorded."""

    def test_unmatched_topic_still_records_exposure(self, db_env):
        live_rule = WatchRule(
            name="r1", enabled=True, source_expr="latest",
            include_keywords=("gpt",),
        )
        db_env.store.upsert_rule(live_rule, event="save")

        va_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        vb_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        exp = db_env.exp_service.create("exp1", "r1", va_payload, vb_payload)
        db_env.exp_service.start(exp.id)

        # Topic that won't match either variant
        item = _item(topic_id=700, title="totally unrelated topic")

        push = _PushStrategy()
        runtime = _make_runtime([item], db_env.settings, db_env.store, db_env.exp_service, push)

        asyncio.run(run_scan_tick(
            runtime=runtime,
            store=db_env.store,
            service_provider=lambda: None,
        ))

        # No hits
        conn = sqlite3.connect(db_env.db_path)
        hits = conn.execute("SELECT * FROM watch_hits").fetchall()
        assert len(hits) == 0

        # But exposure IS recorded
        exposures = conn.execute(
            "SELECT * FROM web_admin_experiment_exposures WHERE experiment_id = ?",
            (exp.id,),
        ).fetchall()
        assert len(exposures) == 1
        assert exposures[0][1] in ("a", "b")  # variant
        assert exposures[0][2] == 700  # topic_id
        conn.close()


# ---------------------------------------------------------------------------
# AC4: Hit writes to watch_hits_experiment with correct variant
# ---------------------------------------------------------------------------


class TestHitWritesExperimentVariant:
    """AC4: hits write to watch_items, watch_hits, watch_hits_experiment."""

    def test_hit_persisted_with_variant(self, db_env):
        live_rule = WatchRule(
            name="r1", enabled=True, source_expr="latest",
            include_keywords=("gpt",),
        )
        db_env.store.upsert_rule(live_rule, event="save")

        va_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        vb_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        exp = db_env.exp_service.create("exp1", "r1", va_payload, vb_payload)
        db_env.exp_service.start(exp.id)

        # Topic that matches both variants
        item = _item(topic_id=800, title="gpt news")
        expected_variant = ExperimentService.pick_variant(
            exp.id, 0.5, 800, "latest", seed=0
        )

        push = _PushStrategy()
        runtime = _make_runtime([item], db_env.settings, db_env.store, db_env.exp_service, push)

        asyncio.run(run_scan_tick(
            runtime=runtime,
            store=db_env.store,
            service_provider=lambda: None,
        ))

        conn = sqlite3.connect(db_env.db_path)
        # watch_items written
        items = conn.execute("SELECT * FROM watch_items").fetchall()
        assert len(items) == 1

        # watch_hits written
        hits = conn.execute("SELECT * FROM watch_hits").fetchall()
        assert len(hits) == 1

        # watch_hits_experiment written with correct variant
        hit_exp = conn.execute(
            "SELECT hit_id, experiment_id, variant FROM watch_hits_experiment"
        ).fetchall()
        assert len(hit_exp) == 1
        assert hit_exp[0][1] == exp.id
        assert hit_exp[0][2] == expected_variant

        # exposure also recorded
        exposures = conn.execute(
            "SELECT variant, topic_id FROM web_admin_experiment_exposures WHERE experiment_id = ?",
            (exp.id,),
        ).fetchall()
        assert len(exposures) == 1
        assert exposures[0][0] == expected_variant
        assert exposures[0][1] == 800
        conn.close()


# ---------------------------------------------------------------------------
# AC5: Metrics correct under real label schema
# ---------------------------------------------------------------------------


class TestMetricsRealSchema:
    """AC5: metrics() returns correct exposure/hits/hit_rate/good/bad/precision."""

    def test_metrics_after_tick(self, db_env):
        live_rule = WatchRule(
            name="r1", enabled=True, source_expr="latest",
            include_keywords=("gpt",),
        )
        db_env.store.upsert_rule(live_rule, event="save")

        va_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        vb_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        exp = db_env.exp_service.create("exp1", "r1", va_payload, vb_payload)
        db_env.exp_service.start(exp.id)

        # Create multiple items - some hit, some don't
        items = []
        variant_a_topics = []
        variant_b_topics = []
        for tid in range(900, 920):
            v = ExperimentService.pick_variant(exp.id, 0.5, tid, "latest", seed=0)
            if v == "a":
                variant_a_topics.append(tid)
            else:
                variant_b_topics.append(tid)
            items.append(_item(topic_id=tid, title="gpt news"))

        push = _PushStrategy()
        runtime = _make_runtime(items, db_env.settings, db_env.store, db_env.exp_service, push)

        asyncio.run(run_scan_tick(
            runtime=runtime,
            store=db_env.store,
            service_provider=lambda: None,
        ))

        # Add feedback for some hits
        conn = sqlite3.connect(db_env.db_path)
        hit_rows = conn.execute(
            "SELECT he.hit_id, he.variant FROM watch_hits_experiment he WHERE he.experiment_id = ?",
            (exp.id,),
        ).fetchall()

        a_hits = [r[0] for r in hit_rows if r[1] == "a"]
        b_hits = [r[0] for r in hit_rows if r[1] == "b"]

        # Add feedback: 2 good + 1 bad for variant a hits
        for i, hit_id in enumerate(a_hits[:3]):
            label = "good" if i < 2 else "bad"
            conn.execute(
                "INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (?, 'admin', ?, '2026-01-01')",
                (hit_id, label),
            )
        conn.commit()
        conn.close()

        # Now check metrics
        m = db_env.exp_service.metrics(exp.id)

        # Exposures = all topics (both matching and non-matching get exposed)
        assert m.variant_a.exposures == len(variant_a_topics)
        assert m.variant_b.exposures == len(variant_b_topics)

        # All topics match "gpt" so hits == exposures
        assert m.variant_a.hits == len(variant_a_topics)
        assert m.variant_b.hits == len(variant_b_topics)

        # hit_rate = hits / exposures = 1.0
        assert m.variant_a.hit_rate == 1.0
        assert m.variant_b.hit_rate == 1.0

        # Feedback for variant a
        assert m.variant_a.feedback_good == 2
        assert m.variant_a.feedback_bad == 1
        assert m.variant_a.precision == round(2 / 3, 4)

        # No feedback for variant b
        assert m.variant_b.feedback_good == 0
        assert m.variant_b.feedback_bad == 0
        assert m.variant_b.precision == 0.0


# ---------------------------------------------------------------------------
# AC6: Duplicate tick does not duplicate exposure
# ---------------------------------------------------------------------------


class TestNoDuplicateExposure:
    """AC6: same topic ticked twice does not create duplicate exposure."""

    def test_repeated_tick_no_duplicate_exposure(self, db_env):
        live_rule = WatchRule(
            name="r1", enabled=True, source_expr="latest",
            include_keywords=("gpt",),
        )
        db_env.store.upsert_rule(live_rule, event="save")

        va_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        vb_payload = json.dumps({
            "name": "r1", "enabled": True, "source_expr": "latest",
            "include_keywords": ["gpt"], "threshold": 1.0, "weight": 1.0,
        })
        exp = db_env.exp_service.create("exp1", "r1", va_payload, vb_payload)
        db_env.exp_service.start(exp.id)

        item = _item(topic_id=1000, title="gpt news")

        # Run tick twice
        for _ in range(2):
            push = _PushStrategy()
            runtime = _make_runtime([item], db_env.settings, db_env.store, db_env.exp_service, push)
            asyncio.run(run_scan_tick(
                runtime=runtime,
                store=db_env.store,
                service_provider=lambda: None,
            ))

        # Exposure should only be recorded once (INSERT OR IGNORE)
        conn = sqlite3.connect(db_env.db_path)
        exposures = conn.execute(
            "SELECT COUNT(*) FROM web_admin_experiment_exposures WHERE experiment_id = ? AND topic_id = ?",
            (exp.id, 1000),
        ).fetchone()[0]
        assert exposures == 1
        conn.close()
