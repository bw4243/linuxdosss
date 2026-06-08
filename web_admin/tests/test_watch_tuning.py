"""Tests for watch semi-automatic tuning service and API."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient


def _migrations_dir() -> str:
    return os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "ai_comment_core",
        "migrations",
    )


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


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

    def test_quality_summary_can_limit_to_recent_feedback_window(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=1001,
            title="old irrelevant approved hit",
            stage="enriched_hit",
            disposition="hit",
            label="irrelevant",
            rule_name="ai",
            rule_hash="old",
        )
        _insert_eval_observation(
            conn,
            topic_id=1002,
            title="recent relevant approved hit",
            stage="enriched_hit",
            disposition="hit",
            label="relevant",
            rule_name="ai",
            rule_hash="new",
        )
        conn.commit()
        conn.close()

        summary = WatchTuningService(migrated_db).quality_summary("ai", feedback_limit=1)

        assert summary.feedback_total == 1
        assert summary.approved_hits_relevant == 1
        assert summary.approved_hits_irrelevant == 0
        assert summary.approved_precision == 1.0


class TestLowSignalTitleClassifier:
    def test_classifies_account_resource_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("助力高考 500刀 GPT 5.5 速蹬")

        assert result.is_low_signal is True
        assert result.category == "account_resource"
        assert "速蹬" in result.reason

    def test_classifies_login_verification_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("codex 手机验证")

        assert result.is_low_signal is True
        assert result.category == "login_verification"

    def test_classifies_kyc_verification_bypass_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("测试帮佬们过一下claude的KYC，跳验证了的看过来")

        assert result.is_low_signal is True
        assert result.category == "login_verification"

    def test_classifies_relay_api_access_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("请问现在有稳定好用的 gpt-image2中转API么")

        assert result.is_low_signal is True
        assert result.category == "relay_api_access"

    def test_does_not_classify_model_research_as_low_signal(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("连续扩散语言模型 Continuous DLM 来了吗")

        assert result.is_low_signal is False
        assert result.category is None

    def test_does_not_classify_api_plugin_market_as_relay_access(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("Codex++ 修复 API插件市场不全")

        assert result.is_low_signal is False
        assert result.category is None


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

    def test_marks_team_account_tokens_high_risk(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        service = WatchTuningService(migrated_db)

        for token in ("team", "plus", "sso"):
            risk, can_apply, _reason = service.classify_risk(
                {
                    "suggestion_type": "add_keyword",
                    "proposed_change": {"include_keyword": token},
                    "support_count": 3,
                }
            )

            assert risk == "high"
            assert can_apply is False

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

    def test_rejected_suggestion_is_not_regenerated_immediately(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=111,
            title="硬件原理图PCB直接可以一键生成嵌入式开发程序",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        service = WatchTuningService(migrated_db)
        first = service.generate_suggestions("ai")
        assert len(first) == 1

        conn = sqlite3.connect(migrated_db)
        conn.execute(
            "UPDATE watch_tuning_suggestions SET status = 'rejected' WHERE id = ?",
            (first[0].id,),
        )
        conn.commit()
        conn.close()

        second = service.generate_suggestions("ai")
        pending = service.list_suggestions(rule_name="ai", status="pending")

        assert second == []
        assert pending == []

    def test_generates_low_risk_keyword_for_repeated_unmatched_entity(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        first_id = _insert_eval_observation(
            conn,
            topic_id=12,
            title="Anthropic releases new model",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        second_id = _insert_eval_observation(
            conn,
            topic_id=13,
            title="Notion criticizes Anthropic pricing",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")
        keyword = [s for s in suggestions if s.suggestion_type == "add_keyword"][0]

        assert keyword.proposed_change == {"include_keyword": "anthropic"}
        assert keyword.evidence_observation_ids == [first_id, second_id]
        assert keyword.risk_level == "low"
        assert keyword.can_apply is True

    def test_suppresses_low_signal_phrase_suggestion(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=301,
            title="无限TEAM，启动",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")

        assert suggestions == []

    def test_keeps_non_low_signal_repeated_entity_keyword_suggestion(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        for topic_id in (401, 402):
            _insert_eval_observation(
                conn,
                topic_id=topic_id,
                title="Anthropic 新模型能力讨论",
                stage="unmatched_sample",
                disposition="unmatched",
                label="relevant",
                rule_name=None,
                rule_hash=None,
            )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")
        keyword_suggestions = [
            s for s in suggestions if s.suggestion_type == "add_keyword"
        ]

        assert len(keyword_suggestions) == 1
        assert keyword_suggestions[0].proposed_change == {"include_keyword": "anthropic"}

    def test_generates_exclude_keyword_from_irrelevant_keyword_hits(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        obs_id = _insert_eval_observation(
            conn,
            topic_id=14,
            title="GPT refund request for Apple gift card",
            stage="enriched_hit",
            disposition="hit",
            label="irrelevant",
            second_pass_score=4.0,
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")
        exclude = [s for s in suggestions if s.suggestion_type == "add_exclude_keyword"][0]

        assert exclude.proposed_change == {"exclude_keyword": "refund"}
        assert exclude.evidence_observation_ids == [obs_id]
        assert exclude.risk_level == "medium"

    def test_generates_threshold_adjustment_when_approved_precision_is_low(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=15,
            title="codex relevant",
            stage="enriched_hit",
            disposition="hit",
            label="relevant",
            second_pass_score=3.0,
        )
        bad_ids = [
            _insert_eval_observation(
                conn,
                topic_id=16,
                title="gpt refund one",
                stage="enriched_hit",
                disposition="hit",
                label="irrelevant",
                second_pass_score=4.0,
            ),
            _insert_eval_observation(
                conn,
                topic_id=17,
                title="gpt refund two",
                stage="enriched_hit",
                disposition="hit",
                label="irrelevant",
                second_pass_score=4.5,
            ),
        ]
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")
        threshold = [s for s in suggestions if s.suggestion_type == "adjust_threshold"][0]

        assert threshold.proposed_change["threshold"] == 4.6
        assert threshold.evidence_observation_ids == bad_ids
        assert threshold.risk_level == "medium"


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

        result = service.validate_suggestion(
            suggestion.id,
            user="admin",
            run_noop_scan=False,
        )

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

        result = service.validate_suggestion(
            suggestion.id,
            user="admin",
            run_noop_scan=False,
        )

        assert result["passed"] is False
        assert result["requires_noop_scan"] is True
        assert result["notify_count"] is None

    def test_validation_reports_regression_and_dry_score_results(self, migrated_db):
        from content_watch.models import WatchRule
        from content_watch.store import WatchStore
        from web_admin.services.watch_tuning import WatchTuningService

        WatchStore(migrated_db).upsert_rule(
            WatchRule(
                name="ai",
                enabled=True,
                source_expr="latest",
                include_keywords=("gpt",),
                threshold=1.0,
            )
        )
        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=18,
            title="Anthropic releases model",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        _insert_eval_observation(
            conn,
            topic_id=19,
            title="life topic",
            stage="unmatched_sample",
            disposition="unmatched",
            label="irrelevant",
            rule_name=None,
            rule_hash=None,
        )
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

        result = service.validate_suggestion(
            suggestion.id,
            user="admin",
            run_noop_scan=False,
        )

        assert result["passed"] is True
        assert result["regression"]["passed"] is True
        assert result["dry_score"]["evaluated"] == 2
        assert result["dry_score"]["relevant_matches"] == 1
        assert result["dry_score"]["irrelevant_matches"] == 0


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

        result = service.validate_suggestion(
            suggestion.id,
            user="admin",
            run_noop_scan=True,
        )

        assert result["passed"] is True
        assert result["notify_count"] == 0
        assert result["fetched_count"] == 30
        assert result["new_hit_titles"] == ["Continuous DLM"]

    def test_default_noop_validation_method_is_used_when_no_runner_injected(
        self,
        migrated_db,
    ):
        from web_admin.services.watch_tuning import WatchTuningService

        service = WatchTuningService(migrated_db)
        calls = []

        def fake_default_noop():
            calls.append("called")
            return {
                "fetched_count": 1,
                "hit_count": 1,
                "llm_rejected_count": 0,
                "notify_count": 0,
                "source_health": {},
                "new_hit_titles": ["one"],
            }

        service.run_noop_validation_scan = fake_default_noop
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

        result = service.validate_suggestion(
            suggestion.id,
            user="admin",
            run_noop_scan=True,
        )

        assert calls == ["called"]
        assert result["passed"] is True
        assert result["fetched_count"] == 1


class TestApplyRollback:
    def test_apply_low_risk_keyword_and_rollback(self, migrated_db):
        from content_watch.models import WatchRule
        from content_watch.store import WatchStore
        from web_admin.services.watch_tuning import WatchTuningService

        store = WatchStore(migrated_db)
        store.upsert_rule(
            WatchRule(
                name="ai",
                enabled=True,
                source_expr="latest",
                include_keywords=("gpt",),
                threshold=1.0,
            )
        )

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
        assert rollback["regression"]["passed"] is True
        assert restored.include_keywords == ("gpt",)

    def test_apply_medium_phrase_after_noop_validation(self, migrated_db):
        from content_watch.models import WatchRule
        from content_watch.store import WatchStore
        from web_admin.services.watch_tuning import WatchTuningService

        WatchStore(migrated_db).upsert_rule(
            WatchRule(
                name="ai",
                enabled=True,
                source_expr="latest",
                include_keywords=("gpt",),
                threshold=1.0,
            )
        )

        service = WatchTuningService(migrated_db)
        service.noop_scan_runner = lambda: {
            "fetched_count": 30,
            "hit_count": 10,
            "llm_rejected_count": 1,
            "notify_count": 0,
            "source_health": {},
            "new_hit_titles": ["Continuous DLM"],
        }
        suggestion = service._persist_suggestion(
            rule_name="ai",
            rule_hash="hash-ai-v1",
            suggestion_type="add_phrase_or_regex",
            proposed_change={"phrase": "Continuous DLM"},
            evidence_observation_ids=[],
            reason="medium phrase",
            expected_benefit="recall",
            potential_risk="single sample",
            support_count=1,
        )

        service.validate_suggestion(suggestion.id, user="admin", run_noop_scan=True)
        applied = service.apply_suggestion(suggestion.id, user="admin")
        rule = WatchStore(migrated_db).get_rule_by_name("ai")

        assert applied.status == "applied"
        assert "Continuous DLM" in rule.include_keywords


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
            token = client.post(
                "/auth/login",
                json={"username": "admin", "password": "admin123"},
            ).json()["access_token"]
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
            token = client.post(
                "/auth/login",
                json={"username": "admin", "password": "admin123"},
            ).json()["access_token"]
            resp = client.get(
                "/watch/tuning/suggestions?rule=ai&generate=true",
                headers=_auth(token),
            )

        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_lists_persisted_suggestions_without_regenerating(self, tmp_path):
        from web_admin.app import create_app
        from web_admin.config import WebAdminConfig
        from web_admin.services.watch_tuning import WatchTuningService

        config = WebAdminConfig(
            db_path=str(tmp_path / "api-list.db"),
            secret_key="test-secret",
            dev_mode=True,
            migrations_dir=_migrations_dir(),
        )
        app = create_app(config)
        with TestClient(app) as client:
            token = client.post(
                "/auth/login",
                json={"username": "admin", "password": "admin123"},
            ).json()["access_token"]
            WatchTuningService(config.db_path)._persist_suggestion(
                rule_name="ai",
                rule_hash="hash-ai-v1",
                suggestion_type="add_phrase_or_regex",
                proposed_change={"phrase": "Continuous DLM"},
                evidence_observation_ids=[],
                reason="persisted",
                expected_benefit="recall",
                potential_risk="medium",
                support_count=1,
            )

            resp = client.get("/watch/tuning/suggestions?rule=ai", headers=_auth(token))

        assert resp.status_code == 200
        assert len(resp.json()["items"]) == 1
        assert resp.json()["items"][0]["reason"] == "persisted"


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
        assert (
            payload["samples"]["irrelevant_no_keyword_match"][0]["observation_id"]
            == irrelevant_id
        )
        assert (
            payload["samples"]["llm_rejected_keyword_hits"][0]["observation_id"]
            == rejected_id
        )
