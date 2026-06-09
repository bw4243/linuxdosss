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
    assert "validated_live_receive_har_required" in result["blockers"]


def test_auto_claim_gate_defaults_remain_disabled() -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    result = evaluate_gate(REPO_ROOT)

    assert result["default_mode"] == "push_only"
    assert result["risk_acknowledged_default"] is False
    assert result["auto_claim_default_enabled"] is False
    assert "default_mode_must_remain_push_only" not in result["blockers"]
    assert (
        "risk_acknowledged_default_must_remain_false"
        not in result["blockers"]
    )


def test_auto_claim_gate_reports_unsafe_default_blockers(tmp_path) -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    fixture_dir = tmp_path / "content_watch" / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "cdkey_claim_receive_get.har.json").write_text(
        json.dumps({"log": {"entries": []}}),
        encoding="utf-8",
    )
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "cdkey_claim_protocol.md").write_text(
        "CDKey claim protocol",
        encoding="utf-8",
    )

    result = evaluate_gate(
        tmp_path,
        default_settings={
            "enabled": True,
            "mode": "auto_claim",
            "risk_acknowledged": True,
        },
    )

    assert result["decision"] == "no_go"
    assert "default_mode_must_remain_push_only" in result["blockers"]
    assert "risk_acknowledged_default_must_remain_false" in result["blockers"]


def test_auto_claim_gate_reports_missing_protocol_doc_blocker(tmp_path) -> None:
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    fixture_dir = tmp_path / "content_watch" / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "cdkey_claim_receive_get.har.json").write_text(
        json.dumps({"log": {"entries": []}}),
        encoding="utf-8",
    )

    result = evaluate_gate(
        tmp_path,
        default_settings={
            "enabled": True,
            "mode": "push_only",
            "risk_acknowledged": False,
        },
    )

    assert result["decision"] == "no_go"
    assert "protocol_doc_required" in result["blockers"]


def test_auto_claim_gate_rejects_marker_only_live_har(tmp_path) -> None:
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

    assert result["has_live_har"] is False
    assert result["decision"] == "no_go"


def test_auto_claim_gate_accepts_validated_live_har(tmp_path) -> None:
    from content_watch.cdkey_live_har import sanitize_cdkey_live_har
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    fixture_dir = tmp_path / "content_watch" / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "cdkey_claim_receive_get.har.json").write_text(
        json.dumps({"log": {"entries": []}}),
        encoding="utf-8",
    )
    target_url = "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    live_har = sanitize_cdkey_live_har(
        {
            "log": {
                "entries": [
                    {
                        "request": {"method": "GET", "url": target_url, "headers": []},
                        "response": {
                            "status": 200,
                            "headers": [],
                            "content": {"text": "领取成功"},
                        },
                    }
                ]
            }
        },
        target_url,
    )
    (fixture_dir / "cdkey_claim_receive_live.har.json").write_text(
        json.dumps(live_har),
        encoding="utf-8",
    )
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "cdkey_claim_protocol.md").write_text(
        "live browser-exported HAR capture is available",
        encoding="utf-8",
    )

    result = evaluate_gate(
        tmp_path,
        default_settings={
            "enabled": True,
            "mode": "push_only",
            "risk_acknowledged": False,
        },
    )

    assert result["has_live_har"] is True
    assert result["blockers"] == []
    assert result["decision"] == "go"


def test_auto_claim_gate_rejects_unsafe_defaults_even_with_live_har(tmp_path) -> None:
    from content_watch.cdkey_live_har import sanitize_cdkey_live_har
    from scripts.check_cdkey_auto_claim_gate import evaluate_gate

    fixture_dir = tmp_path / "content_watch" / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "cdkey_claim_receive_get.har.json").write_text(
        json.dumps({"log": {"entries": []}}),
        encoding="utf-8",
    )
    target_url = "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    live_har = sanitize_cdkey_live_har(
        {
            "log": {
                "entries": [
                    {
                        "request": {"method": "GET", "url": target_url, "headers": []},
                        "response": {
                            "status": 200,
                            "headers": [],
                            "content": {"text": "领取成功"},
                        },
                    }
                ]
            }
        },
        target_url,
    )
    (fixture_dir / "cdkey_claim_receive_live.har.json").write_text(
        json.dumps(live_har),
        encoding="utf-8",
    )
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "cdkey_claim_protocol.md").write_text(
        "live browser-exported HAR capture is available",
        encoding="utf-8",
    )

    result = evaluate_gate(
        tmp_path,
        default_settings={
            "enabled": True,
            "mode": "auto_claim",
            "risk_acknowledged": True,
        },
    )

    assert result["has_live_har"] is True
    assert result["decision"] == "no_go"
    assert "default_mode_must_remain_push_only" in result["blockers"]
    assert "risk_acknowledged_default_must_remain_false" in result["blockers"]
