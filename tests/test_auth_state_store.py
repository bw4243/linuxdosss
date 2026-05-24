# tests/test_auth_state_store.py
"""Tests for auth state store."""
import json
import pytest
import tempfile
from pathlib import Path
from auth_state_store import AuthStateStore


@pytest.fixture
def store(tmp_path):
    browser_dir = tmp_path / "browser"
    api_dir = tmp_path / "api"
    return AuthStateStore(browser_dir, api_dir)


def test_save_and_load_cookies(store):
    cookies = [{"name": "test", "value": "val"}]
    assert store.save_cookies(cookies) is True

    flat = store.load_cookies_flat()
    assert flat == {"test": "val"}

    full = store.load_cookies_full()
    assert full == [{"name": "test", "value": "val"}]


def test_load_state_returns_none_when_missing(store):
    assert store.load_state() is None


def test_load_cookies_flat_returns_none_when_missing(store):
    assert store.load_cookies_flat() is None


def test_save_cookies_creates_directories(store):
    cookies = [{"name": "a", "value": "1"}]
    store.save_cookies(cookies)
    assert store.browser_state_dir.exists()
    assert store.api_cookie_dir.exists()


def test_save_state_with_mock_page(store):
    from unittest.mock import MagicMock
    page = MagicMock()

    def fake_export(path):
        Path(path).write_text(json.dumps({"cookies": [], "origins": []}))

    page.export_storage_state.side_effect = fake_export

    result = store.save_state(page)
    assert result is True
    assert store.state_path.exists()
    loaded = store.load_state()
    assert loaded == {"cookies": [], "origins": []}
