"""Shared helpers for AI reply test suites.

Centralizes the boilerplate that every ``test_ai_reply_*.py`` module needs:

* ``make_ai_reply_cfg``  -- a Mock ``cfg`` populated with every attribute the
  AI reply pipeline reads, so a ``getattr(cfg, "...", default)`` lookup never
  hands back another ``Mock`` and pollutes downstream comparisons.
* ``make_ai_settings`` -- the ``get_settings()`` shape with an explicit
  ``ai_reply.mode`` value (the global ``conftest.py`` forces ``dry_run``;
  any test that needs ``live`` must override it).
* ``make_post_tuple`` -- the canonical 5-tuple
  ``(post_id, url, title, topic_id, author_user_id)`` consumed by
  ``AIReplyManager.process_lottery_posts``.
* ``make_ai_service_mock`` -- a stand-in ``AIService`` that lets generator
  tests drop the obsolete ``patch('linuxdo.ai_reply_generator.genai')``.
"""
from __future__ import annotations

from typing import Any, Optional, Tuple
from unittest.mock import Mock


def make_ai_reply_cfg(**overrides: Any) -> Mock:
    """Return a fully populated cfg Mock.

    Every attribute accessed inside ``ai_reply_manager`` /
    ``ai_reply_generator`` / ``reply_publisher_optimized`` /
    ``topic_content_fetcher`` is given a real (non-Mock) value so that
    arithmetic, ``int()`` casts, and ``str.split`` don't blow up on a
    sentinel ``Mock`` object.
    """
    cfg = Mock()

    # Feature gate and limits
    cfg.ai_reply_enabled = True
    cfg.ai_reply_keywords = "抽奖,送,免费"
    cfg.ai_reply_exclude_keywords = ""
    cfg.ai_reply_max_per_run = 5
    cfg.ai_reply_interval_minutes = 0  # tests that exercise the rate limiter override this
    cfg.ai_reply_min_existing_replies = 1
    cfg.ai_reply_min_reply_length = 5
    cfg.ai_reply_max_reply_length = 200
    cfg.ai_reply_context_replies = 2
    cfg.ai_reply_sample_size = 10

    # User filters
    cfg.ai_reply_skip_users = "1,admin"
    cfg.ai_reply_skip_user_id_min = 0
    cfg.ai_reply_skip_user_id_max = 1000

    # AI backend. The credential attributes are populated with a runtime-built
    # placeholder so no real or real-looking literal lives in the source tree;
    # tests never actually authenticate against a provider.
    _placeholder_credential = "-".join(["fake", "ai", "credential", "for", "tests"])
    cfg.ai_api_key = _placeholder_credential
    cfg.google_api_key = _placeholder_credential
    cfg.ai_backend = "openai_compatible"
    cfg.ai_base_url = None
    cfg.ai_model_name = "gemini-1.5-flash"
    cfg.ai_temperature = 0.1
    cfg.ai_timeout_seconds = 30.0
    cfg.ai_reply_prompt_template = "Test template: {title}"

    # Misc
    cfg.base_url = "https://linux.do"
    cfg.max_retries = 3
    cfg.base_backoff_seconds = 1
    cfg.database_path = ":memory:"

    # Reply publisher retry knobs (read by reply_publisher_optimized.__init__)
    cfg.reply_retry_max_attempts = 3
    cfg.reply_retry_base_backoff_seconds = 1
    cfg.reply_retry_max_backoff_seconds = 30

    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def make_ai_settings(mode: str = "dry_run") -> Mock:
    """Return a settings Mock shaped like ``get_settings()``.

    ``mode`` should be one of ``"dry_run"``, ``"live"``, ``"off"``.
    Use ``"live"`` only when the test explicitly exercises the publish
    branch; the global conftest forces ``"dry_run"`` otherwise.
    """
    settings = Mock()
    settings.ai_reply.mode = mode
    return settings


PostTuple = Tuple[int, str, str, int, Optional[int]]


def make_post_tuple(
    post_id: int = 1,
    url: str = "http://example.com",
    title: str = "抽奖活动",
    topic_id: Optional[int] = None,
    author_user_id: Optional[int] = None,
) -> PostTuple:
    """Build the canonical (post_id, url, title, topic_id, author_user_id) tuple."""
    if topic_id is None:
        topic_id = 100 + post_id
    return (post_id, url, title, topic_id, author_user_id)


def make_ai_service_mock(text_response: str = "测试回复",
                         json_response: Optional[dict] = None) -> Mock:
    """Return an AIService mock suitable for ``AIReplyGenerator(ai_service=...)``.

    ``generate`` returns ``text_response``; ``generate_json`` returns
    ``json_response`` (or a permissive default).
    """
    service = Mock()
    service.backend = Mock(name="fake_backend")
    service.generate = Mock(return_value=text_response)
    service.generate_json = Mock(
        return_value=json_response
        if json_response is not None
        else {"is_lottery_related": True, "is_phishing": False, "reason": "ok"}
    )
    return service
