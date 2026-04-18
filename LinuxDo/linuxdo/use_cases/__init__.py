"""Use cases for AI reply workflow.

B2a introduces the ``UseCaseResult`` value object shared across upcoming
``GenerateReplyDraftUseCase`` (B2b) and ``ReplyToLotteryTopicsUseCase`` (B2c).
"""

from .result import UseCaseResult

__all__ = ["UseCaseResult"]
