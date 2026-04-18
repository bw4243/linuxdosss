"""Regression guard for GUI private-access boundary (B2d).

After B2b/B2c moved reply-generation logic into use cases, `linux_do_gui.py`
must not reach into private helpers (`_generate_reply`, `_can_reply_now`,
`_should_reply_to_post`) or manipulate AI-reply counters directly
(`reply_count_this_run`). This test pins the post-`0b6565c` state so a future
regression fails CI.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

FORBIDDEN_IDENTIFIERS = (
    "_generate_reply",
    "_can_reply_now",
    "_should_reply_to_post",
    "reply_count_this_run",
)


def _gui_source_path() -> Path:
    # tests/ lives under LinuxDo/; the GUI sits at repo root.
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui.py"
    assert path.exists(), f"linux_do_gui.py not found at {path}"
    return path


@pytest.mark.parametrize("identifier", FORBIDDEN_IDENTIFIERS)
def test_gui_does_not_reference_private_reply_internals(identifier: str) -> None:
    source = _gui_source_path().read_text(encoding="utf-8")
    pattern = re.compile(r"\b" + re.escape(identifier) + r"\b")
    matches = pattern.findall(source)
    assert not matches, (
        f"linux_do_gui.py must not reference '{identifier}' "
        f"(found {len(matches)} occurrence(s)). "
        f"This identifier belongs to the reply use cases; the GUI should "
        f"call the public use-case facade instead."
    )
