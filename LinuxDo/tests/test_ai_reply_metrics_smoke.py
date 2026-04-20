"""Smoke tests for ``scripts/ai_reply_metrics.py`` (D1a, D1x-a).

Mocks the facade via ``_load_facade`` monkeypatch so no SQLite or
``cfg`` is touched. Verifies the empty-DB shape matches the DoD
(``{"runs": 0, ...}`` JSON), plus derived-rate edge cases.

D1x-a adds a schema preflight stage before facade access; the
``TestPreflight`` class covers the fail-fast path, and ``TestMain``
uses an autouse fixture to stub preflight as "ok" so existing
assertions keep reading the facade output only.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "ai_reply_metrics.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ai_reply_metrics", SCRIPT_PATH)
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


class TestParseSince:
    @pytest.mark.parametrize(
        "spec,expected",
        [("7d", 7 * 86400), ("24h", 24 * 3600), ("30m", 1800), ("90s", 90)],
    )
    def test_valid(self, script, spec, expected):
        assert script.parse_since(spec) == expected

    @pytest.mark.parametrize("bad", ["", "7x", "abc", "-1d"])
    def test_invalid(self, script, bad):
        with pytest.raises(ValueError):
            script.parse_since(bad)


class TestBuildMetrics:
    def test_empty_counts_gives_zero_runs(self, script):
        m = script.build_metrics(
            {"decisions": {}, "statuses": {}},
            period="7d",
            end_epoch=1_700_000_000,
            duration_seconds=7 * 86400,
        )
        assert m["runs"] == 0
        assert m["period"] == "7d"
        assert m["decision_counts"] == {"drafted": 0, "published": 0, "skipped": 0}
        assert m["status_counts"] == {}
        # All derived rates are None when denominators are zero
        for v in m["derived_rates"].values():
            assert v is None

    def test_missing_subdicts_default_to_empty(self, script):
        m = script.build_metrics(
            {},
            period="24h",
            end_epoch=1_700_000_000,
            duration_seconds=86400,
        )
        assert m["runs"] == 0
        assert m["decision_counts"] == {"drafted": 0, "published": 0, "skipped": 0}

    def test_publish_and_skip_rates(self, script):
        m = script.build_metrics(
            {
                "decisions": {"drafted": 10, "published": 3, "skipped": 2},
                "statuses": {"replied": 3, "failed": 1},
            },
            period="7d",
            end_epoch=1_700_000_000,
            duration_seconds=7 * 86400,
        )
        assert m["runs"] == 15  # 10 + 3 + 2
        assert m["derived_rates"]["publish_rate"] == round(3 / 15, 4)
        assert m["derived_rates"]["skip_rate"] == round(2 / 15, 4)
        assert m["derived_rates"]["failure_rate"] == round(1 / 4, 4)

    def test_start_epoch_never_negative(self, script):
        m = script.build_metrics(
            {},
            period="7d",
            end_epoch=100,  # way before duration
            duration_seconds=7 * 86400,
        )
        assert m["period_start_epoch"] == 0

    def test_notes_mention_untracked_metrics(self, script):
        m = script.build_metrics(
            {},
            period="7d",
            end_epoch=1_700_000_000,
            duration_seconds=7 * 86400,
        )
        joined = "\n".join(m["notes"])
        assert "timeout_rate" in joined
        assert "generation_latency" in joined
        assert "author_filter" in joined


class TestMain:
    @pytest.fixture(autouse=True)
    def _stub_preflight_ok(self, script, monkeypatch):
        """Default preflight to 'ok' so TestMain exercises only the facade path.
        TestPreflight below tests the preflight-failure branch explicitly."""
        monkeypatch.setattr(
            script, "_load_verify_schema", lambda: _ok_probe
        )

    def test_empty_db_outputs_runs_zero_json(self, script, monkeypatch, capsys):
        monkeypatch.setattr(
            script,
            "_load_facade",
            lambda: (lambda since_epoch: {"decisions": {}, "statuses": {}}),
        )
        rc = script.main(["--since", "7d"])
        assert rc == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["runs"] == 0
        assert data["period"] == "7d"
        assert "decision_counts" in data
        assert "derived_rates" in data

    def test_populated_counts(self, script, monkeypatch, capsys):
        monkeypatch.setattr(
            script,
            "_load_facade",
            lambda: (
                lambda since_epoch: {
                    "decisions": {"drafted": 8, "published": 2, "skipped": 1},
                    "statuses": {"replied": 2, "failed": 0},
                }
            ),
        )
        rc = script.main(["--since", "24h"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["runs"] == 11
        assert data["decision_counts"]["drafted"] == 8
        assert data["status_counts"]["replied"] == 2
        assert data["derived_rates"]["publish_rate"] == round(2 / 11, 4)

    def test_facade_none_treated_as_empty(self, script, monkeypatch, capsys):
        """Facade errors should degrade to {"runs":0}, never crash the CLI."""
        monkeypatch.setattr(script, "_load_facade", lambda: (lambda since_epoch: None))
        rc = script.main(["--since", "7d"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["runs"] == 0

    def test_bad_since_returns_nonzero_without_facade(
        self, script, monkeypatch, capsys
    ):
        called = {"n": 0}

        def _boom():
            called["n"] += 1
            return lambda since_epoch: {}

        monkeypatch.setattr(script, "_load_facade", _boom)
        rc = script.main(["--since", "nope"])
        assert rc != 0
        assert called["n"] == 0


class TestPreflight:
    """D1x-a — schema preflight fail-fast before the facade is touched."""

    def test_required_columns_cover_metrics_axes(self, script):
        cols = script.REQUIRED_COLUMNS_METRICS
        # Decision axis (A2) + legacy status axis — metrics needs both
        assert "ai_reply_decision" in cols
        assert "ai_reply_decided_at" in cols
        assert "ai_reply_draft" in cols
        assert "ai_reply_status" in cols
        assert "ai_reply_at" in cols

    def test_missing_db_exits_nonzero_and_prints_error(
        self, script, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (
                lambda cols: _fail_probe(
                    "database file not found: /tmp/no.db", missing=("/tmp/no.db",)
                )
            ),
        )
        rc = script.main(["--since", "7d"])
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
        rc = script.main(["--since", "7d"])
        assert rc != 0
        assert "posts" in capsys.readouterr().err

    def test_missing_column_exits_nonzero(self, script, monkeypatch, capsys):
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (
                lambda cols: _fail_probe(
                    "required column(s) missing in posts: ai_reply_status",
                    missing=("ai_reply_status",),
                )
            ),
        )
        rc = script.main(["--since", "7d"])
        assert rc != 0
        assert "ai_reply_status" in capsys.readouterr().err

    def test_facade_not_touched_on_preflight_failure(
        self, script, monkeypatch
    ):
        """If the schema is broken we MUST NOT open the facade — that's
        what would silently return 0 rows and mask the real problem."""
        calls = {"facade": 0}

        def _boom_facade():
            calls["facade"] += 1
            return lambda since_epoch: {"decisions": {}, "statuses": {}}

        monkeypatch.setattr(script, "_load_facade", _boom_facade)
        monkeypatch.setattr(
            script,
            "_load_verify_schema",
            lambda: (lambda cols: _fail_probe("schema broken")),
        )
        rc = script.main(["--since", "7d"])
        assert rc != 0
        assert calls["facade"] == 0

    def test_ok_preflight_still_produces_empty_runs_zero(
        self, script, monkeypatch, capsys
    ):
        """DoD: empty-but-valid DB still exits 0 with runs=0 placeholder."""
        monkeypatch.setattr(
            script, "_load_verify_schema", lambda: _ok_probe
        )
        monkeypatch.setattr(
            script,
            "_load_facade",
            lambda: (lambda since_epoch: {"decisions": {}, "statuses": {}}),
        )
        rc = script.main(["--since", "7d"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["runs"] == 0
