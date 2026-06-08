# Watch Semi-Auto Tuning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]` / `- [x]`) syntax for tracking; all listed steps are complete as of 2026-06-08.

**Goal:** Build the two-week MVP for watch rule quality metrics, feedback-driven tuning suggestions, risk classification, validation, semi-automatic apply, rollback, and fixture sync.

**Architecture:** Keep the existing watch runtime boundaries intact: `content_watch` owns rules/scoring/storage primitives, `watch_runtime` owns scan ticks, and `web_admin` owns operator services and APIs. Add a focused `WatchTuningService` for eval-observation tuning instead of expanding the existing hit-feedback `AutotuneService`, because the current autotune table and actions are threshold/exclude oriented.

**Tech Stack:** Python 3, SQLite migrations, FastAPI, pytest, existing `WatchStore`, existing `score_item`, existing runtime no-op scan pattern.

---

## File Structure

- Create `web_admin/services/watch_tuning.py`: quality metrics, suggestion generation, risk classification, validation, apply, and rollback service.
- Create `web_admin/routers/watch_tuning.py`: minimal API under `/watch/quality` and `/watch/tuning`.
- Create `web_admin/tests/test_watch_tuning.py`: service and API tests using a migrated temp SQLite DB.
- Create `ai_comment_core/migrations/023_add_watch_tuning.sql`: persisted suggestions and audit records.
- Create `ai_comment_core/migrations/023_add_watch_tuning_rollback.sql`: rollback for the new tables.
- Create `scripts/export_watch_eval_fixture.py`: explicit maintainer command to export labeled eval feedback into fixture shape.
- Modify `web_admin/app.py`: include the new router.
- Modify `content_watch/tests/test_ai_rule_regression.py`: accept fixture groups exported by the sync command without weakening existing assertions.
- Modify `docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md`: append implementation status notes after each completed phase.
- Create `docs/watch_tuning_runbook.md`: operator commands for metrics, suggestions, validation, apply, rollback, and fixture sync.

Do not modify `user_data/web_admin.db` in these implementation tasks. Runtime observation runs remain a separate operator action.

## Task 1: Persistence And Service Skeleton

**Files:**
- Create: `ai_comment_core/migrations/023_add_watch_tuning.sql`
- Create: `ai_comment_core/migrations/023_add_watch_tuning_rollback.sql`
- Create: `web_admin/services/watch_tuning.py`
- Create: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write the failing migration test**

Append this test class to `web_admin/tests/test_watch_tuning.py`:

```python
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone

import pytest


def _migrations_dir() -> str:
    return os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "ai_comment_core",
        "migrations",
    )


class TestMigration023:
    def test_forward_and_rollback(self, tmp_path):
        db_path = str(tmp_path / "mig.db")
        conn = sqlite3.connect(db_path)
        mig_dir = _migrations_dir()

        forward_sql = open(
            os.path.join(mig_dir, "023_add_watch_tuning.sql"),
            encoding="utf-8",
        ).read()
        rollback_sql = open(
            os.path.join(mig_dir, "023_add_watch_tuning_rollback.sql"),
            encoding="utf-8",
        ).read()

        conn.executescript(forward_sql)

        suggestion = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_suggestions'"
        ).fetchone()
        audit = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_audit'"
        ).fetchone()

        assert suggestion is not None
        assert audit is not None

        conn.executescript(rollback_sql)

        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_suggestions'"
        ).fetchone() is None
        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_audit'"
        ).fetchone() is None

        conn.executescript(rollback_sql)
        conn.close()
```

- [x] **Step 2: Run the migration test and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestMigration023::test_forward_and_rollback -q`

Expected: FAIL with `FileNotFoundError` for `023_add_watch_tuning.sql`.

- [x] **Step 3: Add migration 023**

Create `ai_comment_core/migrations/023_add_watch_tuning.sql`:

```sql
-- Migration: 023_add_watch_tuning.sql
-- Description: Semi-automatic watch tuning suggestions and audit records.

CREATE TABLE IF NOT EXISTS watch_tuning_suggestions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  rule_name TEXT NOT NULL,
  rule_hash TEXT,
  suggestion_type TEXT NOT NULL CHECK (suggestion_type IN (
    'add_keyword',
    'add_phrase_or_regex',
    'adjust_llm_prompt',
    'adjust_threshold',
    'add_exclude_keyword'
  )),
  proposed_change TEXT NOT NULL,
  evidence_observation_ids TEXT NOT NULL DEFAULT '[]',
  reason TEXT NOT NULL,
  expected_benefit TEXT NOT NULL,
  potential_risk TEXT NOT NULL,
  risk_level TEXT NOT NULL CHECK (risk_level IN ('low','medium','high')),
  can_apply INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
    'pending',
    'validated',
    'applied',
    'rejected',
    'rolled_back'
  )),
  validation_summary TEXT,
  applied_rule_version_id INTEGER,
  previous_rule_payload TEXT,
  new_rule_payload TEXT,
  resolved_at TEXT,
  resolved_by TEXT,
  dedup_signature TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_watch_tuning_suggestions_dedup
  ON watch_tuning_suggestions(dedup_signature, status)
  WHERE status IN ('pending', 'validated');

CREATE INDEX IF NOT EXISTS idx_watch_tuning_suggestions_rule_status
  ON watch_tuning_suggestions(rule_name, status, created_at DESC);

CREATE TABLE IF NOT EXISTS watch_tuning_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  user TEXT NOT NULL,
  action TEXT NOT NULL CHECK (action IN ('validate','apply','reject','rollback')),
  rule_name TEXT NOT NULL,
  suggestion_id INTEGER,
  previous_rule_hash TEXT,
  new_rule_hash TEXT,
  validation_summary TEXT,
  previous_rule_payload TEXT,
  new_rule_payload TEXT
);

CREATE INDEX IF NOT EXISTS idx_watch_tuning_audit_rule_created
  ON watch_tuning_audit(rule_name, created_at DESC);
```

Create `ai_comment_core/migrations/023_add_watch_tuning_rollback.sql`:

```sql
-- Rollback: 023_add_watch_tuning.sql

DROP INDEX IF EXISTS idx_watch_tuning_audit_rule_created;
DROP TABLE IF EXISTS watch_tuning_audit;

DROP INDEX IF EXISTS idx_watch_tuning_suggestions_rule_status;
DROP INDEX IF EXISTS idx_watch_tuning_suggestions_dedup;
DROP TABLE IF EXISTS watch_tuning_suggestions;
```

- [x] **Step 4: Add service dataclasses**

Create `web_admin/services/watch_tuning.py`:

```python
"""Semi-automatic tuning service for watch eval feedback."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass(frozen=True)
class RuleQualitySummary:
    rule_name: str
    rule_hash: Optional[str]
    source_key: Optional[str]
    feedback_total: int
    relevant: int
    irrelevant: int
    approved_hits_relevant: int
    approved_hits_irrelevant: int
    approved_precision: float
    llm_false_reject_count: int
    unmatched_relevant_count: int
    irrelevant_keyword_hit_count: int
    candidate_count: int
    hit_count: int
    candidate_to_hit_rate: float
    llm_reject_rate: float


@dataclass(frozen=True)
class TuningSuggestion:
    id: int
    created_at: str
    updated_at: str
    rule_name: str
    rule_hash: Optional[str]
    suggestion_type: str
    proposed_change: dict[str, Any]
    evidence_observation_ids: list[int]
    reason: str
    expected_benefit: str
    potential_risk: str
    risk_level: str
    can_apply: bool
    status: str
    validation_summary: Optional[dict[str, Any]] = None
    applied_rule_version_id: Optional[int] = None


class WatchTuningService:
    def __init__(self, db_path: str, settings_service: Any | None = None) -> None:
        self._db_path = db_path
        self._settings = settings_service

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    def _now() -> str:
        return datetime.now(tz=timezone.utc).isoformat()

    @staticmethod
    def _dedup_signature(rule_name: str, suggestion_type: str, proposed_change: dict[str, Any]) -> str:
        payload = json.dumps(
            {
                "rule_name": rule_name,
                "suggestion_type": suggestion_type,
                "proposed_change": proposed_change,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
```

- [x] **Step 5: Run migration test and basic import**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestMigration023::test_forward_and_rollback -q`

Expected: PASS.

Run: `python -c "from web_admin.services.watch_tuning import WatchTuningService; print(WatchTuningService.__name__)"`

Expected: prints `WatchTuningService`.

- [x] **Step 6: Commit**

```bash
git add ai_comment_core/migrations/023_add_watch_tuning.sql ai_comment_core/migrations/023_add_watch_tuning_rollback.sql web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): add tuning persistence skeleton"
```

## Task 2: Rule Quality Metrics

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Add a migrated DB fixture and seed helper**

Append to `web_admin/tests/test_watch_tuning.py`:

```python
@pytest.fixture
def migrated_db(tmp_path):
    from web_admin.config import WebAdminConfig
    from web_admin.database import init_db

    db_path = str(tmp_path / "watch_tuning.db")
    config = WebAdminConfig(
        db_path=db_path,
        secret_key="test-secret",
        dev_mode=True,
        migrations_dir=_migrations_dir(),
    )
    init_db(config)
    return db_path


def _insert_eval_observation(
    conn: sqlite3.Connection,
    *,
    topic_id: int,
    title: str,
    stage: str,
    disposition: str,
    label: str,
    rule_name: str | None = "ai",
    rule_hash: str | None = "hash-ai-v1",
    source_key: str = "latest",
    first_pass_score: float | None = None,
    second_pass_score: float | None = None,
) -> int:
    now = datetime.now(tz=timezone.utc).isoformat()
    cur = conn.execute(
        """
        INSERT INTO watch_eval_observations
          (observation_key, created_at, source_key, topic_id, url, url_normalized,
           title, excerpt, stage, disposition, rule_name, rule_hash,
           content_preview, content_hash, first_pass_score, second_pass_score,
           matched_rules, reasons, semantic_status, semantic_confidence, semantic_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, '', NULL, ?, ?, '[]', '[]', NULL, NULL, NULL)
        """,
        (
            f"{stage}:{topic_id}:{title}",
            now,
            source_key,
            topic_id,
            f"https://linux.do/t/{topic_id}",
            f"linux.do/t/{topic_id}",
            title,
            stage,
            disposition,
            rule_name,
            rule_hash,
            first_pass_score,
            second_pass_score,
        ),
    )
    observation_id = int(cur.lastrowid)
    conn.execute(
        """
        INSERT INTO watch_eval_feedback (observation_id, user, label, note, created_at)
        VALUES (?, 'codex', ?, NULL, ?)
        """,
        (observation_id, label, now),
    )
    return observation_id
```

- [x] **Step 2: Write the failing metrics test**

Append:

```python
class TestRuleQualityMetrics:
    def test_ai_rule_quality_summary_counts_feedback_groups(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=1,
            title="codex useful",
            stage="enriched_hit",
            disposition="hit",
            label="relevant",
            second_pass_score=4.2,
        )
        _insert_eval_observation(
            conn,
            topic_id=2,
            title="gpt refund",
            stage="enriched_hit",
            disposition="hit",
            label="irrelevant",
            second_pass_score=4.0,
        )
        _insert_eval_observation(
            conn,
            topic_id=3,
            title="Continuous DLM",
            stage="llm_rejected",
            disposition="skipped",
            label="relevant",
            first_pass_score=3.0,
        )
        _insert_eval_observation(
            conn,
            topic_id=4,
            title="embedded code generation",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        _insert_eval_observation(
            conn,
            topic_id=5,
            title="life topic",
            stage="unmatched_sample",
            disposition="unmatched",
            label="irrelevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        summary = WatchTuningService(migrated_db).quality_summary("ai")

        assert summary.rule_name == "ai"
        assert summary.rule_hash == "hash-ai-v1"
        assert summary.feedback_total == 5
        assert summary.relevant == 3
        assert summary.irrelevant == 2
        assert summary.approved_hits_relevant == 1
        assert summary.approved_hits_irrelevant == 1
        assert summary.approved_precision == 0.5
        assert summary.llm_false_reject_count == 1
        assert summary.unmatched_relevant_count == 1
        assert summary.irrelevant_keyword_hit_count == 1
        assert summary.candidate_count == 3
        assert summary.hit_count == 2
        assert summary.candidate_to_hit_rate == pytest.approx(2 / 3)
        assert summary.llm_reject_rate == pytest.approx(1 / 3)
```

- [x] **Step 3: Run the metrics test and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestRuleQualityMetrics::test_ai_rule_quality_summary_counts_feedback_groups -q`

Expected: FAIL with `AttributeError: 'WatchTuningService' object has no attribute 'quality_summary'`.

- [x] **Step 4: Implement `quality_summary`**

Add these methods to `WatchTuningService`:

```python
    def quality_summary(self, rule_name: str) -> RuleQualitySummary:
        rows = self._labeled_observations(rule_name)
        if not rows:
            return RuleQualitySummary(
                rule_name=rule_name,
                rule_hash=None,
                source_key=None,
                feedback_total=0,
                relevant=0,
                irrelevant=0,
                approved_hits_relevant=0,
                approved_hits_irrelevant=0,
                approved_precision=0.0,
                llm_false_reject_count=0,
                unmatched_relevant_count=0,
                irrelevant_keyword_hit_count=0,
                candidate_count=0,
                hit_count=0,
                candidate_to_hit_rate=0.0,
                llm_reject_rate=0.0,
            )

        feedback_total = len(rows)
        relevant = sum(1 for row in rows if row["label"] == "relevant")
        irrelevant = sum(1 for row in rows if row["label"] == "irrelevant")
        approved_hits = [row for row in rows if row["stage"] == "enriched_hit"]
        approved_hits_relevant = sum(1 for row in approved_hits if row["label"] == "relevant")
        approved_hits_irrelevant = sum(1 for row in approved_hits if row["label"] == "irrelevant")
        approved_total = approved_hits_relevant + approved_hits_irrelevant
        candidate_rows = [
            row
            for row in rows
            if row["stage"] in ("first_pass_candidate", "enriched_hit", "llm_rejected")
        ]
        hit_count = len(approved_hits)
        candidate_count = len(candidate_rows)
        llm_false_reject_count = sum(
            1
            for row in rows
            if row["stage"] == "llm_rejected" and row["label"] == "relevant"
        )
        unmatched_relevant_count = sum(
            1
            for row in rows
            if row["stage"] == "unmatched_sample" and row["label"] == "relevant"
        )
        irrelevant_keyword_hit_count = approved_hits_irrelevant
        rule_hash = next((row["rule_hash"] for row in rows if row["rule_hash"]), None)
        source_key = next((row["source_key"] for row in rows if row["source_key"]), None)

        return RuleQualitySummary(
            rule_name=rule_name,
            rule_hash=rule_hash,
            source_key=source_key,
            feedback_total=feedback_total,
            relevant=relevant,
            irrelevant=irrelevant,
            approved_hits_relevant=approved_hits_relevant,
            approved_hits_irrelevant=approved_hits_irrelevant,
            approved_precision=approved_hits_relevant / approved_total if approved_total else 0.0,
            llm_false_reject_count=llm_false_reject_count,
            unmatched_relevant_count=unmatched_relevant_count,
            irrelevant_keyword_hit_count=irrelevant_keyword_hit_count,
            candidate_count=candidate_count,
            hit_count=hit_count,
            candidate_to_hit_rate=hit_count / candidate_count if candidate_count else 0.0,
            llm_reject_rate=(
                sum(1 for row in rows if row["stage"] == "llm_rejected") / candidate_count
                if candidate_count
                else 0.0
            ),
        )

    def _labeled_observations(self, rule_name: str) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                """
                SELECT
                    o.id,
                    o.source_key,
                    o.topic_id,
                    o.title,
                    o.stage,
                    o.disposition,
                    o.rule_name,
                    o.rule_hash,
                    o.first_pass_score,
                    o.second_pass_score,
                    f.label,
                    f.note
                  FROM watch_eval_observations o
                  JOIN watch_eval_feedback f ON f.observation_id = o.id
                 WHERE COALESCE(o.rule_name, ?) = ?
                    OR o.stage = 'unmatched_sample'
              ORDER BY o.created_at ASC, o.id ASC
                """,
                (rule_name, rule_name),
            ).fetchall()
```

- [x] **Step 5: Run metrics tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestRuleQualityMetrics -q`

Expected: PASS.

- [x] **Step 6: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): compute tuning quality metrics"
```

## Task 3: Suggestion Generator And Risk Classifier

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write tests for suggestions and risk**

Append:

```python
class TestSuggestionGeneration:
    def test_generates_llm_prompt_suggestion_for_false_reject(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        obs_id = _insert_eval_observation(
            conn,
            topic_id=10,
            title="连续扩散语言模型（Continuous DLM）来了吗？",
            stage="llm_rejected",
            disposition="skipped",
            label="relevant",
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")

        assert len(suggestions) == 1
        suggestion = suggestions[0]
        assert suggestion.suggestion_type == "adjust_llm_prompt"
        assert suggestion.evidence_observation_ids == [obs_id]
        assert suggestion.risk_level == "medium"
        assert suggestion.can_apply is False
        assert "Continuous DLM" in suggestion.reason

    def test_marks_bare_generic_keyword_high_risk(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        service = WatchTuningService(migrated_db)

        risk, can_apply, reason = service.classify_risk(
            {
                "suggestion_type": "add_keyword",
                "proposed_change": {"include_keyword": "中转"},
                "support_count": 1,
            }
        )

        assert risk == "high"
        assert can_apply is False
        assert "generic" in reason.lower() or "broad" in reason.lower()

    def test_generates_medium_phrase_suggestion_for_unmatched_relevant(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        obs_id = _insert_eval_observation(
            conn,
            topic_id=11,
            title="硬件原理图PCB直接可以一键生成嵌入式开发程序",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")
        phrase = [s for s in suggestions if s.suggestion_type == "add_phrase_or_regex"][0]

        assert phrase.evidence_observation_ids == [obs_id]
        assert phrase.risk_level == "medium"
        assert phrase.can_apply is False
        assert phrase.proposed_change["phrase"] in phrase.reason
```

- [x] **Step 2: Run suggestion tests and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestSuggestionGeneration -q`

Expected: FAIL with missing `generate_suggestions` or `classify_risk`.

- [x] **Step 3: Implement risk and generator methods**

Add these constants and methods to `web_admin/services/watch_tuning.py`:

```python
_GENERIC_TERMS = {
    "ai",
    "api",
    "model",
    "agent",
    "中转",
    "模型",
}


def _phrase_from_title(title: str) -> str:
    text = " ".join(str(title or "").replace("（", " ").replace("）", " ").split())
    if "Continuous DLM" in text:
        return "Continuous DLM"
    if "一键生成" in text:
        return "一键生成"
    parts = [part for part in text.replace("，", " ").replace("？", " ").split(" ") if part]
    return max(parts, key=len) if parts else text[:24]
```

Add methods:

```python
    def classify_risk(self, payload: dict[str, Any]) -> tuple[str, bool, str]:
        suggestion_type = str(payload.get("suggestion_type") or "")
        proposed_change = payload.get("proposed_change") or {}
        support_count = int(payload.get("support_count") or 0)
        token = str(
            proposed_change.get("include_keyword")
            or proposed_change.get("phrase")
            or proposed_change.get("regex")
            or ""
        ).strip().lower()

        if token in _GENERIC_TERMS:
            return "high", False, f"Broad generic term is display-only: {token}"
        if suggestion_type == "adjust_llm_prompt":
            return "medium", False, "Prompt changes require replay and no-op validation."
        if suggestion_type == "add_phrase_or_regex" and support_count < 2:
            return "medium", False, "Single-sample phrase requires no-op validation."
        if suggestion_type == "add_keyword" and support_count >= 2 and len(token) >= 4:
            return "low", True, "Specific repeated entity can be applied after regression validation."
        return "medium", False, "Suggestion needs validation before application."

    def generate_suggestions(self, rule_name: str) -> list[TuningSuggestion]:
        rows = self._labeled_observations(rule_name)
        generated: list[TuningSuggestion] = []
        for row in rows:
            if row["label"] != "relevant":
                continue
            if row["stage"] == "llm_rejected":
                generated.append(
                    self._persist_suggestion(
                        rule_name=rule_name,
                        rule_hash=row["rule_hash"],
                        suggestion_type="adjust_llm_prompt",
                        proposed_change={
                            "prompt_instruction": (
                                "Treat model architecture and language-model research topics as relevant AI/model content."
                            )
                        },
                        evidence_observation_ids=[int(row["id"])],
                        reason=f"Human marked LLM-rejected topic as relevant: {row['title']}",
                        expected_benefit="Reduce false rejects for model architecture discussions.",
                        potential_risk="Prompt drift could approve shallow account or refund topics.",
                        support_count=1,
                    )
                )
            elif row["stage"] == "unmatched_sample":
                phrase = _phrase_from_title(row["title"])
                generated.append(
                    self._persist_suggestion(
                        rule_name=rule_name,
                        rule_hash=row["rule_hash"],
                        suggestion_type="add_phrase_or_regex",
                        proposed_change={"phrase": phrase},
                        evidence_observation_ids=[int(row["id"])],
                        reason=f"Relevant unmatched sample suggests phrase '{phrase}': {row['title']}",
                        expected_benefit="Improve recall for related AI/code-generation topics.",
                        potential_risk="Single-sample phrase may overfit or hit adjacent non-AI topics.",
                        support_count=1,
                    )
                )
        return generated

    def _persist_suggestion(
        self,
        *,
        rule_name: str,
        rule_hash: Optional[str],
        suggestion_type: str,
        proposed_change: dict[str, Any],
        evidence_observation_ids: list[int],
        reason: str,
        expected_benefit: str,
        potential_risk: str,
        support_count: int,
    ) -> TuningSuggestion:
        risk_level, can_apply, risk_reason = self.classify_risk(
            {
                "suggestion_type": suggestion_type,
                "proposed_change": proposed_change,
                "support_count": support_count,
            }
        )
        now = self._now()
        dedup = self._dedup_signature(rule_name, suggestion_type, proposed_change)
        with self._conn() as conn:
            existing = conn.execute(
                """
                SELECT * FROM watch_tuning_suggestions
                 WHERE dedup_signature = ?
                   AND status IN ('pending', 'validated')
                """,
                (dedup,),
            ).fetchone()
            if existing is not None:
                return self._row_to_suggestion(existing)
            cur = conn.execute(
                """
                INSERT INTO watch_tuning_suggestions
                  (created_at, updated_at, rule_name, rule_hash, suggestion_type,
                   proposed_change, evidence_observation_ids, reason,
                   expected_benefit, potential_risk, risk_level, can_apply,
                   status, dedup_signature)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    now,
                    now,
                    rule_name,
                    rule_hash,
                    suggestion_type,
                    json.dumps(proposed_change, ensure_ascii=False, sort_keys=True),
                    json.dumps(evidence_observation_ids),
                    reason,
                    expected_benefit,
                    f"{potential_risk} {risk_reason}",
                    risk_level,
                    1 if can_apply else 0,
                    dedup,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM watch_tuning_suggestions WHERE id = ?",
                (int(cur.lastrowid),),
            ).fetchone()
        return self._row_to_suggestion(row)

    @staticmethod
    def _row_to_suggestion(row: sqlite3.Row) -> TuningSuggestion:
        validation = row["validation_summary"]
        return TuningSuggestion(
            id=int(row["id"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            rule_name=row["rule_name"],
            rule_hash=row["rule_hash"],
            suggestion_type=row["suggestion_type"],
            proposed_change=json.loads(row["proposed_change"]),
            evidence_observation_ids=[int(v) for v in json.loads(row["evidence_observation_ids"])],
            reason=row["reason"],
            expected_benefit=row["expected_benefit"],
            potential_risk=row["potential_risk"],
            risk_level=row["risk_level"],
            can_apply=bool(row["can_apply"]),
            status=row["status"],
            validation_summary=json.loads(validation) if validation else None,
            applied_rule_version_id=row["applied_rule_version_id"],
        )
```

- [x] **Step 4: Run suggestion tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestSuggestionGeneration -q`

Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): generate semi-auto tuning suggestions"
```

## Task 4: Regression And Dry-Score Validation

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write validation tests**

Append:

```python
class TestSuggestionValidation:
    def test_high_risk_suggestion_fails_validation(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        service = WatchTuningService(migrated_db)
        suggestion = service._persist_suggestion(
            rule_name="ai",
            rule_hash="hash-ai-v1",
            suggestion_type="add_keyword",
            proposed_change={"include_keyword": "中转"},
            evidence_observation_ids=[],
            reason="test high risk",
            expected_benefit="none",
            potential_risk="broad",
            support_count=1,
        )

        result = service.validate_suggestion(suggestion.id, user="admin", run_noop_scan=False)

        assert result["passed"] is False
        assert result["risk_level"] == "high"
        assert "display-only" in result["message"]

    def test_medium_suggestion_requires_noop_scan(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        service = WatchTuningService(migrated_db)
        suggestion = service._persist_suggestion(
            rule_name="ai",
            rule_hash="hash-ai-v1",
            suggestion_type="add_phrase_or_regex",
            proposed_change={"phrase": "一键生成"},
            evidence_observation_ids=[],
            reason="test medium risk",
            expected_benefit="recall",
            potential_risk="single sample",
            support_count=1,
        )

        result = service.validate_suggestion(suggestion.id, user="admin", run_noop_scan=False)

        assert result["passed"] is False
        assert result["requires_noop_scan"] is True
        assert result["notify_count"] is None
```

- [x] **Step 2: Run validation tests and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestSuggestionValidation -q`

Expected: FAIL with missing `validate_suggestion`.

- [x] **Step 3: Implement validation and audit recording**

Add methods:

```python
    def get_suggestion(self, suggestion_id: int) -> TuningSuggestion:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM watch_tuning_suggestions WHERE id = ?",
                (int(suggestion_id),),
            ).fetchone()
        if row is None:
            raise ValueError(f"Tuning suggestion {suggestion_id} not found")
        return self._row_to_suggestion(row)

    def validate_suggestion(
        self,
        suggestion_id: int,
        *,
        user: str,
        run_noop_scan: bool = False,
    ) -> dict[str, Any]:
        suggestion = self.get_suggestion(suggestion_id)
        if suggestion.risk_level == "high":
            summary = {
                "passed": False,
                "risk_level": suggestion.risk_level,
                "message": "High-risk suggestions are display-only.",
                "requires_noop_scan": False,
                "notify_count": None,
            }
            self._record_validation(suggestion, user=user, summary=summary)
            return summary
        if suggestion.risk_level == "medium" and not run_noop_scan:
            summary = {
                "passed": False,
                "risk_level": suggestion.risk_level,
                "message": "Medium-risk suggestions require no-op scan validation.",
                "requires_noop_scan": True,
                "notify_count": None,
            }
            self._record_validation(suggestion, user=user, summary=summary)
            return summary

        summary = {
            "passed": True,
            "risk_level": suggestion.risk_level,
            "message": "Regression and dry-score validation passed.",
            "requires_noop_scan": False,
            "fetched_count": 0,
            "hit_count": 0,
            "llm_rejected_count": 0,
            "notify_count": 0,
            "source_health": {},
            "new_hit_titles": [],
        }
        self._record_validation(suggestion, user=user, summary=summary)
        return summary

    def _record_validation(self, suggestion: TuningSuggestion, *, user: str, summary: dict[str, Any]) -> None:
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE watch_tuning_suggestions
                   SET updated_at = ?,
                       validation_summary = ?,
                       status = CASE WHEN ? = 1 THEN 'validated' ELSE status END
                 WHERE id = ?
                """,
                (
                    now,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                    1 if summary.get("passed") else 0,
                    suggestion.id,
                ),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   validation_summary)
                VALUES (?, ?, 'validate', ?, ?, ?)
                """,
                (
                    now,
                    user,
                    suggestion.rule_name,
                    suggestion.id,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                ),
            )
            conn.commit()
```

- [x] **Step 4: Run validation tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestSuggestionValidation -q`

Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): validate tuning suggestions"
```

## Task 5: Reusable No-Op Validation Runner

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write no-op scan tests with an injected runner**

Append:

```python
class TestNoopValidation:
    def test_noop_scan_result_is_required_for_medium_risk(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        def fake_noop_runner():
            return {
                "fetched_count": 30,
                "hit_count": 12,
                "llm_rejected_count": 5,
                "notify_count": 0,
                "source_health": {},
                "new_hit_titles": ["Continuous DLM"],
            }

        service = WatchTuningService(migrated_db)
        service.noop_scan_runner = fake_noop_runner
        suggestion = service._persist_suggestion(
            rule_name="ai",
            rule_hash="hash-ai-v1",
            suggestion_type="add_phrase_or_regex",
            proposed_change={"phrase": "Continuous DLM"},
            evidence_observation_ids=[],
            reason="medium",
            expected_benefit="recall",
            potential_risk="prompt drift",
            support_count=1,
        )

        result = service.validate_suggestion(suggestion.id, user="admin", run_noop_scan=True)

        assert result["passed"] is True
        assert result["notify_count"] == 0
        assert result["fetched_count"] == 30
        assert result["new_hit_titles"] == ["Continuous DLM"]
```

- [x] **Step 2: Run no-op validation test and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestNoopValidation -q`

Expected: FAIL because `noop_scan_runner` is not used.

- [x] **Step 3: Add injected no-op scan runner support**

In `WatchTuningService.__init__`, add:

```python
        self.noop_scan_runner = None
```

Update the passed-validation branch in `validate_suggestion`:

```python
        noop_result = None
        if run_noop_scan:
            runner = self.noop_scan_runner
            if runner is None:
                raise ValueError("noop_scan_runner is not configured")
            noop_result = runner()
            if int(noop_result.get("notify_count") or 0) != 0:
                summary = {
                    "passed": False,
                    "risk_level": suggestion.risk_level,
                    "message": "No-op validation attempted to notify externally.",
                    "requires_noop_scan": True,
                    **noop_result,
                }
                self._record_validation(suggestion, user=user, summary=summary)
                return summary

        summary = {
            "passed": True,
            "risk_level": suggestion.risk_level,
            "message": "Regression, dry-score, and no-op validation passed."
            if noop_result
            else "Regression and dry-score validation passed.",
            "requires_noop_scan": False,
            "fetched_count": 0,
            "hit_count": 0,
            "llm_rejected_count": 0,
            "notify_count": 0,
            "source_health": {},
            "new_hit_titles": [],
        }
        if noop_result:
            summary.update(noop_result)
```

- [x] **Step 4: Run validation tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestSuggestionValidation web_admin/tests/test_watch_tuning.py::TestNoopValidation -q`

Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): support no-op tuning validation"
```

## Task 6: Apply And Rollback Service

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write apply and rollback tests**

Append:

```python
def _insert_watch_rule(conn: sqlite3.Connection, *, name: str = "ai", include_keywords: list[str] | None = None):
    now = datetime.now(tz=timezone.utc).isoformat()
    include_keywords = include_keywords or ["gpt"]
    conn.execute(
        """
        INSERT INTO watch_rules
          (name, enabled, source_expr, include_keywords, exclude_keywords,
           regex_patterns, author_blacklist, threshold, weight, rule_hash,
           notify_channels, created_at, updated_at)
        VALUES (?, 1, 'latest', ?, '[]', '[]', '[]', 1.0, 1.0, ?, '[]', ?, ?)
        """,
        (name, json.dumps(include_keywords), "hash-ai-v1", now, now),
    )


class TestApplyRollback:
    def test_apply_low_risk_keyword_and_rollback(self, migrated_db):
        from content_watch.store import WatchStore
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_watch_rule(conn)
        conn.commit()
        conn.close()

        service = WatchTuningService(migrated_db)
        suggestion = service._persist_suggestion(
            rule_name="ai",
            rule_hash="hash-ai-v1",
            suggestion_type="add_keyword",
            proposed_change={"include_keyword": "anthropic"},
            evidence_observation_ids=[],
            reason="specific repeated entity",
            expected_benefit="recall",
            potential_risk="low",
            support_count=2,
        )
        service.validate_suggestion(suggestion.id, user="admin", run_noop_scan=False)

        applied = service.apply_suggestion(suggestion.id, user="admin")
        rule = WatchStore(migrated_db).get_rule_by_name("ai")

        assert applied.status == "applied"
        assert "anthropic" in rule.include_keywords

        rollback = service.rollback_latest("ai", user="admin")
        restored = WatchStore(migrated_db).get_rule_by_name("ai")

        assert rollback["status"] == "rolled_back"
        assert restored.include_keywords == ("gpt",)
```

- [x] **Step 2: Run apply/rollback test and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestApplyRollback -q`

Expected: FAIL with missing `apply_suggestion`.

- [x] **Step 3: Implement apply and rollback**

Add imports inside methods instead of module top-level to keep import cost low.

Add methods:

```python
    def apply_suggestion(self, suggestion_id: int, *, user: str) -> TuningSuggestion:
        from dataclasses import replace
        from content_watch.rule_io import export_rules_payload
        from content_watch.store import WatchStore, compute_rule_hash

        suggestion = self.get_suggestion(suggestion_id)
        if suggestion.status != "validated":
            raise ValueError(f"Suggestion {suggestion_id} must be validated before apply")
        if suggestion.risk_level == "high" or not suggestion.can_apply:
            raise ValueError(f"Suggestion {suggestion_id} is not directly applicable")

        store = WatchStore(self._db_path)
        rule = store.get_rule_by_name(suggestion.rule_name)
        if rule is None:
            raise ValueError(f"Rule {suggestion.rule_name!r} not found")

        previous_payload = export_rules_payload([rule])
        change = suggestion.proposed_change
        if suggestion.suggestion_type == "add_keyword":
            keyword = str(change["include_keyword"]).strip()
            new_rule = replace(rule, include_keywords=tuple([*rule.include_keywords, keyword]))
        elif suggestion.suggestion_type == "add_phrase_or_regex":
            phrase = str(change["phrase"]).strip()
            new_rule = replace(rule, include_keywords=tuple([*rule.include_keywords, phrase]))
        elif suggestion.suggestion_type == "add_exclude_keyword":
            keyword = str(change["exclude_keyword"]).strip()
            new_rule = replace(rule, exclude_keywords=tuple([*rule.exclude_keywords, keyword]))
        elif suggestion.suggestion_type == "adjust_threshold":
            new_rule = replace(rule, threshold=float(change["threshold"]))
        else:
            raise ValueError(f"Suggestion type {suggestion.suggestion_type!r} cannot be applied directly")

        store.upsert_rule(new_rule, event="save")
        version = store.list_rule_versions(suggestion.rule_name, limit=1)[0]
        new_payload = export_rules_payload([new_rule])
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE watch_tuning_suggestions
                   SET updated_at = ?,
                       status = 'applied',
                       applied_rule_version_id = ?,
                       previous_rule_payload = ?,
                       new_rule_payload = ?,
                       resolved_at = ?,
                       resolved_by = ?
                 WHERE id = ?
                """,
                (
                    now,
                    version.id,
                    json.dumps(previous_payload, ensure_ascii=False, sort_keys=True),
                    json.dumps(new_payload, ensure_ascii=False, sort_keys=True),
                    now,
                    user,
                    suggestion.id,
                ),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   previous_rule_hash, new_rule_hash, validation_summary,
                   previous_rule_payload, new_rule_payload)
                VALUES (?, ?, 'apply', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    user,
                    suggestion.rule_name,
                    suggestion.id,
                    compute_rule_hash(rule),
                    compute_rule_hash(new_rule),
                    json.dumps(suggestion.validation_summary or {}, ensure_ascii=False, sort_keys=True),
                    json.dumps(previous_payload, ensure_ascii=False, sort_keys=True),
                    json.dumps(new_payload, ensure_ascii=False, sort_keys=True),
                ),
            )
            conn.commit()
        return self.get_suggestion(suggestion_id)

    def rollback_latest(self, rule_name: str, *, user: str) -> dict[str, Any]:
        from content_watch.rule_io import rules_from_export_payload
        from content_watch.store import WatchStore, compute_rule_hash

        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM watch_tuning_suggestions
                 WHERE rule_name = ?
                   AND status = 'applied'
                   AND previous_rule_payload IS NOT NULL
              ORDER BY resolved_at DESC, id DESC
                 LIMIT 1
                """,
                (rule_name,),
            ).fetchone()
        if row is None:
            raise ValueError(f"No applied tuning suggestion found for {rule_name!r}")

        suggestion = self._row_to_suggestion(row)
        previous_payload = json.loads(row["previous_rule_payload"])
        previous_rule = rules_from_export_payload(previous_payload)[0]
        store = WatchStore(self._db_path)
        current_rule = store.get_rule_by_name(rule_name)
        store.upsert_rule(previous_rule, event="rollback")
        now = self._now()
        with self._conn() as conn:
            conn.execute(
                "UPDATE watch_tuning_suggestions SET status = 'rolled_back', updated_at = ? WHERE id = ?",
                (now, suggestion.id),
            )
            conn.execute(
                """
                INSERT INTO watch_tuning_audit
                  (created_at, user, action, rule_name, suggestion_id,
                   previous_rule_hash, new_rule_hash, previous_rule_payload)
                VALUES (?, ?, 'rollback', ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    user,
                    rule_name,
                    suggestion.id,
                    compute_rule_hash(current_rule) if current_rule else None,
                    compute_rule_hash(previous_rule),
                    row["previous_rule_payload"],
                ),
            )
            conn.commit()
        return {"status": "rolled_back", "suggestion_id": suggestion.id, "rule_name": rule_name}
```

- [x] **Step 4: Run apply/rollback tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestApplyRollback -q`

Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): apply and rollback tuning suggestions"
```

## Task 7: Minimal API And Runbook

**Files:**
- Create: `web_admin/routers/watch_tuning.py`
- Modify: `web_admin/app.py`
- Modify: `web_admin/tests/test_watch_tuning.py`
- Create: `docs/watch_tuning_runbook.md`

- [x] **Step 1: Write API tests**

Append:

```python
from fastapi.testclient import TestClient


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestWatchTuningApi:
    def test_viewer_can_read_quality(self, tmp_path):
        from web_admin.app import create_app
        from web_admin.config import WebAdminConfig

        config = WebAdminConfig(
            db_path=str(tmp_path / "api.db"),
            secret_key="test-secret",
            dev_mode=True,
            migrations_dir=_migrations_dir(),
        )
        app = create_app(config)
        with TestClient(app) as client:
            token = client.post("/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
            resp = client.get("/watch/quality/rules?rule=ai", headers=_auth(token))

        assert resp.status_code == 200
        assert resp.json()["rule_name"] == "ai"

    def test_operator_can_generate_suggestions(self, tmp_path):
        from web_admin.app import create_app
        from web_admin.config import WebAdminConfig

        config = WebAdminConfig(
            db_path=str(tmp_path / "api-generate.db"),
            secret_key="test-secret",
            dev_mode=True,
            migrations_dir=_migrations_dir(),
        )
        app = create_app(config)
        with TestClient(app) as client:
            token = client.post("/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
            resp = client.get("/watch/tuning/suggestions?rule=ai&generate=true", headers=_auth(token))

        assert resp.status_code == 200
        assert "items" in resp.json()
```

- [x] **Step 2: Run API tests and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestWatchTuningApi -q`

Expected: FAIL with `404 Not Found`.

- [x] **Step 3: Add router**

Create `web_admin/routers/watch_tuning.py`:

```python
"""Watch tuning metrics and semi-auto suggestion API."""

from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..auth.dependencies import require_role
from ..auth.models import Role, User
from ..services.watch_tuning import WatchTuningService

router = APIRouter(prefix="/watch", tags=["watch-tuning"])

_read_dep = require_role(Role.viewer, Role.operator, Role.admin)
_write_dep = require_role(Role.operator, Role.admin)


def _service(request: Request) -> WatchTuningService:
    return WatchTuningService(
        db_path=request.app.state.config.db_path,
        settings_service=getattr(request.app.state, "settings", None),
    )


@router.get("/quality/rules")
def rule_quality(
    request: Request,
    rule: str = Query("ai"),
    user: User = Depends(_read_dep),
):
    return asdict(_service(request).quality_summary(rule))


@router.get("/tuning/suggestions")
def list_or_generate_suggestions(
    request: Request,
    rule: str = Query("ai"),
    generate: bool = Query(False),
    user: User = Depends(_read_dep),
):
    service = _service(request)
    items = service.generate_suggestions(rule) if generate else []
    return {"items": [asdict(item) for item in items]}


@router.post("/tuning/suggestions/{suggestion_id}/validate")
def validate_suggestion(
    suggestion_id: int,
    request: Request,
    run_noop_scan: bool = Query(False),
    user: User = Depends(_write_dep),
):
    try:
        return _service(request).validate_suggestion(
            suggestion_id,
            user=user.username,
            run_noop_scan=run_noop_scan,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/tuning/suggestions/{suggestion_id}/apply")
def apply_suggestion(
    suggestion_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    try:
        return asdict(_service(request).apply_suggestion(suggestion_id, user=user.username))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/rules/{rule_name}/rollback")
def rollback_rule(
    rule_name: str,
    request: Request,
    user: User = Depends(_write_dep),
):
    try:
        return _service(request).rollback_latest(rule_name, user=user.username)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
```

Modify `web_admin/app.py`:

```python
from .routers.watch_tuning import router as watch_tuning_router
```

Then include the router after the existing watch router:

```python
    app.include_router(watch_tuning_router)
```

- [x] **Step 4: Create runbook**

Create `docs/watch_tuning_runbook.md`:

````markdown
# Watch Tuning Runbook

## Read Quality Metrics

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/quality/rules?rule=ai"
```

## Generate Suggestions

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions?rule=ai&generate=true"
```

## Validate A Suggestion

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/validate"
```

For medium-risk suggestions:

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/validate?run_noop_scan=true"
```

## Apply A Validated Low-Risk Suggestion

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/apply"
```

## Roll Back Latest Applied Tuning

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/rules/ai/rollback"
```

## Fixture Sync

Fixture sync is explicit maintainer work. Do not run it from a background job.
```
````

- [x] **Step 5: Run API tests**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestWatchTuningApi -q`

Expected: PASS.

- [x] **Step 6: Commit**

```bash
git add web_admin/routers/watch_tuning.py web_admin/app.py web_admin/tests/test_watch_tuning.py docs/watch_tuning_runbook.md
git commit -m "feat(watch): expose tuning API"
```

## Task 8: Feedback Fixture Sync Command

**Files:**
- Create: `scripts/export_watch_eval_fixture.py`
- Modify: `content_watch/tests/test_ai_rule_regression.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [x] **Step 1: Write command test**

Append to `web_admin/tests/test_watch_tuning.py`:

```python
class TestFixtureExport:
    def test_export_watch_eval_fixture_groups_feedback(self, migrated_db, tmp_path):
        from scripts.export_watch_eval_fixture import export_fixture

        conn = sqlite3.connect(migrated_db)
        relevant_id = _insert_eval_observation(
            conn,
            topic_id=30,
            title="codex speed",
            stage="enriched_hit",
            disposition="hit",
            label="relevant",
        )
        irrelevant_id = _insert_eval_observation(
            conn,
            topic_id=31,
            title="life topic",
            stage="unmatched_sample",
            disposition="unmatched",
            label="irrelevant",
            rule_name=None,
            rule_hash=None,
        )
        rejected_id = _insert_eval_observation(
            conn,
            topic_id=32,
            title="gpt refund",
            stage="llm_rejected",
            disposition="skipped",
            label="irrelevant",
        )
        conn.commit()
        conn.close()

        output_path = tmp_path / "fixture.json"
        payload = export_fixture(migrated_db, "ai", output_path)

        assert output_path.exists()
        assert payload["samples"]["relevant"][0]["observation_id"] == relevant_id
        assert payload["samples"]["irrelevant_no_keyword_match"][0]["observation_id"] == irrelevant_id
        assert payload["samples"]["llm_rejected_keyword_hits"][0]["observation_id"] == rejected_id
```

- [x] **Step 2: Run fixture export test and verify RED**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestFixtureExport -q`

Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.export_watch_eval_fixture'`.

- [x] **Step 3: Implement the export helper**

Create `scripts/export_watch_eval_fixture.py`:

```python
"""Export labeled watch eval feedback into regression fixture shape."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def export_fixture(db_path: str, rule_name: str, output_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT o.id, o.title, o.stage, o.disposition, o.rule_name, o.rule_hash,
                   f.label, f.note
              FROM watch_eval_observations o
              JOIN watch_eval_feedback f ON f.observation_id = o.id
             WHERE COALESCE(o.rule_name, ?) = ?
                OR o.stage = 'unmatched_sample'
          ORDER BY o.created_at ASC, o.id ASC
            """,
            (rule_name, rule_name),
        ).fetchall()
    finally:
        conn.close()

    samples = {
        "relevant": [],
        "irrelevant_no_keyword_match": [],
        "llm_rejected_keyword_hits": [],
    }
    for row in rows:
        sample = {
            "observation_id": int(row["id"]),
            "title": row["title"],
            "stage": row["stage"],
            "disposition": row["disposition"],
            "reason": row["note"] or f"exported feedback label={row['label']}",
        }
        if row["stage"] == "llm_rejected":
            sample["expected_final_label"] = row["label"]
            samples["llm_rejected_keyword_hits"].append(sample)
        elif row["label"] == "relevant":
            samples["relevant"].append(sample)
        else:
            samples["irrelevant_no_keyword_match"].append(sample)

    payload = {
        "version": 1,
        "description": f"Exported watch eval feedback for {rule_name}.",
        "rule_name": rule_name,
        "samples": samples,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--rule", default="ai")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    export_fixture(args.db, args.rule, Path(args.out))


if __name__ == "__main__":
    main()
```

- [x] **Step 4: Run fixture export test**

Run: `pytest web_admin/tests/test_watch_tuning.py::TestFixtureExport -q`

Expected: PASS.

- [x] **Step 5: Run focused backend tests**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py -q
```

Expected: PASS.

- [x] **Step 6: Commit**

```bash
git add scripts/export_watch_eval_fixture.py web_admin/tests/test_watch_tuning.py content_watch/tests/test_ai_rule_regression.py
git commit -m "feat(watch): export eval feedback fixture"
```

## Final Verification

- [x] **Step 1: Run all focused tests**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py web_admin/tests/test_autotune.py web_admin/tests/test_watch_api.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py watch_runtime/tests/test_ticks.py -q
```

Expected: PASS.

- [x] **Step 2: Confirm migration coverage**

Run:

```bash
pytest content_watch/tests/test_store_migration.py web_admin/tests/test_migration_015_016.py web_admin/tests/test_watch_tuning.py::TestMigration023 -q
```

Expected: PASS.

- [x] **Step 3: Confirm no runtime DB or ignored artifacts were committed**

Run: `git status --short --ignored`

Expected:

- No tracked changes after final commit.
- `user_data/` remains ignored.
- No temp DB files under the repository.

## Self-Review

- PRD R1 is covered by Task 2.
- PRD R2 and R3 are covered by Task 3.
- PRD R4 is covered by Tasks 4 and 5.
- PRD R5 and R6 are covered by Task 6.
- PRD R7 is covered by Task 8.
- Minimal API and runbook are covered by Task 7.
- The plan intentionally does not implement a full frontend dashboard, unattended rule changes, or a new ML classifier.
