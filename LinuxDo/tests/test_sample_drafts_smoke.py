"""Smoke tests for ``scripts/sample_drafts_for_review.py`` (D1a).

Loads the script as a module without executing its ``__main__`` block,
then exercises the pure formatter + the CLI ``main()`` with a mocked
facade. The real facade import path is bypassed via monkeypatching
``_load_facade``, so these tests never touch SQLite or ``cfg``.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "sample_drafts_for_review.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "sample_drafts_for_review", SCRIPT_PATH
    )
    assert spec and spec.loader, f"cannot load {SCRIPT_PATH}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def script() -> ModuleType:
    return _load_script()


class TestFormatter:
    def test_empty_rows_has_placeholder(self, script):
        md = script.format_drafts_markdown([])
        assert "| post_id" in md  # header
        assert "_no drafts found" in md  # placeholder row

    def test_renders_rows(self, script):
        rows = [
            (7, 4242, "Title", "Draft body", 1700000000),
            (8, None, "Other", "Second draft", None),
        ]
        md = script.format_drafts_markdown(rows)
        assert "| 7 |" in md
        assert "| 4242 |" in md
        assert "Title" in md
        assert "Draft body" in md
        # topic_id=None renders as empty cell, not 'None'
        assert " None " not in md

    def test_pipe_is_escaped(self, script):
        rows = [(1, 10, "A | B", "x | y", 1_700_000_000)]
        md = script.format_drafts_markdown(rows)
        assert r"A \| B" in md
        assert r"x \| y" in md

    def test_newline_is_stripped(self, script):
        rows = [(1, 10, "multi\nline", "draft\r\nbody", 1_700_000_000)]
        md = script.format_drafts_markdown(rows)
        assert "multi line" in md
        assert "draft body" in md

    def test_truncates_long_values(self, script):
        rows = [(1, 1, "x" * 200, "y" * 400, None)]
        md = script.format_drafts_markdown(rows)
        # title truncated at 60, draft at 120
        assert "…" in md


class TestParseSince:
    @pytest.mark.parametrize(
        "spec,expected_seconds",
        [
            ("7d", 7 * 86400),
            ("24h", 24 * 3600),
            ("30m", 30 * 60),
            ("90s", 90),
            ("0d", 0),
        ],
    )
    def test_valid(self, script, spec, expected_seconds):
        assert script.parse_since(spec) == expected_seconds

    @pytest.mark.parametrize("bad", ["", "7x", "abc", "-5d"])
    def test_invalid(self, script, bad):
        with pytest.raises(ValueError):
            script.parse_since(bad)


class TestFilterSince:
    def test_keeps_rows_at_or_after_cutoff(self, script):
        rows = [(1, 1, "t", "d", 100), (2, 2, "t", "d", 50), (3, 3, "t", "d", None)]
        assert script._filter_since(rows, 100) == [(1, 1, "t", "d", 100)]

    def test_no_cutoff_returns_all(self, script):
        rows = [(1, 1, "t", "d", 100), (2, 2, "t", "d", None)]
        assert script._filter_since(rows, None) == rows


class TestMain:
    def test_empty_db_exits_zero_and_renders_header(
        self, script, monkeypatch, capsys
    ):
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: []))
        rc = script.main(["--limit", "3", "--seed", "0"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "| post_id" in out
        assert "_no drafts found" in out

    def test_populated_rows_are_rendered(self, script, monkeypatch, capsys):
        fake_rows = [
            (1, 100, "First", "Draft A", 1_700_000_000),
            (2, 200, "Second", "Draft B", 1_700_000_500),
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: fake_rows))
        rc = script.main(["--limit", "5"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "First" in out
        assert "Draft A" in out
        assert "Second" in out

    def test_seed_shuffles_deterministically(self, script, monkeypatch, capsys):
        fake_rows = [
            (i, i, f"title-{i}", f"draft-{i}", 1_700_000_000 + i) for i in range(5)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: fake_rows))

        rc1 = script.main(["--limit", "3", "--seed", "42"])
        out1 = capsys.readouterr().out
        rc2 = script.main(["--limit", "3", "--seed", "42"])
        out2 = capsys.readouterr().out
        assert rc1 == rc2 == 0
        # Same seed → same output (byte-equal modulo the dynamic exported count)
        core1 = "\n".join(l for l in out1.splitlines() if not l.startswith("<!--"))
        core2 = "\n".join(l for l in out2.splitlines() if not l.startswith("<!--"))
        assert core1 == core2

    def test_bad_since_returns_nonzero(self, script, monkeypatch, capsys):
        # Should fail BEFORE the facade is loaded
        called = {"n": 0}

        def _boom():
            called["n"] += 1
            return lambda limit: []

        monkeypatch.setattr(script, "_load_facade", _boom)
        rc = script.main(["--since", "not-a-duration"])
        assert rc != 0
        assert called["n"] == 0  # facade was never loaded

    def test_non_positive_limit_returns_nonzero(self, script, monkeypatch):
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: []))
        assert script.main(["--limit", "0"]) != 0
        assert script.main(["--limit", "-3"]) != 0
