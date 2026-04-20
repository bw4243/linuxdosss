"""D0a regression guard — GUI reply-publish decision must follow
``settings.ai_reply.mode``, not the legacy module-level
``AI_REPLY_PREVIEW_ONLY`` (which defaulted to ``False`` = publish and
diverged from the new safe default ``dry_run``).

Static check only: importing ``linux_do_gui`` at test time pulls in Tk
and full scraper stack. We pin the source instead — cheap + stable.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest


def _gui_source_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui.py"
    assert path.exists(), f"linux_do_gui.py not found at {path}"
    return path


def test_gui_does_not_define_ai_reply_preview_only_module_global():
    """Module-level ``AI_REPLY_PREVIEW_ONLY = _env_flag(...)`` is removed."""
    source = _gui_source_path().read_text(encoding="utf-8")
    pattern = re.compile(r"^AI_REPLY_PREVIEW_ONLY\s*=", re.MULTILINE)
    assert not pattern.search(source), (
        "Module-level AI_REPLY_PREVIEW_ONLY must not drive publish decisions; "
        "use settings.ai_reply.mode via _current_ai_reply_mode() instead."
    )


def test_gui_decision_branches_on_mode_not_preview_flag():
    """The browse_topic publish branch keys off ``mode == 'live'``."""
    source = _gui_source_path().read_text(encoding="utf-8")
    # Positive: the new helper is called.
    assert "_current_ai_reply_mode()" in source, (
        "linux_do_gui.py must call _current_ai_reply_mode() to resolve mode."
    )
    # Positive: live branch gates do_reply.
    assert 'mode == "live"' in source, (
        "Publish branch must be gated by mode == 'live'."
    )
    # Negative: no stray reference to the legacy flag as a decision driver.
    assert "if AI_REPLY_PREVIEW_ONLY" not in source, (
        "Legacy AI_REPLY_PREVIEW_ONLY must not be used as a decision flag."
    )


def test_gui_helper_falls_back_to_off_when_linuxdo_missing():
    """``_current_ai_reply_mode()`` returns ``'off'`` when the LinuxDo
    package isn't importable. Verified by reading the helper source —
    importing linux_do_gui at test time would also require Tk runtime."""
    source = _gui_source_path().read_text(encoding="utf-8")
    # Grab the function body.
    match = re.search(
        r"def _current_ai_reply_mode\(\).*?(?=\n(?:def |\S))",
        source,
        re.DOTALL,
    )
    assert match, "_current_ai_reply_mode() helper is missing"
    body = match.group(0)
    assert "_get_linuxdo_settings is None" in body, (
        "Helper must early-return when LinuxDo package is absent."
    )
    assert 'return "off"' in body, (
        "Helper must fall back to 'off' when settings unavailable."
    )


@pytest.mark.parametrize("mode", ["off", "dry_run", "live"])
def test_helper_supports_all_three_modes(mode: str):
    """Sanity check the helper's return contract matches settings.ReplyMode."""
    # Trivial: the literal strings appear in the decision branches.
    source = _gui_source_path().read_text(encoding="utf-8")
    if mode == "off":
        assert 'mode == "off"' in source
    elif mode == "live":
        assert 'mode == "live"' in source
    # dry_run is the implicit else in the if/elif chain; covered by the
    # '一次性预览 dry_run' log message in the else branch.
    if mode == "dry_run":
        assert "一次性预览 dry_run" in source
