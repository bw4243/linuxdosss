"""Read-only GUI helpers for the watch fallback collector (P0-5).

When the API path can't reach the forum (rate limits, CF challenge,
etc., see Plans.md §7), the watch loop has to drive the GUI's
selenium-backed session instead. Rather than letting the watch code
poke at ``Bot`` internals, this module defines:

- :class:`ReadOnlyBot` — a ``typing.Protocol`` describing the exact
  Bot subset the helpers need. Lives here so the ``content_watch``
  package compiles in environments where ``linux_do_gui`` itself
  cannot be imported (headless test box, CI without selenium, etc.).
- A handful of forwarder functions (:func:`read_topics`,
  :func:`read_topic_content`, :func:`read_topic_payload`) that delegate
  to the Bot but only ever touch its read surface. They are intentionally
  thin so the boundary stays auditable.

Caveats / non-goals:

- "Read-only" means *the watch helpers* don't call any state-mutating
  Bot methods (no ``do_like``, ``browse_topic``, ``ai_reply``, or
  bumping ``Bot.stats``). The underlying Bot methods themselves still
  drive the browser (navigate to a URL, run JS) — that's necessary to
  scrape Discourse content. Callers must hold ``Bot._browser_lock``
  before invoking these helpers (the gui_collector in P0-7 will).
- This module deliberately does NOT depend on ``linux_do_gui``. The
  Protocol means we can pass a stub Bot in tests, and the gui_collector
  itself only holds a structural reference.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Protocol, Tuple

# ``TopicContent`` is the AI-pipeline payload Bot already produces in
# linux_do_gui._collect_current_topic_content; we reuse that shape so
# the watch fallback returns the same dataclass the API path returns.
from ai_comment_core.api_scraper import TopicContent


class ReadOnlyBot(Protocol):
    """Structural type capturing the Bot subset the helpers depend on.

    Using ``Protocol`` rather than importing ``Bot`` avoids a hard
    dependency on ``linux_do_gui`` in tests and in non-GUI runtime
    paths. Any object that exposes these three methods will do — the
    real ``Bot`` class is one such object; test stubs are another.
    """

    def get_topics(self, cat: Any) -> List[Any]: ...

    # Bot._collect_current_topic_content returns
    # Optional[Tuple[TopicContent, int]] — (content, main_author_id) or
    # None on failure. We mirror that exact return shape here so the
    # forwarder can wrap it without translating.
    def _collect_current_topic_content(
        self, topic: Any
    ) -> Optional[Tuple[TopicContent, int]]: ...

    def _fetch_topic_payload_via_browser_session(
        self, topic_id: int
    ) -> Optional[Any]: ...


@dataclass(frozen=True)
class GuiTopicContent:
    """Watch-side view of a topic + main-author id pulled from the GUI.

    Wrapping the ``(TopicContent, int)`` tuple Bot returns into a named
    record means downstream rule code does not have to remember the
    tuple element order — the author-blacklist rule reads
    ``main_author_id`` by name, the keyword rules read
    ``content.title`` / ``content.content`` / ``content.replies``.
    """

    content: TopicContent
    main_author_id: int


def read_topics(bot: ReadOnlyBot, cat: Any) -> List[Any]:
    """Forwarder for ``Bot.get_topics``.

    Returns the topic list as the Bot produced it (deliberately not
    typed more strictly than ``List[Any]`` — the GUI shape is a Python
    dict the JS side built and changing the shape is out of scope for
    P0-5). Watch's downstream code (P0-7 collector) is responsible for
    mapping these dicts into :class:`content_watch.models.WatchItem`.

    Caller must already hold the browser lock; see
    ``Bot.acquired_browser`` in linux_do_gui.py.
    """
    return list(bot.get_topics(cat))


def read_topic_content(
    bot: ReadOnlyBot,
    topic: Any,
) -> Optional[GuiTopicContent]:
    """Forwarder for ``Bot._collect_current_topic_content``.

    Translates the ``(TopicContent, main_author_id) | None`` tuple
    return into a :class:`GuiTopicContent` (or ``None`` on failure).
    Read-only with respect to Bot state; the Bot method does drive the
    browser to fetch the topic JSON.
    """
    result = bot._collect_current_topic_content(topic)
    if result is None:
        return None
    content, main_author_id = result
    return GuiTopicContent(content=content, main_author_id=main_author_id)


def read_topic_payload(bot: ReadOnlyBot, topic_id: int) -> Optional[Any]:
    """Forwarder for ``Bot._fetch_topic_payload_via_browser_session``.

    Returns whatever the Bot method returns (a dict on success with
    ``ok``/``posts``/``title``, possibly ``error``/``status`` on
    failure, or ``None``). Used directly by the watch fallback when it
    needs the raw browser-session JSON without the higher-level
    ``TopicContent`` wrapping.
    """
    return bot._fetch_topic_payload_via_browser_session(topic_id)


__all__ = [
    "GuiTopicContent",
    "ReadOnlyBot",
    "read_topic_content",
    "read_topic_payload",
    "read_topics",
]
