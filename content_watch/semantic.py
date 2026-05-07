"""Optional semantic judge for keyword-hit watch candidates."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Sequence

from ai_comment_core.ai.service import AIService
from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.validators import sanitize_reason, validate_score

from content_watch.explain import reason_lines
from content_watch.models import WatchItem
from content_watch.rules import ItemScore

logger = logging.getLogger(__name__)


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
    ) -> None:
        self._ai_service = ai_service
        self._relevance_threshold = float(relevance_threshold)
        self._max_body_chars = max(0, int(max_body_chars))
        self._max_replies = max(0, int(max_replies))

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


__all__ = ["ContentSemanticJudge", "SemanticVerdict"]
