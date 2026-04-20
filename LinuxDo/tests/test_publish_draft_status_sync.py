"""D0b regression — ``publish_draft`` must sync ``ai_reply_status``.

Before D0b the facade only wrote the C2 ``ai_reply_decision`` column.
The legacy ``ai_reply_status`` column (used by ``get_ai_reply_stats``
aggregations and admin reports) stayed whatever it was — typically
``pending`` or NULL — which silently divorced the two axes and broke
every downstream stat that filters on status.

These tests pin the new contract: on successful publish we update
BOTH columns; on failed publish we update NEITHER (leave drafted).

Two layers of guard:
  * **Static** — ``test_publish_draft_source_syncs_both_columns`` reads
    ``ai_reply_manager.py`` and confirms both ``update_ai_reply_decision``
    and ``update_ai_reply_status`` live in the success branch. Runs in
    every environment; survives CI without the full scraper stack.
  * **Behavioural** — the ``TestPublishDraft`` suite exercises the real
    async facade. Requires the full test environment (curl_cffi etc.)
    and Python ≥3.9 (codebase uses PEP 585 generics).
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest


def _manager_source_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / "LinuxDo" / "linuxdo" / "ai_reply_manager.py"


def test_publish_draft_source_syncs_both_columns():
    """Static guard — the success branch delegates to the dual-write
    facade (``mark_draft_published``) which writes decision + status
    in one place. Prior to D0e the two calls lived inline in
    ``publish_draft``; migrating them to the facade in D0e is still
    valid as long as the dual-write semantic is preserved.
    """
    src = _manager_source_path().read_text(encoding="utf-8")
    match = re.search(
        r"async def publish_draft\(.*?(?=\n    (?:async )?def |\nclass )",
        src,
        re.DOTALL,
    )
    assert match, "publish_draft method not found in ai_reply_manager.py"
    body = match.group(0)

    success_block = re.search(
        r'if result\.outcome == "published":.*?(?=\n        return |\Z)',
        body,
        re.DOTALL,
    )
    assert success_block, "success branch pattern not found"

    # Must land in the success branch — not before or after.
    success = success_block.group(0)
    accept_facade = "mark_draft_published" in success
    accept_inline = (
        "update_ai_reply_decision(" in success
        and "update_ai_reply_status(" in success
    )
    assert accept_facade or accept_inline, (
        "publish_draft success branch must dual-write decision+status "
        "— either via ai_reply_storage.mark_draft_published() (preferred) "
        "or the two underscored storage helpers in the same branch. "
        "See D0b incident + D0e facade."
    )


try:
    from linuxdo.ai_reply_manager import AIReplyManager
    from linuxdo.reply_publisher import PublishResult

    _runtime_ok = True
except Exception:
    _runtime_ok = False


@pytest.mark.skipif(
    not _runtime_ok,
    reason="runtime import of ai_reply_manager unavailable (missing deps / Python <3.9)",
)
class TestPublishDraft:
    @pytest.fixture
    def manager(self):
        with patch("linuxdo.ai_reply_manager.cfg") as cfg, \
             patch("linuxdo.ai_reply_manager.LotteryPostDetector"), \
             patch("linuxdo.ai_reply_manager.AIReplyGenerator"), \
             patch("linuxdo.ai_reply_manager.ReplyPublisher"):
            cfg.ai_reply_enabled = True
            cfg.ai_reply_keywords = ""
            cfg.ai_reply_max_per_run = 5
            cfg.ai_reply_interval_minutes = 30
            cfg.ai_reply_min_existing_replies = 0
            cfg.ai_reply_skip_users = ""
            cfg.ai_reply_skip_user_id_min = 0
            cfg.ai_reply_skip_user_id_max = 0
            yield AIReplyManager(api_client=Mock())

    @pytest.mark.asyncio
    async def test_publish_draft_success_syncs_decision_and_status(self, manager):
        # D0e: publish_draft now delegates the dual-write to the facade.
        # Patch the facade callable that ai_reply_manager bound at import
        # time (``_mark_draft_published_facade``) — not the facade module
        # function, because the ``as`` import captures a separate binding.
        with patch.object(
            manager,
            "_publish_reply",
            AsyncMock(return_value=PublishResult(success=True, post_id=42)),
        ), patch(
            "linuxdo.ai_reply_manager._mark_draft_published_facade"
        ) as mark_published:
            result = await manager.publish_draft(
                post_id=7, topic_id=123, draft="审核后的回复"
            )

        assert result.outcome == "published"
        mark_published.assert_called_once_with(7, "审核后的回复")

    @pytest.mark.asyncio
    async def test_publish_draft_failure_writes_neither_column(self, manager):
        """Failed publish must leave the row as ``drafted`` for retry."""
        with patch.object(
            manager,
            "_publish_reply",
            AsyncMock(return_value=PublishResult(success=False, error_message="net")),
        ), patch(
            "linuxdo.ai_reply_manager._mark_draft_published_facade"
        ) as mark_published:
            result = await manager.publish_draft(
                post_id=7, topic_id=123, draft="失败的回复"
            )

        assert result.outcome != "published"
        mark_published.assert_not_called()

