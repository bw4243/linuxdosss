"""Unit tests for :mod:`content_watch.semantic`."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ai_comment_core.api_scraper import Reply, TopicContent

from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.semantic import ContentSemanticJudge


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _item() -> WatchItem:
    return WatchItem(
        topic_id=42,
        source_key="latest",
        title="GPU coupon",
        url="https://linux.do/t/x/42",
        author="alice",
        created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
    )


def _content(*, body: str, replies: list[Reply] | None = None) -> TopicContent:
    replies = replies or []
    return TopicContent(
        topic_id=42,
        title="GPU coupon",
        content=body,
        replies=replies,
        reply_count=len(replies),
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
    """Lightweight stand-in for ai.types.AIResult used by request_json."""

    def __init__(self) -> None:
        self.provider = "fake"
        self.model = "fake-model"
        self.prompt_tokens = 42
        self.completion_tokens = 13
        self.total_tokens = 55
        self.latency_ms = 0


class _FakeBackend:
    name = "fake"
    default_model_name = "fake-model"


class _FakeAIService:
    def __init__(self, *, response=None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict] = []
        self.backend = _FakeBackend()

    def generate_json(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response

    def request_json(self, **kwargs):
        # New (#2) telemetry path: judge wants ``(data, AIResult)``.
        # Reuse the same response + error semantics as ``generate_json``
        # so existing tests keep working unchanged.
        data = self.generate_json(**kwargs)
        return data, _FakeAIResult()


class TestContentSemanticJudge:
    def test_fail_open_when_ai_service_raises(self) -> None:
        judge = ContentSemanticJudge(_FakeAIService(error=RuntimeError("boom")))

        verdict = _run(
            judge.judge(
                item=_item(),
                content=_content(body="body"),
                score=_score(),
            )
        )

        assert verdict.approved is True
        assert verdict.confidence == 1.0
        assert "judge unavailable" in verdict.reason

    def test_prompt_clips_body_and_reply_samples(self) -> None:
        service = _FakeAIService(
            response={
                "is_relevant": True,
                "confidence": 0.9,
                "reason": "ok",
            }
        )
        judge = ContentSemanticJudge(
            service,
            max_body_chars=12,
            max_replies=1,
        )

        judge._request_json(  # noqa: SLF001 - intentional unit test for prompt contract
            _item(),
            _content(
                body="0123456789abcdefghijk",
                replies=[
                    Reply(
                        user_id=1,
                        username="bob",
                        content="first reply is long enough to clip",
                        created_at="2026-01-01T00:00:00Z",
                    ),
                    Reply(
                        user_id=2,
                        username="carol",
                        content="second reply should not appear",
                        created_at="2026-01-01T00:00:00Z",
                    ),
                ],
            ),
            _score(),
        )

        prompt = service.calls[0]["user_prompt"]
        assert "0123456789a…" in prompt
        assert "bob: first reply is long enough to clip" in prompt
        assert "second reply should not appear" not in prompt

    def test_invalid_confidence_and_blank_reason_are_sanitized(self) -> None:
        judge = ContentSemanticJudge(
            _FakeAIService(
                response={
                    "is_relevant": True,
                    "confidence": 9.9,
                    "reason": "",
                }
            ),
            relevance_threshold=0.5,
        )

        verdict = _run(
            judge.judge(
                item=_item(),
                content=_content(body="body"),
                score=_score(),
            )
        )

        assert verdict.approved is False
        assert verdict.confidence == 0.0
        assert verdict.reason == "no_reason_provided"


class TestBatchJudge:
    def _item(self, tid: int) -> WatchItem:
        return WatchItem(
            topic_id=tid,
            source_key="latest",
            title=f"Topic {tid}",
            url=f"https://linux.do/t/x/{tid}",
            author="alice",
            created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
        )

    def _score(self, tid: int) -> ItemScore:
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

    def test_batch_allows_temporary_token_posts_but_rejects_account_resources(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 2, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 3, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 4, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 5, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 6, "is_relevant": True, "confidence": 0.95, "reason": "looks relevant"},
                {"topic_id": 7, "is_relevant": True, "confidence": 0.95, "reason": "temporary token"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        titles = {
            1: "无限chatgpt team的方法",
            2: "Codex公益站复活，签到即送一千刀",
            3: "（看到大佬分享）gpt codex 轻松跳过手机验证！！！（add phone）",
            4: "team codex 无限蹬 照顾国内的佬们 日本服务器 3 网优化 直连 狂欢！",
            5: "500个codex team来蹬",
            6: "低价英国手机卡，可过codex",
            7: "速蹬领取临时 token，限时可用",
        }
        items = [
            (
                WatchItem(
                    topic_id=tid,
                    source_key="latest",
                    title=title,
                    url=f"https://linux.do/t/x/{tid}",
                    author="alice",
                    created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
                ),
                _content(body=title),
                self._score(tid),
            )
            for tid, title in titles.items()
        ]

        results = _run(judge.batch_judge(items))

        assert {tid: verdict.approved for tid, verdict in results.items()} == {
            1: False,
            2: True,
            3: False,
            4: False,
            5: False,
            6: False,
            7: True,
        }
        for tid in (1, 3, 4, 5, 6):
            assert "low-signal" in results[tid].reason
        assert results[2].reason == "looks relevant"
        assert results[7].reason == "temporary token"

    def test_batch_rejects_final_stage_false_approvals_even_if_llm_approves(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 10, "is_relevant": True, "confidence": 0.95, "reason": "gpt social analysis"},
                {"topic_id": 11, "is_relevant": True, "confidence": 0.9, "reason": "any service status"},
                {"topic_id": 12, "is_relevant": True, "confidence": 0.9, "reason": "generic support"},
                {"topic_id": 13, "is_relevant": True, "confidence": 0.96, "reason": "any gpt support"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        samples = {
            10: (
                "GPT说，男人失业两年后，平均离婚概率高达25%-40%",
                "用 GPT 的回答做引子，正文主要讨论失业、婚姻和生活压力，没有模型能力、工具流程或 AI 使用经验。",
            ),
            11: (
                "【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧",
                "长期收集 any 是否可用、是否挂了、检测站状态，没有稳定的模型、工具或工作流讨论。",
            ),
            12: (
                "codex无法使用",
                "只有无法使用和报错求助，没有具体工作流、模型能力、工具链或解决方案内容。",
            ),
            13: (
                "any大善人的gpt怎么蹬不动？",
                "讨论 any 提供的 GPT 服务怎么蹬不动、子代理启动不了，主线是服务可用性和账号登录状态。",
            ),
        }
        items = [
            (
                WatchItem(
                    topic_id=tid,
                    source_key="latest",
                    title=title,
                    url=f"https://linux.do/t/x/{tid}",
                    author="alice",
                    created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
                ),
                _content(body=body),
                self._score(tid),
            )
            for tid, (title, body) in samples.items()
        ]

        results = _run(judge.batch_judge(items))

        assert {tid: verdict.approved for tid, verdict in results.items()} == {
            10: False,
            11: False,
            12: False,
            13: False,
        }
        assert "social_hook" in results[10].reason
        assert "service_status" in results[11].reason
        assert "generic_support" in results[12].reason
        assert "service_status" in results[13].reason

    def test_batch_keeps_positive_controls_eligible_for_llm_approval(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "codex tool"},
                {"topic_id": 2, "is_relevant": True, "confidence": 0.9, "reason": "ai coding"},
                {"topic_id": 3, "is_relevant": True, "confidence": 0.9, "reason": "image generation"},
                {"topic_id": 4, "is_relevant": True, "confidence": 0.9, "reason": "team product risk"},
                {"topic_id": 5, "is_relevant": True, "confidence": 0.9, "reason": "relay security risk"},
                {"topic_id": 6, "is_relevant": True, "confidence": 0.9, "reason": "ai side project story"},
                {"topic_id": 7, "is_relevant": True, "confidence": 0.9, "reason": "ai workflow story"},
                {"topic_id": 8, "is_relevant": True, "confidence": 0.9, "reason": "model tooling"},
                {"topic_id": 9, "is_relevant": True, "confidence": 0.98, "reason": "open source ai tool"},
                {"topic_id": 10, "is_relevant": True, "confidence": 0.97, "reason": "router model display bug"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        titles = {
            1: "Codex++ 增强你的Codex，支持删除、导出、移动会话",
            2: "非技术背景出身,想写点ai coding 相关项目放简历上",
            3: "image2 直出答辩/学术PPT Prompt is all you need",
            4: "GPT TEAM BUG潮？背后的动机与隐患",
            5: "国安官媒发文警示：AI中转站存在数据安全风险，建议注意防范",
            6: "【岛主】分享半年来我的AI 副业折腾之路",
            7: "AI 视频做 IP 到独立 App 开发，我这半年的副业复盘",
            8: "Claude、Cursor、Gemini 串起来做本地 Agent 工作流",
            9: "【开源自荐】Chat Bridge - 搓了个 Copilot / Codex / Claude Code 互相接力小工具",
            10: "CC-switch新版本，cc或者codex开启路由后不显示实际使用的模型咋整，显示的是开启路由前最后使用的模型",
        }
        items = [
            (
                WatchItem(
                    topic_id=tid,
                    source_key="latest",
                    title=title,
                    url=f"https://linux.do/t/x/{tid}",
                    author="alice",
                    created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
                ),
                _content(
                    body=(
                        "AI 视频做 IP，独立 App 开发，自媒体分发，Cursor、Claude、"
                        "Gemini 和大模型工作流经验分享。文中顺带提到账号登录经历。"
                    )
                    if tid == 6
                    else (
                        "期间也踩过账号登录、订阅和团队协作坑，但主线是 AI 视频、"
                        "独立 App、Cursor、Claude 和大模型工作流。"
                    )
                    if tid == 7
                    else (
                        "这个项目把 Copilot、Codex 和 Claude Code 串起来，"
                        "正文顺带提到以前用公益站时遇到过上下文接力限制。"
                    )
                    if tid == 9
                    else title
                ),
                self._score(tid),
            )
            for tid, title in titles.items()
        ]

        results = _run(judge.batch_judge(items))

        assert {tid: verdict.approved for tid, verdict in results.items()} == {
            1: True,
            2: True,
            3: True,
            4: True,
            5: True,
            6: True,
            7: True,
            8: True,
            9: True,
            10: True,
        }
        assert len(service.calls) == 1

    def test_batch_approves_relevant_items(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"},
                {"topic_id": 2, "is_relevant": True, "confidence": 0.85, "reason": "also ok"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [
            (self._item(1), _content(body="about coupons"), self._score(1)),
            (self._item(2), _content(body="more coupons"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert results[2].approved is True
        assert len(service.calls) == 1

    def test_batch_rejects_irrelevant_items(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": False, "confidence": 0.2, "reason": "off-topic"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [(self._item(1), _content(body="unrelated"), self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is False

    def test_batch_fail_open_on_service_error(self) -> None:
        service = _FakeAIService(error=RuntimeError("boom"))
        judge = ContentSemanticJudge(service)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert results[2].approved is True
        assert "unavailable" in results[1].reason

    def test_batch_partial_parse_failure_fails_open_per_item(self) -> None:
        # topic_id 1 is present and valid, topic_id 2 is missing from response
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert results[2].approved is True  # missing → fail-open
        assert "not in batch response" in results[2].reason

    def test_batch_empty_input_returns_empty_dict(self) -> None:
        judge = ContentSemanticJudge(_FakeAIService())

        results = _run(judge.batch_judge([]))
        assert results == {}

    def test_batch_content_none_items_approved_directly(self) -> None:
        service = _FakeAIService(response=[])
        judge = ContentSemanticJudge(service)

        items = [(self._item(1), None, self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert "no content" in results[1].reason
        assert len(service.calls) == 0  # no LLM call for content=None

    def test_batch_non_array_response_fails_open(self) -> None:
        service = _FakeAIService(response={"error": "bad"})
        judge = ContentSemanticJudge(service)

        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert "non-array" in results[1].reason

    def test_batch_malformed_entry_fails_open(self) -> None:
        # confidence is a non-numeric string → validate_score raises → fail-open
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": "garbage", "reason": "x"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert "malformed" in results[1].reason

    def test_batch_entry_missing_topic_id_skipped(self) -> None:
        # Entry without topic_id is silently skipped; real topic falls into
        # "missing → fail-open" at the end.
        service = _FakeAIService(
            response=[
                {"is_relevant": True, "confidence": 0.9, "reason": "no tid"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert "not in batch response" in results[1].reason

    def test_batch_non_dict_entry_skipped_fail_open(self) -> None:
        # Array contains a non-dict entry; topic falls into missing → fail-open.
        service = _FakeAIService(response=["not a dict"])
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))

        assert results[1].approved is True
        assert "not in batch response" in results[1].reason

    def test_batch_missing_confidence_fails_open(self) -> None:
        service = _FakeAIService(
            response=[{"topic_id": 1, "is_relevant": True, "reason": "ok"}]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))
        assert results[1].approved is True
        assert "malformed" in results[1].reason

    def test_batch_missing_is_relevant_fails_open(self) -> None:
        service = _FakeAIService(
            response=[{"topic_id": 1, "confidence": 0.9, "reason": "ok"}]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))
        assert results[1].approved is True
        assert "malformed" in results[1].reason

    def test_batch_missing_reason_fails_open(self) -> None:
        service = _FakeAIService(
            response=[{"topic_id": 1, "is_relevant": True, "confidence": 0.9}]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items))
        assert results[1].approved is True
        assert "malformed" in results[1].reason


class TestBatchJudgeFailClosed:
    """Tests for fail_closed=True behavior (llm_first mode)."""

    def _item(self, tid: int) -> WatchItem:
        return WatchItem(
            topic_id=tid,
            source_key="latest",
            title=f"Topic {tid}",
            url=f"https://linux.do/t/x/{tid}",
            author="alice",
            created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
        )

    def _score(self, tid: int) -> ItemScore:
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

    def test_non_array_response_rejects_all(self) -> None:
        """fail_closed=True + non-array response → all items rejected."""
        service = _FakeAIService(response={"error": "bad"})
        judge = ContentSemanticJudge(service)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items, fail_closed=True))

        assert results[1].approved is False
        assert results[2].approved is False
        assert "fail-closed" in results[1].reason
        assert "non-array" in results[1].reason

    def test_malformed_entry_rejects_that_item(self) -> None:
        """fail_closed=True + malformed entry → that item rejected."""
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": "garbage", "reason": "x"},
                {"topic_id": 2, "is_relevant": True, "confidence": 0.9, "reason": "ok"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items, fail_closed=True))

        assert results[1].approved is False
        assert "fail-closed" in results[1].reason
        assert "malformed" in results[1].reason
        # Item 2 is valid and should be approved
        assert results[2].approved is True

    def test_missing_item_rejects(self) -> None:
        """fail_closed=True + missing item in response → that item rejected."""
        service = _FakeAIService(
            response=[
                {"topic_id": 1, "is_relevant": True, "confidence": 0.9, "reason": "ok"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items, fail_closed=True))

        assert results[1].approved is True
        assert results[2].approved is False
        assert "fail-closed" in results[2].reason
        assert "not in batch response" in results[2].reason

    def test_service_error_rejects_all(self) -> None:
        """fail_closed=True + service error → all items rejected."""
        service = _FakeAIService(error=RuntimeError("boom"))
        judge = ContentSemanticJudge(service)

        items = [
            (self._item(1), _content(body="a"), self._score(1)),
            (self._item(2), _content(body="b"), self._score(2)),
        ]
        results = _run(judge.batch_judge(items, fail_closed=True))

        assert results[1].approved is False
        assert results[2].approved is False
        assert "fail-closed" in results[1].reason

    def test_fail_open_still_works(self) -> None:
        """Default fail_closed=False still approves on non-array."""
        service = _FakeAIService(response={"error": "bad"})
        judge = ContentSemanticJudge(service)

        items = [(self._item(1), _content(body="a"), self._score(1))]
        results = _run(judge.batch_judge(items, fail_closed=False))

        assert results[1].approved is True
        assert "fail-open" in results[1].reason
