# tests/test_legacy_state_migrator.py
"""Tests for legacy state migrator."""
import json
import pytest
from pathlib import Path
from legacy_state_migrator import migrate_legacy_cookies


def test_migrate_flat_format(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies_path.write_text(json.dumps({"session": "abc123", "user": "test"}))

    target_dir = tmp_path / "migrated"
    result = migrate_legacy_cookies(cookies_path, target_dir)

    assert result is True
    assert (target_dir / "cookies.full.json").exists()
    assert (target_dir / "cookies.flat.json").exists()
    assert (tmp_path / "cookies.json.bak").exists()


def test_migrate_list_format(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies = [
        {"name": "session", "value": "abc123", "domain": "linux.do"},
        {"name": "user", "value": "test", "domain": "linux.do"},
    ]
    cookies_path.write_text(json.dumps(cookies))

    target_dir = tmp_path / "migrated"
    result = migrate_legacy_cookies(cookies_path, target_dir)

    assert result is True
    full = json.loads((target_dir / "cookies.full.json").read_text())
    assert len(full) == 2


def test_migrate_returns_false_when_missing(tmp_path):
    result = migrate_legacy_cookies(tmp_path / "missing.json", tmp_path / "target")
    assert result is False


def test_migrate_preserves_backup(tmp_path):
    cookies_path = tmp_path / "cookies.json"
    cookies_path.write_text(json.dumps({"test": "value"}))

    migrate_legacy_cookies(cookies_path, tmp_path / "migrated")

    bak = tmp_path / "cookies.json.bak"
    assert bak.exists()
    assert bak.read_text() == '{"test": "value"}'
