"""GenerateReplyDraftUseCase — single-topic reply draft generation (B2b).

Pure function of ``(topic_content, main_author_id) → UseCaseResult``. No state
mutation; the caller owns counter / ``last_reply_time`` bookkeeping and any
publishing (publisher / dry-run splits land in C1 / C2).

Gate evaluation and draft generation are injected as callables so the use
case stays free of tkinter / DrissionPage / configuration imports.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from ..api_scraper import TopicContent
from .result import UseCaseResult

GateEvaluator = Callable[[TopicContent, Optional[int]], Optional[UseCaseResult]]
DraftGenerator = Callable[[TopicContent], Awaitable[Optional[str]]]


class GenerateReplyDraftUseCase:
    def __init__(
        self,
        evaluate_gate: GateEvaluator,
        generate_draft: DraftGenerator,
    ) -> None:
        self._evaluate_gate = evaluate_gate
        self._generate_draft = generate_draft

    async def execute(
        self,
        topic_content: TopicContent,
        main_author_id: Optional[int] = None,
    ) -> UseCaseResult:
        gate = self._evaluate_gate(topic_content, main_author_id)
        if gate is not None:
            return gate

        draft = await self._generate_draft(topic_content)
        if not draft:
            return UseCaseResult(outcome="failed", reason="generate_failed")

        return UseCaseResult(outcome="drafted", reason="", draft=draft)
