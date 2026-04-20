"""Reply Publisher — backward-compat shim.

The standalone ``ReplyPublisher`` implementation has been superseded by
``ReplyPublisherOptimized`` which aligns CF challenge detection,
typing-duration heuristics, and CSRF handling with the production write
path. Keeping two publishers in parallel caused divergence bugs — notably
the base version never read ``cf-mitigated`` response headers, so
Cloudflare challenges surfaced as opaque 403s in AI-reply flows that
routed through it (see Plans.md Phase E CF-3).

All public names now resolve to the optimized module. Existing callers
that do ``from linuxdo.reply_publisher import ReplyPublisher`` keep
working unchanged.
"""

from .ai_reply_errors import ReplyPublishError, ValidationError
from .reply_publisher_optimized import (
    AuthenticationError,
    CloudflareChallengeError,
    PublishResult,
    RateLimitError,
    ReplyPublisherOptimized as ReplyPublisher,
)

__all__ = [
    "AuthenticationError",
    "CloudflareChallengeError",
    "PublishResult",
    "RateLimitError",
    "ReplyPublishError",
    "ReplyPublisher",
    "ValidationError",
]
