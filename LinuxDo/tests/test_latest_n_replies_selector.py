"""Tests for LatestNRepliesSelector — the reply-context selector used by
AIReplyGenerator to pick which replies to show in the prompt.

Scope (B1):
- Default n=2 keeps only the latest 2 replies.
- n=0 / empty replies / replies shorter than n are handled without error.
- The selector returns a new TopicContent; it must not mutate the input.
"""

from __future__ import annotations

import pytest

from linuxdo.api_scraper import Reply, TopicContent
from linuxdo.strategies.reply_context_selector import (
    LatestNRepliesSelector,
    ReplyContextSelector,
)


def _make_topic(num_replies: int) -> TopicContent:
    replies = [
        Reply(user_id=i, username=f"user{i}", content=f"reply-{i}", created_at="")
        for i in range(num_replies)
    ]
    return TopicContent(
        topic_id=1, title="t", content="c", replies=replies, reply_count=num_replies
    )


class TestLatestNRepliesSelector:
    def test_is_reply_context_selector(self):
        assert isinstance(LatestNRepliesSelector(n=2), ReplyContextSelector)

    def test_n_zero_returns_empty_replies(self):
        selector = LatestNRepliesSelector(n=0)
        result = selector.select(_make_topic(5))
        assert result.replies == []

    def test_n_one_returns_last_reply(self):
        selector = LatestNRepliesSelector(n=1)
        result = selector.select(_make_topic(5))
        assert [r.content for r in result.replies] == ["reply-4"]

    def test_default_n_two(self):
        selector = LatestNRepliesSelector(n=2)
        result = selector.select(_make_topic(5))
        assert [r.content for r in result.replies] == ["reply-3", "reply-4"]

    def test_n_five_returns_last_five(self):
        selector = LatestNRepliesSelector(n=5)
        result = selector.select(_make_topic(10))
        assert [r.content for r in result.replies] == [
            "reply-5", "reply-6", "reply-7", "reply-8", "reply-9",
        ]

    def test_empty_replies_returns_empty(self):
        selector = LatestNRepliesSelector(n=2)
        result = selector.select(_make_topic(0))
        assert result.replies == []

    def test_fewer_replies_than_n_returns_all(self):
        selector = LatestNRepliesSelector(n=5)
        result = selector.select(_make_topic(3))
        assert [r.content for r in result.replies] == ["reply-0", "reply-1", "reply-2"]

    def test_does_not_mutate_input(self):
        topic = _make_topic(5)
        original_ids = [r.user_id for r in topic.replies]
        LatestNRepliesSelector(n=2).select(topic)
        assert [r.user_id for r in topic.replies] == original_ids
        assert len(topic.replies) == 5

    def test_negative_n_raises(self):
        with pytest.raises(ValueError):
            LatestNRepliesSelector(n=-1)

    def test_preserves_topic_metadata(self):
        topic = _make_topic(4)
        result = LatestNRepliesSelector(n=2).select(topic)
        assert result.topic_id == topic.topic_id
        assert result.title == topic.title
        assert result.content == topic.content
        assert result.reply_count == topic.reply_count
