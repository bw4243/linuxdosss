"""Unit tests for the clean-checkout watch validation helper."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.check_watch_clean_checkout import (  # noqa: E402
    DEFAULT_PYTEST_TARGETS,
    build_pytest_commands,
)


def test_build_pytest_commands_uses_quiet_pytest_groups() -> None:
    commands = build_pytest_commands(sys.executable)

    assert len(commands) == len(DEFAULT_PYTEST_TARGETS)
    assert commands[0][:3] == [sys.executable, "-m", "pytest"]
    assert commands[0][-1] == "-q"
    assert tuple(commands[0][3:-1]) == DEFAULT_PYTEST_TARGETS[0]
    assert tuple(commands[1][3:-1]) == ("ai_comment_core/tests/test_watch_settings.py",)


def test_build_pytest_commands_accepts_custom_targets() -> None:
    custom = build_pytest_commands(
        sys.executable,
        targets=(("content_watch/tests/test_rules.py",), ("LinuxDo/tests",)),
    )

    assert len(custom) == 2
    assert tuple(custom[1][3:-1]) == ("LinuxDo/tests",)
