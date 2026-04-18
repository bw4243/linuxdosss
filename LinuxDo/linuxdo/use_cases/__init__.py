"""Use cases for AI reply workflow.

- B2a: ``UseCaseResult`` value object.
- B2b: ``GenerateReplyDraftUseCase`` (single-topic draft generation).
- B2c: ``ReplyToLotteryTopicsUseCase`` (batch draft generation).
"""

from .generate_reply_draft import GenerateReplyDraftUseCase
from .reply_to_lottery_topics import ReplyToLotteryTopicsUseCase
from .result import UseCaseResult

__all__ = [
    "GenerateReplyDraftUseCase",
    "ReplyToLotteryTopicsUseCase",
    "UseCaseResult",
]
