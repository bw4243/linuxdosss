"""Optional semantic judge for keyword-hit watch candidates."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from ai_comment_core.ai.service import AIService
from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.validators import sanitize_reason, validate_score

from content_watch.explain import reason_lines
from content_watch.llm_cache import LLMCache
from content_watch.models import WatchItem
from content_watch.rules import ItemScore

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = "你是论坛帖子相关性审查器，只返回 JSON 数组。"
DEFAULT_USER_PROMPT_TEMPLATE = (
    "请判断以下 {count} 个帖子是否关于**免费赠送AI服务或公益AI站**。\n\n"
    "**判定为 relevant 的主题：**\n"
    "- 免费赠送AI模型token、额度、API密钥\n"
    "- 公益站上线、开放注册、恢复服务\n"
    "- 签到送额度、抽奖送token、评论送额度\n"
    "- 分享免费使用AI模型的方法或渠道\n"
    "- 公益站使用问题讨论（如无法调用工具等）\n\n"
    "**判定为 NOT relevant 的主题：**\n"
    "- AI模型性能讨论、评测、比较（非赠送）\n"
    "- AI工具使用技巧、编程实践（非赠送）\n"
    "- 额度消耗、封号、退款等使用问题（非赠送）\n"
    "- 纯粹的中转站付费推广（无免费内容）\n"
    "- 额度交易（出售而非赠送）\n"
    "- 与AI无关的帖子\n\n"
    "对每个帖子返回: "
    '{{"topic_id": ..., "is_relevant": true/false, "confidence": 0.0-1.0, "reason": "一句话原因"}}\n\n'
    "{items_text}\n\n"
    "请只返回 JSON 数组：[{{...}}, ...]"
)


# Telemetry hook signature: see web_admin.services.llm_telemetry.TelemetryRecord
# for the kwarg contract. Kept here as a Callable so content_watch does not
# import web_admin (one-way dependency: web_admin → content_watch).
TelemetryHook = Callable[..., None]

# Budget checker: returns True if budget is exhausted.
BudgetChecker = Callable[[], bool]

_UNSET = object()


def _clip(text: str, limit: int) -> str:
    value = (text or "").strip()
    if limit <= 0:
        return ""
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def _reply_to_text(reply: Reply, *, limit: int = 220) -> str:
    username = (reply.username or "").strip()
    content = _clip(reply.content, limit)
    if username:
        return f"{username}: {content}"
    return content


def _coerce_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "是", "对"}
    return False


_LOW_SIGNAL_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "login_verification",
        ("手机号验证", "手机验证", "验证教程", "跳过验证", "跳验证", "kyc", "add phone"),
    ),
    (
        "account_resource",
        ("号池", "子号", "手机卡"),
    ),
)
_LOW_SIGNAL_TITLE_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("account_resource", ("账号",)),
)
_LOW_SIGNAL_ACCOUNT_WEAK_TERMS = ("team", "plus", "sso")
_LOW_SIGNAL_ACCOUNT_CONTEXT_TERMS = (
    "方法",
    "无限",
    "不限",
    "送",
    "签到",
    "速蹬",
    "猛蹬",
    "无限蹬",
    "来蹬",
    "号",
    "账号",
    "账号登录",
    "服务器",
    "直连",
    "订阅",
    "扣款",
    "支付",
    "礼品卡",
)
_LOW_SIGNAL_RELAY_TERMS = ("中转", "反代", "sub2api")
_LOW_SIGNAL_RELAY_CONTEXT_TERMS = ("api", "获取", "稳定", "好用", "求", "有无", "公益站", "额度", "接入")

_FINAL_STAGE_SOCIAL_HOOK_TERMS = (
    "失业",
    "离婚",
    "婚姻",
    "前女友",
    "人生",
    "生活压力",
    "情感",
)
_FINAL_STAGE_SOCIAL_HOOK_AI_TERMS = ("gpt说", "chatgpt说", "ai说", "gpt 说", "chatgpt 说", "ai 说")
_FINAL_STAGE_SERVICE_STATUS_TERMS = (
    "挂了吗",
    "挂没挂",
    "挂了",
    "检测站",
    "状态反馈",
    "互相确认",
    "蹬不动",
    "启动不了",
    "服务可用性",
)
_FINAL_STAGE_SERVICE_SUBJECT_TERMS = ("any", "公益站", "中转站")
_FINAL_STAGE_GENERIC_SUPPORT_TERMS = (
    "无法使用",
    "不能使用",
    "用不了",
    "不能跑",
    "拒绝继续跑",
    "报错",
    "打不开",
)
_FINAL_STAGE_SUBSTANTIVE_TERMS = (
    "工作流",
    "workflow",
    "agent",
    "模型能力",
    "能力怎么样",
    "开源",
    "项目",
    "app",
    "前端",
    "ui",
    "cursor",
    "claude code",
    "codex",
    "gemini",
    "kimi",
)
_FINAL_STAGE_TOOL_ONLY_TERMS = ("codex", "gpt", "chatgpt", "gemini", "kimi", "claude")
_FINAL_STAGE_NEGATED_SUBSTANTIVE_PHRASES = (
    "没有模型能力",
    "没有稳定的模型、工具或工作流",
    "没有具体工作流、模型能力、工具链",
    "没有具体工作流",
    "没有工作流",
    "没有工具链",
    "没有解决方案",
    "没有 ai 使用经验",
    "没有ai使用经验",
)


def _low_signal_reason(item: WatchItem, content: TopicContent) -> str | None:
    text = f"{item.title or ''}\n{content.title or ''}\n{content.content or ''}".casefold()
    title_text = f"{item.title or ''}\n{content.title or ''}".casefold()
    if not text.strip():
        return None
    for category, terms in _LOW_SIGNAL_TERMS:
        for term in terms:
            if term.casefold() in text:
                return f"low-signal final-stage guardrail: {category} term '{term}'"
    for category, terms in _LOW_SIGNAL_TITLE_TERMS:
        for term in terms:
            if term.casefold() in title_text:
                return f"low-signal final-stage guardrail: {category} term '{term}'"
    for term in _LOW_SIGNAL_ACCOUNT_WEAK_TERMS:
        if term.casefold() in text and any(ctx in text for ctx in _LOW_SIGNAL_ACCOUNT_CONTEXT_TERMS):
            return f"low-signal final-stage guardrail: account_resource term '{term}'"
    for term in _LOW_SIGNAL_RELAY_TERMS:
        if term.casefold() in text and any(ctx in text for ctx in _LOW_SIGNAL_RELAY_CONTEXT_TERMS):
            return f"low-signal final-stage guardrail: relay_api_access term '{term}'"
    return None


def _final_stage_false_approval_reason(item: WatchItem, content: TopicContent) -> str | None:
    title_text = f"{item.title or ''}\n{content.title or ''}".casefold()
    body_text = (content.content or "").casefold()
    full_text = f"{title_text}\n{body_text}".casefold()
    if not full_text.strip():
        return None

    substantive_text = full_text
    for phrase in _FINAL_STAGE_NEGATED_SUBSTANTIVE_PHRASES:
        substantive_text = substantive_text.replace(phrase.casefold(), "")
    has_substantive_signal = any(term.casefold() in substantive_text for term in _FINAL_STAGE_SUBSTANTIVE_TERMS)

    if (
        any(term.casefold() in title_text for term in _FINAL_STAGE_SOCIAL_HOOK_AI_TERMS)
        and any(term.casefold() in full_text for term in _FINAL_STAGE_SOCIAL_HOOK_TERMS)
        and not has_substantive_signal
    ):
        return "final-stage guardrail: social_hook"

    if (
        any(term.casefold() in title_text for term in _FINAL_STAGE_SERVICE_SUBJECT_TERMS)
        and any(term.casefold() in full_text for term in _FINAL_STAGE_SERVICE_STATUS_TERMS)
        and not has_substantive_signal
    ):
        return "final-stage guardrail: service_status"

    generic_support = any(term.casefold() in title_text for term in _FINAL_STAGE_GENERIC_SUPPORT_TERMS)
    tool_only_text = substantive_text
    for term in _FINAL_STAGE_TOOL_ONLY_TERMS:
        tool_only_text = tool_only_text.replace(term.casefold(), "")
    has_non_tool_substantive_signal = any(
        term.casefold() in tool_only_text for term in _FINAL_STAGE_SUBSTANTIVE_TERMS
    )
    if (
        generic_support
        and not has_non_tool_substantive_signal
    ):
        return "final-stage guardrail: generic_support"

    return None


class _CachedAIResult:
    """Lightweight stand-in for AIResult when serving from cache."""

    def __init__(self, provider: str, model: str, prompt_tokens, completion_tokens):
        self.provider = provider
        self.model = model
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        total = (prompt_tokens or 0) + (completion_tokens or 0)
        self.total_tokens = total or None


@dataclass(frozen=True)
class SemanticVerdict:
    approved: bool
    confidence: float
    reason: str


class ContentSemanticJudge:
    """LLM-backed relevance judge used after keyword-first filtering."""

    def __init__(
        self,
        ai_service: AIService,
        *,
        relevance_threshold: float = 0.7,
        max_body_chars: int = 1200,
        max_replies: int = 3,
        telemetry_hook: Optional[TelemetryHook] = None,
        cache: Optional[LLMCache] = None,
        budget_checker: Optional[BudgetChecker] = None,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        user_prompt_template: str = DEFAULT_USER_PROMPT_TEMPLATE,
    ) -> None:
        self._ai_service = ai_service
        self._relevance_threshold = float(relevance_threshold)
        self._max_body_chars = max(0, int(max_body_chars))
        self._max_replies = max(0, int(max_replies))
        self._telemetry_hook = telemetry_hook
        self._cache = cache
        self._budget_checker = budget_checker
        self._system_prompt = system_prompt
        self._user_prompt_template = user_prompt_template

    def reconfigure(
        self,
        *,
        ai_service: Optional[AIService] = None,
        relevance_threshold: Optional[float] = None,
        max_body_chars: Optional[int] = None,
        max_replies: Optional[int] = None,
        cache: Optional[LLMCache] | object = _UNSET,
        budget_checker: Optional[BudgetChecker] | object = _UNSET,
        system_prompt: Optional[str] = None,
        user_prompt_template: Optional[str] = None,
    ) -> None:
        """Apply a new runtime settings snapshot to future judge calls."""
        if ai_service is not None:
            self._ai_service = ai_service
        if relevance_threshold is not None:
            self._relevance_threshold = float(relevance_threshold)
        if max_body_chars is not None:
            self._max_body_chars = max(0, int(max_body_chars))
        if max_replies is not None:
            self._max_replies = max(0, int(max_replies))
        if cache is not _UNSET:
            self._cache = cache  # type: ignore[assignment]
        if budget_checker is not _UNSET:
            self._budget_checker = budget_checker  # type: ignore[assignment]
        if system_prompt is not None:
            self._system_prompt = system_prompt
        if user_prompt_template is not None:
            self._user_prompt_template = user_prompt_template

    async def judge(
        self,
        *,
        item: WatchItem,
        content: TopicContent | None,
        score: ItemScore,
    ) -> SemanticVerdict:
        if content is None:
            return SemanticVerdict(True, 1.0, "no full content fetched; skipped semantic judge")

        try:
            data = await asyncio.to_thread(self._request_json, item, content, score)
        except Exception as exc:  # noqa: BLE001 - fail open, keep watch alive
            logger.warning(
                "Semantic judge failed for topic %s: %s",
                item.topic_id,
                exc,
            )
            return SemanticVerdict(True, 1.0, f"judge unavailable: {exc}")

        if not isinstance(data, dict):
            return SemanticVerdict(True, 1.0, "judge returned non-object JSON; skipped")

        try:
            confidence = validate_score(float(data.get("confidence", 0.0)))
        except Exception:
            confidence = 0.0

        reason = sanitize_reason(data.get("reason", ""))
        approved = _coerce_bool(data.get("is_relevant", False)) and confidence >= self._relevance_threshold
        if not reason:
            reason = "No reason provided"
        return SemanticVerdict(approved=approved, confidence=confidence, reason=reason)

    async def batch_judge(
        self,
        items: list[tuple[WatchItem, TopicContent | None, ItemScore]],
        *,
        prompt_override: str | None = None,
        fail_closed: bool = False,
    ) -> dict[int, SemanticVerdict]:
        """Batch LLM judge. Returns {topic_id: SemanticVerdict}.

        fail-open (default): overall exception → all approved;
        per-item parse / match failure → that item approved.

        When ``fail_closed=True`` (llm_first mode), budget exhaustion
        or LLM failure → all items SKIPPED (not approved).
        ``prompt_override`` replaces the global user prompt template
        for this batch (per-rule prompt).
        """
        if not items:
            return {}

        # Budget check
        if self._budget_checker is not None:
            try:
                if self._budget_checker():
                    if fail_closed:
                        logger.warning("LLM daily token budget exhausted; skipping llm_first candidates (fail-closed)")
                        return {
                            item.topic_id: SemanticVerdict(False, 0.0, "budget exhausted; fail-closed")
                            for item, _, _ in items
                        }
                    else:
                        logger.warning("LLM daily token budget exhausted; approving all")
                        return {
                            item.topic_id: SemanticVerdict(True, 1.0, "budget exhausted; fail-open")
                            for item, _, _ in items
                        }
            except Exception:  # noqa: BLE001
                pass  # fail-open on budget check error

        results: dict[int, SemanticVerdict] = {}
        to_judge: list[tuple[WatchItem, TopicContent, ItemScore]] = []
        for item, content, score in items:
            if content is None:
                if fail_closed:
                    results[item.topic_id] = SemanticVerdict(
                        False, 0.0, "no content; fail-closed"
                    )
                else:
                    results[item.topic_id] = SemanticVerdict(
                        True, 1.0, "no content; skipped semantic judge"
                    )
            else:
                to_judge.append((item, content, score))

        if not to_judge:
            return results

        started = time.monotonic()
        ai_result = None
        error_kind: Optional[str] = None
        try:
            data, ai_result = await asyncio.to_thread(
                self._batch_request_json, to_judge, prompt_override=prompt_override
            )
        except asyncio.TimeoutError as exc:
            error_kind = "timeout"
            logger.warning("Semantic batch judge timed out: %s", exc)
        except Exception as exc:  # noqa: BLE001 — fail open
            error_kind = self._classify_error(exc)
            logger.warning("Semantic batch judge failed: %s", exc)

        latency_ms = int((time.monotonic() - started) * 1000)

        if error_kind is not None:
            for item, _, _ in to_judge:
                if fail_closed:
                    results[item.topic_id] = SemanticVerdict(
                        False, 0.0, f"batch judge unavailable ({error_kind}); fail-closed"
                    )
                else:
                    results[item.topic_id] = SemanticVerdict(
                        True, 1.0, f"batch judge unavailable ({error_kind})"
                    )
            self._emit_telemetry(
                ai_result, latency_ms, success=False,
                error_kind=error_kind, judge_count=0, batch_size=len(to_judge),
            )
            return results

        parsed = self._parse_batch_response(data, to_judge, fail_closed=fail_closed)
        results.update(parsed)
        self._emit_telemetry(
            ai_result, latency_ms, success=True, error_kind=None,
            judge_count=len(parsed), batch_size=len(to_judge),
        )
        return results

    @staticmethod
    def _classify_error(exc: Exception) -> str:
        text = str(exc).lower()
        if "timeout" in text or "timed out" in text:
            return "timeout"
        if "json" in text or "parse" in text or "decode" in text:
            return "parse"
        if "api" in text or "http" in text or "status" in text:
            return "api_error"
        return "unknown"

    def _emit_telemetry(
        self,
        ai_result,
        latency_ms: int,
        *,
        success: bool,
        error_kind: Optional[str],
        judge_count: int,
        batch_size: int,
    ) -> None:
        if self._telemetry_hook is None:
            return
        backend = getattr(self._ai_service.backend, "name", "unknown") if ai_result is None else ai_result.provider
        model = getattr(self._ai_service.backend, "default_model_name", "unknown") if ai_result is None else ai_result.model
        try:
            self._telemetry_hook(
                backend=str(backend),
                model=str(model),
                prompt_tokens=getattr(ai_result, "prompt_tokens", None) if ai_result else None,
                completion_tokens=getattr(ai_result, "completion_tokens", None) if ai_result else None,
                total_tokens=getattr(ai_result, "total_tokens", None) if ai_result else None,
                latency_ms=latency_ms,
                success=success,
                error_kind=error_kind,
                judge_count=judge_count,
                batch_size=batch_size,
            )
        except Exception:  # noqa: BLE001 - telemetry must not break business
            logger.exception("Semantic judge telemetry hook failed")

    def _batch_request_json(
        self,
        items: list[tuple[WatchItem, TopicContent, ItemScore]],
        *,
        prompt_override: str | None = None,
    ):
        system_prompt = self._system_prompt
        user_template = prompt_override if prompt_override else self._user_prompt_template
        user_prompt = self._build_batch_prompt(items, user_template=user_template)
        model = getattr(self._ai_service.backend, "default_model_name", "unknown")

        # Cache lookup
        if self._cache is not None:
            try:
                cached = self._cache.get(model, system_prompt, user_prompt)
                if cached is not None:
                    # Build a fake AIResult for telemetry
                    ai_result = _CachedAIResult(
                        provider=getattr(self._ai_service.backend, "name", "unknown"),
                        model=model,
                        prompt_tokens=cached["prompt_tokens"],
                        completion_tokens=cached["completion_tokens"],
                    )
                    return cached["response"], ai_result
            except Exception:  # noqa: BLE001
                pass  # cache error → call LLM normally

        data, ai_result = self._ai_service.request_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=max(256, 128 * len(items)),
            timeout_seconds=max(20, 10 * len(items)),
        )

        # Cache store
        if self._cache is not None:
            try:
                self._cache.put(
                    model, system_prompt, user_prompt, data,
                    getattr(ai_result, "prompt_tokens", None),
                    getattr(ai_result, "completion_tokens", None),
                )
            except Exception:  # noqa: BLE001
                pass

        return data, ai_result

    def _build_batch_prompt(
        self,
        items: list[tuple[WatchItem, TopicContent, ItemScore]],
        *,
        user_template: str | None = None,
    ) -> str:
        sections: list[str] = []
        for item, content, score in items:
            matched_terms = self._collect_matched_terms(score)
            body = _clip(content.content or "", self._max_body_chars)
            replies = [_reply_to_text(r) for r in (content.replies or [])[: self._max_replies]]
            reply_text = "\n".join(f"  - {line}" for line in replies) or "  - (无)"
            terms_text = ", ".join(matched_terms) or "无"
            sections.append(
                f"[帖子] topic_id: {item.topic_id}\n"
                f"标题: {item.title}\n"
                f"命中关键词: {terms_text}\n"
                f"规则分数: {score.total_score:.2f}\n"
                f"命中规则: {', '.join(score.matched_rules) or '无'}\n"
                f"正文: {body or '（空）'}\n"
                f"回复样本:\n{reply_text}"
            )
        items_text = "\n\n".join(sections)
        template = user_template or self._user_prompt_template
        return template.format(count=len(items), items_text=items_text)

    def _parse_batch_response(
        self,
        data: object,
        items: list[tuple[WatchItem, TopicContent, ItemScore]],
        *,
        fail_closed: bool = False,
    ) -> dict[int, SemanticVerdict]:
        results: dict[int, SemanticVerdict] = {}
        expected_ids = {item.topic_id for item, _, _ in items}
        item_by_id = {item.topic_id: (item, content, score) for item, content, score in items}

        if not isinstance(data, list):
            logger.warning("Semantic batch judge: expected JSON array, got %s", type(data).__name__)
            if fail_closed:
                for tid in expected_ids:
                    results[tid] = SemanticVerdict(False, 0.0, "batch judge returned non-array; fail-closed")
            else:
                for tid in expected_ids:
                    results[tid] = SemanticVerdict(True, 1.0, "batch judge returned non-array; fail-open")
            return results

        seen_ids: set[int] = set()
        for entry in data:
            if not isinstance(entry, dict):
                continue
            try:
                tid = int(entry.get("topic_id", 0))
            except (TypeError, ValueError):
                continue
            if tid not in expected_ids or tid in seen_ids:
                continue
            seen_ids.add(tid)
            try:
                confidence = validate_score(float(entry["confidence"]))
                reason = sanitize_reason(entry["reason"]) or "no_reason_provided"
                approved = _coerce_bool(entry["is_relevant"]) and confidence >= self._relevance_threshold
            except Exception as exc:  # noqa: BLE001 — per-entry fallback
                logger.warning("Semantic batch judge: malformed entry for topic %s: %s", tid, exc)
                if fail_closed:
                    results[tid] = SemanticVerdict(False, 0.0, f"malformed entry; fail-closed: {exc}")
                else:
                    results[tid] = SemanticVerdict(True, 1.0, f"malformed entry; fail-open: {exc}")
                continue
            if approved:
                item, content, _ = item_by_id[tid]
                low_signal_reason = _low_signal_reason(item, content)
                if low_signal_reason is not None:
                    approved = False
                    reason = low_signal_reason
                final_stage_reason = _final_stage_false_approval_reason(item, content)
                if final_stage_reason is not None:
                    approved = False
                    reason = final_stage_reason
            results[tid] = SemanticVerdict(approved=approved, confidence=confidence, reason=reason)

        # Missing items
        for tid in expected_ids - seen_ids:
            if fail_closed:
                results[tid] = SemanticVerdict(False, 0.0, "not in batch response; fail-closed")
            else:
                results[tid] = SemanticVerdict(True, 1.0, "not in batch response; fail-open")
        return results

    def _request_json(self, item: WatchItem, content: TopicContent, score: ItemScore) -> object:
        matched_terms = self._collect_matched_terms(score)
        system_prompt = "你是论坛帖子相关性审查器，只返回 JSON。"
        user_prompt = self._build_prompt(item, content, score, matched_terms)
        return self._ai_service.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=256,
            timeout_seconds=20,
        )

    def _build_prompt(
        self,
        item: WatchItem,
        content: TopicContent,
        score: ItemScore,
        matched_terms: Sequence[str],
    ) -> str:
        body = _clip(content.content or "", self._max_body_chars)
        replies = [_reply_to_text(reply) for reply in (content.replies or [])[: self._max_replies]]
        reason_text = "\n".join(f"- {line}" for line in reason_lines(score)) or "- (无)"
        reply_text = "\n".join(f"- {line}" for line in replies) or "- (无)"
        terms_text = ", ".join(matched_terms) or "无"
        return (
            "请判断下面帖子是否真的围绕这些命中关键词展开，而不是只是顺带提到。\n"
            f"命中关键词: {terms_text}\n"
            f"当前规则分数: {score.total_score:.2f}\n"
            f"命中规则: {', '.join(score.matched_rules) or '无'}\n"
            f"标题: {item.title}\n"
            f"正文: {body or '（空）'}\n"
            f"回复样本:\n{reply_text}\n"
            f"命中原因:\n{reason_text}\n\n"
            "请只返回 JSON：\n"
            '{"is_relevant": true/false, "confidence": 0.0-1.0, "reason": "一句话原因"}'
        )

    @staticmethod
    def _collect_matched_terms(score: ItemScore) -> list[str]:
        terms: list[str] = []
        seen: set[str] = set()
        for reason in score.reasons:
            if reason.matcher not in {"include_keyword", "regex"}:
                continue
            value = (reason.matched_value or "").strip()
            if not value:
                continue
            key = value.casefold()
            if key in seen:
                continue
            seen.add(key)
            terms.append(value)
        return terms


__all__ = ["ContentSemanticJudge", "DEFAULT_SYSTEM_PROMPT", "DEFAULT_USER_PROMPT_TEMPLATE", "SemanticVerdict"]
