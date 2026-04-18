"""Smoke tests for ``scripts/ai_reply_metrics.py`` (D1a).

Mocks the facade via ``_load_facade`` monkeypatch so no SQLite or
``cfg`` is touched. Verifies the empty-DB shape matches the DoD
(``{"runs": 0, ...}`` JSON), plus derived-rate edge cases.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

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
