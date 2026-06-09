#!/usr/bin/env python3
"""Evaluate the CDKey auto-claim release evidence gate."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - gate should report missing/invalid evidence
        return None


def _has_live_har(root: Path) -> bool:
    fixture_dir = root / "content_watch" / "tests" / "fixtures"
    if not fixture_dir.exists():
        return False
    from content_watch.cdkey_live_har import validate_cdkey_live_har

    for path in fixture_dir.glob("*cdkey*live*.har.json"):
        payload = _load_json(path)
        if isinstance(payload, dict) and validate_cdkey_live_har(payload).valid:
            return True
    return False


def _default_cdkey_settings(root: Path) -> dict[str, Any]:
    migrations_dir = root / "ai_comment_core" / "migrations"
    if not migrations_dir.exists():
        return {}

    from content_watch.store import WatchStore

    with tempfile.TemporaryDirectory(prefix="cdkey_gate_") as tmpdir:
        db_path = Path(tmpdir) / "gate.db"
        store = WatchStore(str(db_path), migrations_dir=str(migrations_dir))
        try:
            return store.get_cdkey_settings()
        finally:
            store.close()


def evaluate_gate(root: Path, default_settings: dict[str, Any] | None = None) -> dict[str, Any]:
    root = root.resolve()
    fixture_path = root / "content_watch" / "tests" / "fixtures" / "cdkey_claim_receive_get.har.json"
    protocol_doc = root / "docs" / "cdkey_claim_protocol.md"
    settings = default_settings if default_settings is not None else _default_cdkey_settings(root)
    has_fixture = fixture_path.exists() and _load_json(fixture_path) is not None
    has_protocol_doc = protocol_doc.exists()
    has_live_har = _has_live_har(root)
    default_mode = settings.get("mode")
    risk_ack = settings.get("risk_acknowledged")
    auto_claim_default_enabled = bool(
        settings.get("enabled") is True
        and default_mode == "auto_claim"
        and risk_ack is True
    )
    blockers = []
    if not has_live_har:
        blockers.append("validated_live_receive_har_required")
    if not has_protocol_doc:
        blockers.append("protocol_doc_required")
    if default_mode != "push_only":
        blockers.append("default_mode_must_remain_push_only")
    if risk_ack is not False:
        blockers.append("risk_acknowledged_default_must_remain_false")
    decision = "no_go" if blockers else "go"

    return {
        "decision": decision,
        "blockers": blockers,
        "has_fixture": has_fixture,
        "has_protocol_doc": has_protocol_doc,
        "has_live_har": has_live_har,
        "default_mode": default_mode,
        "risk_acknowledged_default": risk_ack,
        "auto_claim_default_enabled": auto_claim_default_enabled,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".", help="repository root to evaluate")
    args = parser.parse_args(argv)

    result = evaluate_gate(Path(args.root))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))

    unsafe_default = result["auto_claim_default_enabled"] is True
    missing_required = not result["has_fixture"] or not result["has_protocol_doc"]
    return 1 if unsafe_default or missing_required else 0


if __name__ == "__main__":
    raise SystemExit(main())
