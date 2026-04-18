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
    """Static guard — the success branch updates decision + status."""
    src = _manager_source_path().read_text(encoding="utf-8")
    match = re.search(
        r"async def publish_draft\(.*?(?=\n    (?:async )?def |\nclass )",
        src,
        re.DOTALL,
    )
    assert match, "publish_draft method not found in ai_reply_manager.py"
    body = match.group(0)
    assert "update_ai_reply_decision(" in body, (
        "publish_draft must call update_ai_reply_decision on success."
    )
    assert "update_ai_reply_status(" in body, (
        "publish_draft must call update_ai_reply_status to sync the "
        "legacy column used by get_ai_reply_stats — see D0b."
    )
    # Both calls must be inside the `if result.outcome == 'published'`
    # block, not scattered across the method (which would make failed
    # publishes also flip status to replied).
    success_block = re.search(
        r'if result\.outcome == "published":.*?(?=\n        return |\Z)',
        body,
        re.DOTALL,
    )
    assert success_block, "success branch pattern not found"
    assert "update_ai_reply_status(" in success_block.group(0), (
        "update_ai_reply_status must live inside the success branch; "
        "failed publishes must leave the row as drafted."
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
        with patch.object(
            manager,
            "_publish_reply",
            AsyncMock(return_value=PublishResult(success=True, post_id=42)),
        ), patch("linuxdo.ai_reply_manager.update_ai_reply_decision") as decision, \
             patch("linuxdo.ai_reply_manager.update_ai_reply_status") as status:
            result = await manager.publish_draft(
                post_id=7, topic_id=123, draft="审核后的回复"
            )

        assert result.outcome == "published"
        decision.assert_called_once_with(7, "published", draft="审核后的回复")
        status.assert_called_once_with(7, "replied", "审核后的回复")

    @pytest.mark.asyncio
    async def test_publish_draft_failure_writes_neither_column(self, manager):
        """Failed publish must leave the row as ``drafted`` for retry."""
        with patch.object(
            manager,
            "_publish_reply",
            AsyncMock(return_value=PublishResult(success=False, error_message="net")),
        ), patch("linuxdo.ai_reply_manager.update_ai_reply_decision") as decision, \
             patch("linuxdo.ai_reply_manager.update_ai_reply_status") as status:
            result = await manager.publish_draft(
                post_id=7, topic_id=123, draft="失败的回复"
            )

        assert result.outcome != "published"
        decision.assert_not_called()
        status.assert_not_called()

