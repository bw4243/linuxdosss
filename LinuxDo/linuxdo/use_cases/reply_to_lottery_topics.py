"""ReplyToLotteryTopicsUseCase — batch draft generation (B2c).

Loops :class:`GenerateReplyDraftUseCase` across a pre-fetched iterable of
``(TopicContent, main_author_id)`` pairs and returns one :class:`UseCaseResult`
per input. Pure at the batch level: the only side-effect is the optional
``on_drafted`` callback, which the caller uses to update counter /
``last_reply_time`` between iterations so later gate evaluations observe
up-to-date rate-limit / max-replies state.

Storage (update_ai_reply_status) and publishing remain with the existing
``AIReplyManager._process_single_post`` pipeline; this use case intentionally
does not touch them. C1/C2 extend the draft → dry-run/publish split.
"""

from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Tuple

from ..api_scraper import TopicContent
from .generate_reply_draft import GenerateReplyDraftUseCase
from .result import UseCaseResult

DraftedCallback = Callable[[TopicContent, UseCaseResult], None]
PostInput = Tuple[TopicContent, Optional[int]]


class ReplyToLotteryTopicsUseCase:
    def __init__(
        self,
        draft_use_case: GenerateReplyDraftUseCase,
        on_drafted: Optional[DraftedCallback] = None,
    ) -> None:
        self._draft_use_case = draft_use_case
        self._on_drafted = on_drafted

    async def execute(self, posts: Iterable[PostInput]) -> List[UseCaseResult]:
        results: List[UseCaseResult] = []
        for topic_content, main_author_id in posts:
            result = await self._draft_use_case.execute(topic_content, main_author_id)
            if result.outcome == "drafted" and self._on_drafted is not None:
                self._on_drafted(topic_content, result)
            results.append(result)
        return results
