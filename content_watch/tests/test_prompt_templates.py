"""Tests for prompt template extraction and customization."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ai_comment_core.api_scraper import Reply, TopicContent

from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import (
    ContentSemanticJudge,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_USER_PROMPT_TEMPLATE,
)


def _item(topic_id: int = 42) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title="GPU coupon",
        url=f"https://linux.do/t/x/{topic_id}",
        author="alice",
        created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
    )


def _content(topic_id: int = 42) -> TopicContent:
    return TopicContent(
        topic_id=topic_id,
        title="GPU coupon",
        content="This post is about GPU coupons for cloud computing.",
        replies=[Reply(user_id=2, username="bob", content="Nice find!", created_at="2026-05-07T00:00:00Z")],
        reply_count=1,
    )


def _score() -> ItemScore:
    return ItemScore(
        total_score=3.0,
        matched_rules=("coupon",),
        reasons=(
            Reason(
                rule_name="coupon",
                matcher="include_keyword",
                target_field="title",
                matched_value="coupon",
                contribution=3.0,
            ),
        ),
        signal_score=3.0,
    )


class _FakeAIResult:
    provider = "fake"
    model = "fake-model"
    prompt_tokens = 10
    completion_tokens = 5
    total_tokens = 15


class _FakeBackend:
    name = "fake"
    default_model_name = "fake-model"


class _FakeAIService:
    def __init__(self, response=None):
        self.backend = _FakeBackend()
        self._response = response or [{"topic_id": 42, "is_relevant": True, "confidence": 0.9, "reason": "ok"}]
        self.last_system_prompt = None
        self.last_user_prompt = None

    def request_json(self, *, system_prompt, user_prompt, **kwargs):
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt
        return self._response, _FakeAIResult()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestDefaultPromptsProduceExpectedOutput:
    """Default template must render the watch relevance contract."""

    def test_default_system_prompt_value(self):
        assert DEFAULT_SYSTEM_PROMPT == "你是论坛帖子相关性审查器，只返回 JSON 数组。"

    def test_default_user_prompt_template_renders(self):
        items_text = "section1\n\nsection2"
        result = DEFAULT_USER_PROMPT_TEMPLATE.format(count=2, items_text=items_text)
        assert "请判断以下 2 个帖子是否关于**免费赠送AI服务或公益AI站**" in result
        assert "免费赠送AI模型token、额度、API密钥" in result
        assert "AI工具使用技巧、编程实践（非赠送）" in result
        assert "section1\n\nsection2" in result
        assert '{"topic_id": ..., "is_relevant": true/false' in result
        assert "请只返回 JSON 数组：[{...}, ...]" in result

    def test_batch_prompt_matches_default_template(self):
        """The rendered prompt must include the default relevance instructions and item facts."""
        ai = _FakeAIService()
        judge = ContentSemanticJudge(ai, relevance_threshold=0.7)
        items = [(_item(), _content(), _score())]
        prompt = judge._build_batch_prompt(items)

        assert prompt.startswith("请判断以下 1 个帖子是否关于**免费赠送AI服务或公益AI站**")
        assert "公益站上线、开放注册、恢复服务" in prompt
        assert "纯粹的中转站付费推广（无免费内容）" in prompt
        assert '{"topic_id": ..., "is_relevant": true/false, "confidence": 0.0-1.0, "reason": "一句话原因"}' in prompt
        assert "[帖子] topic_id: 42" in prompt
        assert "标题: GPU coupon" in prompt
        assert "命中关键词: coupon" in prompt
        assert "请只返回 JSON 数组：[{...}, ...]" in prompt


class TestCustomSystemPrompt:
    """Custom system prompt is used in batch requests."""

    def test_custom_system_prompt_used(self):
        ai = _FakeAIService()
        judge = ContentSemanticJudge(ai, system_prompt="Custom system prompt")
        items = [(_item(), _content(), _score())]
        judge._batch_request_json(items)
        assert ai.last_system_prompt == "Custom system prompt"

    def test_reconfigure_system_prompt(self):
        ai = _FakeAIService()
        judge = ContentSemanticJudge(ai)
        judge.reconfigure(system_prompt="Updated prompt")
        items = [(_item(), _content(), _score())]
        judge._batch_request_json(items)
        assert ai.last_system_prompt == "Updated prompt"


class TestCustomUserPromptTemplate:
    """Custom user prompt template renders with {count} and {items_text}."""

    def test_custom_template_renders(self):
        ai = _FakeAIService()
        custom_tpl = "Judge {count} posts:\n{items_text}\nReturn JSON."
        judge = ContentSemanticJudge(ai, user_prompt_template=custom_tpl)
        items = [(_item(), _content(), _score())]
        prompt = judge._build_batch_prompt(items)
        assert prompt.startswith("Judge 1 posts:")
        assert "Return JSON." in prompt
        assert "[帖子] topic_id: 42" in prompt

    def test_reconfigure_user_prompt_template(self):
        ai = _FakeAIService()
        judge = ContentSemanticJudge(ai)
        custom_tpl = "Evaluate {count} items:\n{items_text}\nDone."
        judge.reconfigure(user_prompt_template=custom_tpl)
        items = [(_item(), _content(), _score())]
        prompt = judge._build_batch_prompt(items)
        assert prompt.startswith("Evaluate 1 items:")
        assert "Done." in prompt


class TestPreviewEndpoint:
    """Preview endpoint returns rendered text."""

    def _make_client(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from web_admin.auth.models import Role, User
        from web_admin.routers.admin import router, _admin_dep

        app = FastAPI()
        test_user = User(id=1, username="test", password_hash="x", role=Role.admin, created_at="2026-01-01")
        app.dependency_overrides[_admin_dep] = lambda: test_user
        app.include_router(router)
        return TestClient(app)

    def test_preview_with_defaults(self):
        client = self._make_client()
        resp = client.post("/admin/prompt-preview", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert data["system_prompt"] == DEFAULT_SYSTEM_PROMPT
        assert "示例帖子标题" in data["user_prompt"]
        assert "{count}" not in data["user_prompt"]

    def test_preview_with_custom_template(self):
        client = self._make_client()
        resp = client.post("/admin/prompt-preview", json={
            "system_prompt": "Custom sys",
            "user_prompt_template": "Check {count} posts:\n{items_text}",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["system_prompt"] == "Custom sys"
        assert "Check 1 posts:" in data["user_prompt"]

    def test_preview_invalid_template(self):
        client = self._make_client()
        resp = client.post("/admin/prompt-preview", json={
            "user_prompt_template": "Bad template {unknown_var}",
        })
        assert resp.status_code == 422
