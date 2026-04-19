"""Smoke tests for ``scripts/sample_drafts_for_review.py`` (D1a, D1x-a).

Loads the script as a module without executing its ``__main__`` block,
then exercises the pure formatter + the CLI ``main()`` with a mocked
facade. The real facade import path is bypassed via monkeypatching
``_load_facade``, so these tests never touch SQLite or ``cfg``.

D1x-a adds a schema preflight stage before facade access; the
``TestPreflight`` class covers the fail-fast path, and ``TestMain``
uses an autouse fixture to stub preflight as "ok" so existing
assertions keep reading the facade output only.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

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


def _ok_probe(_cols):
    return SimpleNamespace(ok=True, db_path="fake", error=None, missing=())


def _fail_probe(message: str, missing=()):
    return SimpleNamespace(
        ok=False, db_path="fake", error=message, missing=missing
    )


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
    @pytest.fixture(autouse=True)
    def _stub_preflight_ok(self, script, monkeypatch):
        """Default preflight to 'ok' so TestMain exercises only the facade path.
        TestPreflight below tests the preflight-failure branch explicitly."""
        monkeypatch.setattr(
            script, "_load_verify_schema", lambda: _ok_probe
        )

    def test_empty_db_with_allow_partial_renders_header(
        self, script, monkeypatch, capsys
    ):
        """D1x-b: empty DB is legal only with --allow-partial; default would
        trigger the sample guard (see TestSampleQuantityGuard)."""
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: []))
        rc = script.main(["--limit", "3", "--seed", "0", "--allow-partial"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "| post_id" in out
        assert "_no drafts found" in out

    def test_populated_rows_are_rendered(self, script, monkeypatch, capsys):
        """Exactly --limit rows available → exports without needing
        --allow-partial."""
        fake_rows = [
            (1, 100, "First", "Draft A", 1_700_000_000),
            (2, 200, "Second", "Draft B", 1_700_000_500),
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: fake_rows))
        rc = script.main(["--limit", "2"])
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


class TestSampleQuantityGuard:
    """D1x-b — refuse to export fewer than --limit drafts by default."""

    @pytest.fixture(autouse=True)
    def _stub_preflight_ok(self, script, monkeypatch):
        monkeypatch.setattr(
            script, "_load_verify_schema", lambda: _ok_probe
        )

    def test_zero_rows_below_limit_fails_with_exit_4(
        self, script, monkeypatch, capsys
    ):
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: []))
        rc = script.main(["--limit", "20"])
        assert rc == 4
        err = capsys.readouterr().err
        assert "sample guard" in err
        assert "only 0 draft(s) available" in err
        assert "--limit=20" in err
        assert "--allow-partial" in err  # tells user how to override

    def test_partial_rows_below_limit_fails_with_exit_4(
        self, script, monkeypatch, capsys
    ):
        rows = [
            (i, i, f"t{i}", f"d{i}", 1_700_000_000 + i) for i in range(6)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        rc = script.main(["--limit", "20"])
        assert rc == 4
        assert "only 6 draft(s)" in capsys.readouterr().err

    def test_rows_equal_to_limit_succeeds_without_allow_partial(
        self, script, monkeypatch, capsys
    ):
        rows = [
            (i, i, f"t{i}", f"d{i}", 1_700_000_000 + i) for i in range(20)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        rc = script.main(["--limit", "20"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "| post_id" in out
        # 20 data rows rendered
        data_lines = [l for l in out.splitlines() if l.startswith("| ") and "post_id" not in l and "---" not in l and "_no drafts" not in l]
        assert len(data_lines) == 20

    def test_rows_greater_than_limit_succeeds(
        self, script, monkeypatch, capsys
    ):
        rows = [
            (i, i, f"t{i}", f"d{i}", 1_700_000_000 + i) for i in range(50)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        rc = script.main(["--limit", "20"])
        assert rc == 0

    def test_allow_partial_exports_what_exists(
        self, script, monkeypatch, capsys
    ):
        rows = [
            (i, i, f"t{i}", f"d{i}", 1_700_000_000 + i) for i in range(6)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        rc = script.main(["--limit", "20", "--allow-partial"])
        assert rc == 0
        captured = capsys.readouterr()
        # stdout: Markdown table with 6 rows
        assert "| post_id" in captured.out
        assert "allow_partial=True" in captured.out  # in the footer comment
        # stderr: explicit warning that this isn't valid for D1b
        assert "WARNING" in captured.err
        assert "6/20" in captured.err
        assert "NOT valid for D1b" in captured.err

    def test_allow_partial_with_enough_rows_no_warning(
        self, script, monkeypatch, capsys
    ):
        """--allow-partial is harmless when the sample is already complete:
        no warning should be printed."""
        rows = [
            (i, i, f"t{i}", f"d{i}", 1_700_000_000 + i) for i in range(25)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        rc = script.main(["--limit", "20", "--allow-partial"])
        assert rc == 0
        err = capsys.readouterr().err
        assert "WARNING" not in err

    def test_since_filter_narrowing_below_limit_fails(
        self, script, monkeypatch, capsys
    ):
        """Guard fires on post-filter row count, not raw DB count. 50 drafts
        total but only 3 inside --since → exit 4 by default."""
        now = 1_700_000_000
        rows = [
            (i, i, f"t{i}", f"d{i}", now - (i + 1) * 3600) for i in range(50)
        ]
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: rows))
        monkeypatch.setattr(script.time, "time", lambda: float(now))
        # --since 3h keeps rows with decided_at >= now - 3*3600 → only 3 rows
        rc = script.main(["--limit", "20", "--since", "3h"])
        assert rc == 4
        assert "only 3 draft(s)" in capsys.readouterr().err


class TestPreflight:
    """D1x-a — schema preflight fail-fast before facade / random draws."""

    def test_required_columns_cover_draft_axis(self, script):
        cols = script.REQUIRED_COLUMNS_DRAFTS
        assert "ai_reply_decision" in cols
        assert "ai_reply_decided_at" in cols
        assert "ai_reply_draft" in cols
        # The sampler only reads decision-axis rows; status/at aren't
        # required here (metrics script has its own column set).
        assert "ai_reply_status" not in cols

    def test_missing_db_exits_nonzero_and_prints_error(
        self, script, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (
                lambda cols: _fail_probe(
                    "database file not found: /tmp/no.db",
                    missing=("/tmp/no.db",),
                )
            ),
        )
        rc = script.main(["--limit", "5"])
        assert rc != 0
        err = capsys.readouterr().err
        assert "preflight failed" in err
        assert "/tmp/no.db" in err

    def test_missing_table_exits_nonzero(self, script, monkeypatch, capsys):
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (
                lambda cols: _fail_probe(
                    "required table 'posts' not found in /db.sqlite",
                    missing=("posts",),
                )
            ),
        )
        rc = script.main(["--limit", "5"])
        assert rc != 0
        assert "posts" in capsys.readouterr().err

    def test_missing_column_exits_nonzero(self, script, monkeypatch, capsys):
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (
                lambda cols: _fail_probe(
                    "required column(s) missing in posts: ai_reply_draft",
                    missing=("ai_reply_draft",),
                )
            ),
        )
        rc = script.main(["--limit", "5"])
        assert rc != 0
        assert "ai_reply_draft" in capsys.readouterr().err

    def test_facade_not_touched_on_preflight_failure(
        self, script, monkeypatch
    ):
        calls = {"facade": 0}

        def _boom_facade():
            calls["facade"] += 1
            return lambda limit: []

        monkeypatch.setattr(script, "_load_facade", _boom_facade)
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (lambda cols: _fail_probe("schema broken")),
        )
        rc = script.main(["--limit", "5"])
        assert rc != 0
        assert calls["facade"] == 0

    def test_ok_preflight_still_renders_empty_placeholder(
        self, script, monkeypatch, capsys
    ):
        """DoD: valid-but-empty DB still exits 0 with header + placeholder
        when --allow-partial is explicit. (Default now blocks via D1x-b
        sample guard — see TestSampleQuantityGuard.)"""
        monkeypatch.setattr(
            script, "_load_verify_schema", lambda: _ok_probe
        )
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda limit: []))
        rc = script.main(["--limit", "5", "--allow-partial"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "_no drafts found" in out

    def test_preflight_runs_before_argparse_side_effects(
        self, script, monkeypatch, capsys
    ):
        """Bad --since is caught FIRST (local validation), but a valid arg
        set must still hit preflight before any facade work."""
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (lambda cols: _fail_probe("schema missing")),
        )
        called = {"facade": 0}

        def _tracking_facade():
            called["facade"] += 1
            return lambda limit: []

        monkeypatch.setattr(script, "_load_facade", _tracking_facade)
        rc = script.main(["--limit", "3", "--since", "7d"])
        assert rc != 0
        assert called["facade"] == 0
