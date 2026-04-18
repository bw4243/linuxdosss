"""Use cases for AI reply workflow.

- B2a: ``UseCaseResult`` value object.
- B2b: ``GenerateReplyDraftUseCase`` (single-topic draft generation).
- B2c (pending): ``ReplyToLotteryTopicsUseCase`` (batch).
"""

from .generate_reply_draft import GenerateReplyDraftUseCase
from .result import UseCaseResult

__all__ = ["GenerateReplyDraftUseCase", "UseCaseResult"]
