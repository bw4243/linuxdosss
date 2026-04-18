"""D0d regression — GUI ``_close`` must release ``_preview_manager``.

``_get_preview_manager`` (2644-2655) caches an ``AIReplyManager`` for
the C2 draft tab. That manager holds a ``LinuxDoAPIClient`` +
``TopicContentFetcher`` + ``ReplyPublisher`` — each with its own
HTTP session. ``AIReplyManager.close()`` tears them down.

``_close`` used to only stop ``bot`` and ``tray_icon``. On every GUI
exit we leaked one full session stack; repeat opens of the draft tab
compounded the leak because the closure wasn't idempotent.

Static guard: read ``linux_do_gui.py`` and confirm ``_close`` calls
``_preview_manager.close()`` AND nils the attribute so re-entry doesn't
double-close.
"""

from __future__ import annotations

import re
from pathlib import Path


def _gui_source_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui.py"
    assert path.exists(), f"linux_do_gui.py not found at {path}"
    return path


def _extract_close_method(source: str) -> str:
    """Grab the ``_close(s)`` method body."""
    match = re.search(
        r"def _close\(s\):.*?(?=\n    def |\nclass )",
        source,
        re.DOTALL,
    )
    assert match, "_close(s) method not found in linux_do_gui.py"
    return match.group(0)


def test_close_releases_preview_manager():
    """``_close`` must call ``_preview_manager.close()``."""
    body = _extract_close_method(_gui_source_path().read_text(encoding="utf-8"))
    assert "_preview_manager.close()" in body, (
        "_close must call _preview_manager.close() to release the "
        "AIReplyManager-owned HTTP sessions — see D0d."
    )


def test_close_nils_preview_manager_after_release():
    """After release, set ``_preview_manager = None`` so re-entry is safe.

    Without this a second ``_close`` call would raise AttributeError
    because ``close()`` on a torn-down manager is not idempotent
    across api_client/topic_content_fetcher/reply_publisher.
    """
    body = _extract_close_method(_gui_source_path().read_text(encoding="utf-8"))
    assert "_preview_manager = None" in body, (
        "_close must reset _preview_manager to None after releasing it."
    )


def test_close_guards_against_missing_attribute():
    """The teardown must not blow up when the draft tab was never opened.

    ``_preview_manager`` may legitimately be ``None`` (tab untouched)
    or missing entirely (init failed earlier). Either branch must
    short-circuit, not raise.
    """
    body = _extract_close_method(_gui_source_path().read_text(encoding="utf-8"))
    assert 'getattr(s, "_preview_manager"' in body or \
           "getattr(s, '_preview_manager'" in body, (
        "_close must use getattr() or a hasattr-style guard so a never-"
        "initialised _preview_manager doesn't raise AttributeError."
    )
