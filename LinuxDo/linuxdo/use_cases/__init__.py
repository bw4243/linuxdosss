"""Use cases for AI reply workflow.

- B2a: ``UseCaseResult`` value object.
- B2b: ``GenerateReplyDraftUseCase`` (single-topic draft generation).
- B2c: ``ReplyToLotteryTopicsUseCase`` (batch draft generation).
- C2:  ``PublishReplyUseCase`` (publish a stored draft from GUI preview).
"""

from .generate_reply_draft import GenerateReplyDraftUseCase
from .publish_reply import PublishReplyUseCase
from .reply_to_lottery_topics import ReplyToLotteryTopicsUseCase
from .result import UseCaseResult

__all__ = [
    "GenerateReplyDraftUseCase",
    "PublishReplyUseCase",
    "ReplyToLotteryTopicsUseCase",
    "UseCaseResult",
]
