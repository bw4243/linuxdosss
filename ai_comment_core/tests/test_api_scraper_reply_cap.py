"""Tests for Linux.do API topic reply fetch caps."""

from __future__ import annotations

import pytest

from ai_comment_core.api_scraper import LinuxDoAPIClient


class _Response:
    def __init__(self, payload: dict):
        self.status_code = 200
        self._payload = payload

    def json(self) -> dict:
        return self._payload


@pytest.mark.asyncio
async def test_fetch_topic_content_limits_remaining_post_batches_before_requesting():
    client = LinuxDoAPIClient()
    requested_urls: list[str] = []

    topic_payload = {
        "id": 123,
        "title": "VPS deal",
        "post_stream": {
            "stream": [1, 2, 3, 4, 5, 6],
            "posts": [
                {
                    "id": 1,
                    "post_number": 1,
                    "user_id": 10,
                    "username": "alice",
                    "created_at": "2026-01-01T00:00:00Z",
                    "cooked": "<p>main</p>",
                },
                {
                    "id": 2,
                    "post_number": 2,
                    "user_id": 11,
                    "username": "bob",
                    "created_at": "2026-01-01T00:01:00Z",
                    "cooked": "<p>reply one</p>",
                },
            ],
        },
    }

    posts_payload = {
        "post_stream": {
            "posts": [
                {
                    "id": 3,
                    "post_number": 3,
                    "user_id": 12,
                    "username": "carol",
                    "created_at": "2026-01-01T00:02:00Z",
                    "cooked": "<p>reply two</p>",
                }
            ]
        }
    }

    async def fake_retry(method, url, **_kwargs):
        requested_urls.append(url)
        if url.endswith("/t/123.json"):
            return _Response(topic_payload)
        return _Response(posts_payload)

    async def no_pause(_min_ms, _max_ms):
        return None

    client._retry_request = fake_retry  # type: ignore[method-assign]
    client._human_pause = no_pause  # type: ignore[method-assign]

    content = await client.fetch_topic_content(123, max_replies=2)

    assert content is not None
    assert [reply.content for reply in content.replies] == ["reply one", "reply two"]
    post_batch_urls = [url for url in requested_urls if "/posts.json" in url]
    assert len(post_batch_urls) == 1
    assert "post_ids[]=3" in post_batch_urls[0]
    assert "4" not in post_batch_urls[0]
