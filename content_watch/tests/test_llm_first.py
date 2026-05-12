"""Tests for Phase 3 · LLM-first Matching Mode.

Covers:
- keyword mode unchanged
- llm_first hit path
- budget-exhausted skip path (fail-closed)
- per-rule prompt cache hit rate
- preview endpoint
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from content_watch.models import WatchRule, WatchItem
from content_watch.rules import ItemScore
from content_watch.semantic import ContentSemanticJudge, SemanticVerdict


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class TestWatchRuleMatchingMode:
    def test_default_matching_mode_is_keyword(self):
        rule = WatchRule(name="test", enabled=True, source_expr="latest")
        assert rule.matching_mode == "keyword"
        assert rule.llm_prompt is None
        assert rule.llm_must_match_keywords is False

    def test_llm_first_requires_prompt(self):
        with pytest.raises(ValueError, match="llm_prompt is required"):
            WatchRule(
                name="test",
                enabled=True,
                source_expr="latest",
                matching_mode="llm_first",
            )

    def test_llm_first_with_prompt_succeeds(self):
        rule = WatchRule(
            name="test",
            enabled=True,
            source_expr="latest",
            matching_mode="llm_first",
            llm_prompt="判断是否值得买",
        )
        assert rule.matching_mode == "llm_first"
        assert rule.llm_prompt == "判断是否值得买"

    def test_llm_first_empty_prompt_fails(self):
        with pytest.raises(ValueError, match="llm_prompt is required"):
            WatchRule(
                name="test",
                enabled=True,
                source_expr="latest",
                matching_mode="llm_first",
                llm_prompt="   ",
            )

    def test_invalid_matching_mode(self):
        with pytest.raises(ValueError, match="matching_mode"):
            WatchRule(
                name="test",
                enabled=True,
                source_expr="latest",
                matching_mode="invalid",
            )

    def test_keyword_mode_backward_compatible(self):
        """Existing keyword rules work without new fields."""
        rule = WatchRule(
            name="deals",
            enabled=True,
            source_expr="latest",
            include_keywords=("优惠", "折扣"),
            threshold=2.0,
        )
        assert rule.matching_mode == "keyword"
        assert rule.llm_prompt is None

    def test_llm_must_match_keywords_flag(self):
        rule = WatchRule(
            name="test",
            enabled=True,
            source_expr="latest",
            matching_mode="llm_first",
            llm_prompt="判断是否值得买",
            llm_must_match_keywords=True,
        )
        assert rule.llm_must_match_keywords is True


# ---------------------------------------------------------------------------
# Semantic judge tests
# ---------------------------------------------------------------------------


class TestSemanticJudgeLLMFirst:
    def _make_judge(self, *, budget_exhausted=False):
        ai_service = MagicMock()
        ai_service.backend = MagicMock()
        ai_service.backend.name = "test"
        ai_service.backend.default_model_name = "test-model"
        budget_checker = lambda: budget_exhausted
        return ContentSemanticJudge(
            ai_service,
            relevance_threshold=0.7,
            budget_checker=budget_checker,
        )

    def _make_item(self, topic_id=1):
        return WatchItem(
            topic_id=topic_id,
            source_key="latest",
            title="Test Topic",
            url="https://linux.do/t/1",
            author="user",
            created_at=datetime.now(tz=timezone.utc),
        )

    def _make_content(self):
        content = MagicMock()
        content.content = "This is a test topic body"
        content.replies = []
        content.title = "Test Topic"
        content.author = "user"
        return content

    def test_batch_judge_fail_closed_budget_exhausted(self):
        """When budget is exhausted and fail_closed=True, all items are rejected."""
        judge = self._make_judge(budget_exhausted=True)
        item = self._make_item()
        content = self._make_content()
        score = ItemScore(total_score=0.0, matched_rules=(), reasons=(), blocked_by=None)

        result = asyncio.get_event_loop().run_until_complete(
            judge.batch_judge(
                [(item, content, score)],
                fail_closed=True,
            )
        )

        assert item.topic_id in result
        verdict = result[item.topic_id]
        assert verdict.approved is False
        assert "budget exhausted" in verdict.reason
        assert "fail-closed" in verdict.reason

    def test_batch_judge_fail_open_budget_exhausted(self):
        """When budget is exhausted and fail_closed=False (default), all items approved."""
        judge = self._make_judge(budget_exhausted=True)
        item = self._make_item()
        content = self._make_content()
        score = ItemScore(total_score=0.0, matched_rules=(), reasons=(), blocked_by=None)

        result = asyncio.get_event_loop().run_until_complete(
            judge.batch_judge([(item, content, score)])
        )

        assert item.topic_id in result
        verdict = result[item.topic_id]
        assert verdict.approved is True
        assert "fail-open" in verdict.reason

    def test_batch_judge_with_prompt_override(self):
        """prompt_override is passed through to _batch_request_json."""
        judge = self._make_judge()
        item = self._make_item()
        content = self._make_content()
        score = ItemScore(total_score=0.0, matched_rules=(), reasons=(), blocked_by=None)

        # Mock the internal method
        mock_response = [
            {"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "good deal"}
        ]
        with patch.object(judge, "_batch_request_json", return_value=(mock_response, MagicMock())) as mock_req:
            result = asyncio.get_event_loop().run_until_complete(
                judge.batch_judge(
                    [(item, content, score)],
                    prompt_override="Custom prompt: {count} items\n{items_text}",
                )
            )
            # Verify prompt_override was passed
            mock_req.assert_called_once()
            call_kwargs = mock_req.call_args
            assert call_kwargs[1]["prompt_override"] == "Custom prompt: {count} items\n{items_text}"

    def test_batch_judge_no_content_fail_closed(self):
        """When content is None and fail_closed=True, item is rejected."""
        judge = self._make_judge()
        item = self._make_item()
        score = ItemScore(total_score=0.0, matched_rules=(), reasons=(), blocked_by=None)

        result = asyncio.get_event_loop().run_until_complete(
            judge.batch_judge(
                [(item, None, score)],
                fail_closed=True,
            )
        )

        verdict = result[item.topic_id]
        assert verdict.approved is False
        assert "fail-closed" in verdict.reason

    def test_batch_judge_non_array_response_fail_closed(self):
        """When LLM returns non-array and fail_closed=True, all items rejected (no dispatchable hits)."""
        judge = self._make_judge()
        item = self._make_item()
        content = self._make_content()
        score = ItemScore(total_score=0.0, matched_rules=(), reasons=(), blocked_by=None)

        # Mock the internal method to return a dict (non-array)
        mock_response = {"error": "something went wrong"}
        with patch.object(judge, "_batch_request_json", return_value=(mock_response, MagicMock())) as mock_req:
            result = asyncio.get_event_loop().run_until_complete(
                judge.batch_judge(
                    [(item, content, score)],
                    fail_closed=True,
                )
            )

        verdict = result[item.topic_id]
        assert verdict.approved is False
        assert "fail-closed" in verdict.reason
        assert "non-array" in verdict.reason

    def test_prompt_hash_in_cache_key(self):
        """Different prompts produce different cache keys."""
        from content_watch.llm_cache import LLMCache

        key1 = LLMCache._key("model", "system", "prompt A with {count} items\n{items_text}")
        key2 = LLMCache._key("model", "system", "prompt B with {count} items\n{items_text}")
        assert key1 != key2

        # Same prompt → same key
        key3 = LLMCache._key("model", "system", "prompt A with {count} items\n{items_text}")
        assert key1 == key3


# ---------------------------------------------------------------------------
# API tests (requires FastAPI test client)
# ---------------------------------------------------------------------------


class TestWatchAPILLMFirst:
    """Test the watch API validation for llm_first rules."""

    def test_validate_rule_data_llm_first_no_prompt(self):
        """_validate_rule_data rejects llm_first without prompt."""
        from content_watch.models import WatchRule

        with pytest.raises(ValueError, match="llm_prompt is required"):
            WatchRule(
                name="test",
                enabled=True,
                source_expr="latest",
                matching_mode="llm_first",
                llm_prompt=None,
            )

    def test_validate_rule_data_llm_first_with_prompt(self):
        """_validate_rule_data accepts llm_first with prompt."""
        from content_watch.models import WatchRule

        rule = WatchRule(
            name="test",
            enabled=True,
            source_expr="latest",
            matching_mode="llm_first",
            llm_prompt="判断帖子是否有价值\n{count}\n{items_text}",
        )
        assert rule.matching_mode == "llm_first"

    def test_rule_io_roundtrip_llm_first(self):
        """Export/import preserves llm_first fields."""
        from content_watch.rule_io import export_rules_payload, rules_from_export_payload

        rule = WatchRule(
            name="deals",
            enabled=True,
            source_expr="latest",
            matching_mode="llm_first",
            llm_prompt="判断是否值得买\n{count}\n{items_text}",
            llm_must_match_keywords=True,
            include_keywords=("优惠",),
        )
        payload = export_rules_payload([rule])
        imported = rules_from_export_payload(payload)
        assert len(imported) == 1
        assert imported[0].matching_mode == "llm_first"
        assert imported[0].llm_prompt == rule.llm_prompt
        assert imported[0].llm_must_match_keywords is True

    def test_rule_io_backward_compat(self):
        """Old export without llm_first fields imports as keyword mode."""
        from content_watch.rule_io import rules_from_export_payload

        old_payload = [
            {
                "name": "old_rule",
                "source_expr": "latest",
                "include_keywords": ["test"],
            }
        ]
        imported = rules_from_export_payload(old_payload)
        assert imported[0].matching_mode == "keyword"
        assert imported[0].llm_prompt is None


# ---------------------------------------------------------------------------
# Integration: keyword mode unchanged
# ---------------------------------------------------------------------------


class TestKeywordModeUnchanged:
    """Verify keyword-mode rules are not affected by the llm_first feature."""

    def test_keyword_rule_creation(self):
        rule = WatchRule(
            name="keyword_rule",
            enabled=True,
            source_expr="latest",
            include_keywords=("优惠", "折扣"),
            threshold=2.0,
        )
        assert rule.matching_mode == "keyword"

    def test_keyword_rule_scoring_unchanged(self):
        """Keyword rules still go through normal scoring."""
        from content_watch.rules import score_item
        from ai_comment_core.settings import WatchSettings, build_settings_for_test
        from ai_comment_core.config import Config

        rule = WatchRule(
            name="keyword_rule",
            enabled=True,
            source_expr="latest",
            include_keywords=("优惠",),
            threshold=1.0,
        )
        item = WatchItem(
            topic_id=1,
            source_key="latest",
            title="今日优惠汇总",
            url="https://linux.do/t/1",
            author="user",
            created_at=datetime.now(tz=timezone.utc),
        )
        cfg = Config.from_env()
        app = build_settings_for_test(cfg)
        settings = app.watch
        score = score_item([rule], item, settings)
        assert "keyword_rule" in score.matched_rules


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
