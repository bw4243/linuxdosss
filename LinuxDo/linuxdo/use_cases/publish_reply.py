"""PublishReplyUseCase — publish a previously-generated draft (C2).

GUI 草稿预览 tab 的「发布」按钮调用入口。核心不变量：
- use case 不 import tkinter / DrissionPage / settings
- `publish_fn` 由调用方注入（通常是 ``AIReplyManager._publish_reply``）
- 即使全局 ``mode='dry_run'`` 也允许执行（人工审核模式）
- 空草稿直接 ``failed(empty_draft)``，不触网
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from .result import UseCaseResult

PublishFn = Callable[[int, str], Awaitable[Any]]


class PublishReplyUseCase:
    def __init__(self, publish_fn: PublishFn) -> None:
        self._publish = publish_fn

    async def execute(self, topic_id: int, reply_content: str) -> UseCaseResult:
        if not reply_content or not reply_content.strip():
            return UseCaseResult(outcome="failed", reason="empty_draft")

        try:
            result = await self._publish(topic_id, reply_content)
        except Exception as exc:  # publish_fn is an injection point; any raise is a publish failure
            return UseCaseResult(
                outcome="failed",
                reason="publish_exception",
                error=f"{type(exc).__name__}: {exc}",
            )

        if getattr(result, "success", False):
            return UseCaseResult(outcome="published", reason="", draft=reply_content)

        return UseCaseResult(
            outcome="failed",
            reason="publish_failed",
            error=getattr(result, "error_message", None),
        )
