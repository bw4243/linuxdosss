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


def _runtime_source_path() -> Path:
    """Companion module that owns the lottery runtime overrides."""
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui_runtime.py"
    assert path.exists(), f"linux_do_gui_runtime.py not found at {path}"
    return path


def test_gui_does_not_define_ai_reply_preview_only_module_global():
    """Module-level ``AI_REPLY_PREVIEW_ONLY = _env_flag(...)`` is removed."""
    source = _gui_source_path().read_text(encoding="utf-8")
    pattern = re.compile(r"^AI_REPLY_PREVIEW_ONLY\s*=", re.MULTILINE)
    assert not pattern.search(source), (
        "Module-level AI_REPLY_PREVIEW_ONLY must not drive publish decisions; "
        "use settings.ai_reply.mode via _current_ai_reply_mode() instead."
    )


def test_gui_decision_keeps_settings_as_the_only_live_publish_authority():
    """GUI runtime overrides may reduce risk but must never promote to live."""
    source = _gui_source_path().read_text(encoding="utf-8")
    # Positive: the new helper is called.
    assert "_current_ai_reply_mode()" in source, (
        "linux_do_gui.py must call _current_ai_reply_mode() to resolve mode."
    )
    helper_match = re.search(
        r"def _effective_ai_reply_mode\(.*?(?=\n(?:def |\S))",
        source,
        re.DOTALL,
    )
    assert helper_match, "_effective_ai_reply_mode() helper is missing"
    helper = helper_match.group(0)
    assert 'runtime_override in {"off", "dry_run", "review"}' in helper
    assert 'runtime_override in {"off", "dry_run", "review", "live"}' not in helper
    assert 'return "dry_run"' in helper, (
        "Legacy GUI enablement must fall back to dry_run, never a live override."
    )
    assert "def _live_publish_allowed" in source, (
        "All irreversible browser publish paths need a shared settings gate."
    )
    # Negative: no stray reference to the legacy flag as a decision driver.
    assert "if AI_REPLY_PREVIEW_ONLY" not in source, (
        "Legacy AI_REPLY_PREVIEW_ONLY must not be used as a decision flag."
    )


def test_every_browser_reply_call_has_a_live_settings_gate():
    """Direct composer submissions are the final safety boundary."""
    source = _gui_source_path().read_text(encoding="utf-8")

    browse_pos = source.index("s.do_reply(reply_content)")
    browse_gate = source.rfind("if not _live_publish_allowed():", 0, browse_pos)
    assert browse_gate != -1
    assert browse_gate < browse_pos

    draft_match = re.search(
        r"def _publish_draft_via_browser\(s,.*?(?=\n    def )",
        source,
        re.DOTALL,
    )
    assert draft_match, "_publish_draft_via_browser() helper is missing"
    draft_body = draft_match.group(0)
    draft_reply_pos = draft_body.index("bot.do_reply(")
    draft_gate = draft_body.rfind("if not _live_publish_allowed():", 0, draft_reply_pos)
    assert draft_gate != -1
    assert draft_gate < draft_reply_pos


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


def test_lottery_gui_uses_wait_as_the_only_reply_pacing():
    """抽奖 GUI 不应再暴露独立评论间隔，节奏只跟随等待 + 单轮上限。

    The runtime override moved out of ``_apply_lottery_runtime_settings``
    into the shared ``_apply_lottery_runtime_overrides`` helper. The two
    halves we still need to pin:

    1. ``_apply_lottery_runtime_settings`` delegates to that helper *and*
       resets ``ai_interval_var`` to ``"0"`` for the GUI display.
    2. The shared helper hard-codes the runtime cfg interval to ``0`` so
       no leftover user value can re-introduce extra reply pacing.
    3. The user-facing copy still explains the "wait + per-run cap" model.
    """
    source = _gui_source_path().read_text(encoding="utf-8")

    # (1) The lottery-tab apply-runtime hook delegates to the shared helper
    #     and forces the GUI display interval to "0".
    settings_match = re.search(
        r"def _apply_lottery_runtime_settings\(s\):.*?(?=\n    def )",
        source,
        re.DOTALL,
    )
    assert settings_match, "_apply_lottery_runtime_settings() helper is missing"
    settings_body = settings_match.group(0)
    assert "_apply_lottery_runtime_overrides(" in settings_body, (
        "Lottery runtime apply must delegate to the shared override helper."
    )
    assert 's.ai_interval_var.set("0")' in settings_body, (
        "Lottery GUI must force the displayed AI interval back to 0."
    )

    # (2) The shared override helper actually pushes the zero into cfg.
    #     The helper now lives in ``linux_do_gui_runtime.py`` (extracted
    #     from the GUI module). The GUI module retains a thin delegation
    #     wrapper so existing call sites keep working.
    runtime_source = _runtime_source_path().read_text(encoding="utf-8")
    overrides_match = re.search(
        r"def apply_lottery_runtime_overrides\(.*?(?=\n(?:def |\Z))",
        runtime_source,
        re.DOTALL,
    )
    assert overrides_match, (
        "apply_lottery_runtime_overrides() must live in linux_do_gui_runtime.py"
    )
    overrides_body = overrides_match.group(0)
    assert 'cfg_dict["ai_reply_interval_minutes"] = 0' in overrides_body, (
        "Lottery runtime override must zero ai_reply_interval_minutes in cfg."
    )
    assert 'set_runtime_cfg_attr("ai_reply_interval_minutes", 0)' in overrides_body, (
        "Lottery runtime override must also push 0 into the live cfg attr."
    )

    # The GUI module still owns the delegation entry point with the same
    # name so other callers don't break.
    assert "_apply_lottery_runtime_overrides(" in source, (
        "linux_do_gui.py must still expose _apply_lottery_runtime_overrides "
        "as a delegation wrapper."
    )

    # (3) User-facing copy explains the "wait + per-run cap" pacing model.
    #     The lottery tab body was extracted to ``linux_do_gui_lottery_tab``;
    #     check both files so the test survives the move.
    repo_root = Path(__file__).resolve().parents[2]
    lottery_tab_source = (repo_root / "linux_do_gui_lottery_tab.py").read_text(encoding="utf-8")
    combined = source + "\n" + lottery_tab_source
    assert "速度由等待 + 单轮上限共同控制" in combined, (
        "Lottery tab helper text should match the new pacing model."
    )
    assert "回复节奏跟随浏览等待（未额外设置评论间隔）" in combined, (
        "Bot runtime log should explain the lottery pacing semantics."
    )


@pytest.mark.parametrize("mode", ["off", "dry_run", "review", "live"])
def test_helper_supports_gui_runtime_modes(mode: str):
    """Sanity check the GUI runtime branch supports all visible modes."""
    # Trivial: the literal strings appear in the decision branches.
    source = _gui_source_path().read_text(encoding="utf-8")
    if mode == "off":
        assert 'mode == "off"' in source
    elif mode == "live":
        assert 'mode == "live"' in source
    elif mode == "review":
        assert 'ai_mode == "review"' in source
    # dry_run is the implicit else in the if/elif chain; covered by the
    # dry-run preview log message in the else branch.
    if mode == "dry_run":
        assert "[dry_run 预览]" in source
