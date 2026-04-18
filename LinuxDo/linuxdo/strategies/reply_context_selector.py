"""Reply-context selectors for AI reply generation.

A `ReplyContextSelector` narrows a `TopicContent` down to the replies that
should be shown to the AI as prompt examples. The caller is responsible for
selection; `AIReplyGenerator._build_reply_prompt` consumes an already-
selected `TopicContent` and performs no further slicing of its own.

This is deliberately separate from the `sample_size` / `ai_reply_sample_size`
setting, which is reserved for style-analysis sub-sampling. The number of
prompt-context replies is controlled by `AiReplySettings.context_replies`
(default 2).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace

from linuxdo.api_scraper import TopicContent


class ReplyContextSelector(ABC):
    """Chooses which replies become prompt context for the AI."""

    @abstractmethod
    def select(self, topic: TopicContent) -> TopicContent:
        """Return a new TopicContent whose `replies` is the selected subset."""


class LatestNRepliesSelector(ReplyContextSelector):
    """Keep the last N replies (newest at the end, matching forum order)."""

    def __init__(self, n: int) -> None:
        if n < 0:
            raise ValueError(f"n must be >= 0, got {n}")
        self._n = n

    def select(self, topic: TopicContent) -> TopicContent:
        if self._n == 0:
            selected = []
        elif len(topic.replies) <= self._n:
            selected = list(topic.replies)
        else:
            selected = list(topic.replies[-self._n:])
        return replace(topic, replies=selected)
