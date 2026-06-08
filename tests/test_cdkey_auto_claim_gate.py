from __future__ import annotations

import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_current_repo_auto_claim_gate_is_no_go() -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    result = evaluate_gate(REPO_ROOT)

    assert result["decision"] == "no_go"
    assert result["has_fixture"] is True
    assert result["has_live_har"] is False


def test_auto_claim_gate_defaults_remain_disabled() -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    result = evaluate_gate(REPO_ROOT)

    assert result["default_mode"] == "push_only"
    assert result["risk_acknowledged_default"] is False
    assert result["auto_claim_default_enabled"] is False


def test_auto_claim_gate_detects_live_har_marker(tmp_path) -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    fixture_dir = tmp_path / "content_watch" / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "cdkey_claim_receive_get.har.json").write_text(
        json.dumps({"log": {"entries": []}}),
        encoding="utf-8",
    )
    (fixture_dir / "cdkey_claim_receive_live.har.json").write_text(
        json.dumps({"linuxdosss_live_browser_exported_har": True}),
        encoding="utf-8",
    )
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "cdkey_claim_protocol.md").write_text(
        "live browser-exported HAR capture is available",
        encoding="utf-8",
    )

    result = evaluate_gate(tmp_path)

    assert result["has_live_har"] is True
    assert result["decision"] == "go"
