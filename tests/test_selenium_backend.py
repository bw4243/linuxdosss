# tests/test_selenium_backend.py
"""Tests for Selenium backend adapter."""
import pytest
from unittest.mock import MagicMock, patch
from selenium_backend import SeleniumPageAdapter, SeleniumElementAdapter


def test_selenium_element_adapter_clear():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.clear()
    mock_element.clear.assert_called_once()
    assert result is adapter


def test_selenium_element_adapter_input():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.input("test")
    mock_element.input.assert_called_once_with("test")
    assert result is adapter


def test_selenium_element_adapter_click():
    mock_element = MagicMock()
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.click()
    mock_element.click.assert_called_once()
    assert result is adapter


def test_selenium_element_adapter_attr():
    mock_element = MagicMock()
    mock_element.attr.return_value = "value"
    adapter = SeleniumElementAdapter(mock_element)
    result = adapter.attr("name")
    mock_element.attr.assert_called_once_with("name")
    assert result == "value"


def test_selenium_page_adapter_properties():
    mock_page = MagicMock()
    mock_page.title = "Test Title"
    mock_page.url = "https://example.com"
    mock_page.page_source = "<html>test</html>"

    adapter = SeleniumPageAdapter(mock_page)
    assert adapter.title == "Test Title"
    assert adapter.url == "https://example.com"
    assert adapter.page_source == "<html>test</html>"


def test_selenium_page_adapter_cookies():
    mock_page = MagicMock()
    mock_page.driver.get_cookies.return_value = [{"name": "test", "value": "val"}]

    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.cookies()
    assert result == [{"name": "test", "value": "val"}]


def test_selenium_page_adapter_delete_cookie():
    mock_page = MagicMock()
    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.delete_cookie("test")
    mock_page.driver.delete_cookie.assert_called_once_with("test")
    assert result is True


def test_selenium_page_adapter_delete_cookie_returns_false_on_exception():
    mock_page = MagicMock()
    mock_page.driver.delete_cookie.side_effect = Exception("fail")
    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.delete_cookie("test")
    assert result is False


def test_selenium_page_adapter_add_cookies_strips_unsupported_keys():
    mock_page = MagicMock()
    adapter = SeleniumPageAdapter(mock_page)
    cookies = [
        {"name": "a", "value": "1", "sameSite": "Lax", "expirationDate": 123},
        {"name": "b", "value": "2"},
    ]
    added = adapter.add_cookies(cookies)
    assert added == 2
    # Verify sameSite and expirationDate were stripped
    calls = mock_page.driver.add_cookie.call_args_list
    assert "sameSite" not in calls[0][0][0]
    assert "expirationDate" not in calls[0][0][0]
    assert calls[0][0][0]["name"] == "a"
    assert calls[1][0][0]["name"] == "b"


def test_selenium_page_adapter_add_cookies_handles_failures():
    mock_page = MagicMock()
    mock_page.driver.add_cookie.side_effect = [Exception("fail"), None]
    adapter = SeleniumPageAdapter(mock_page)
    cookies = [{"name": "a", "value": "1"}, {"name": "b", "value": "2"}]
    added = adapter.add_cookies(cookies)
    assert added == 1  # Only second cookie succeeded


def test_selenium_page_adapter_export_storage_state_returns_dict():
    mock_page = MagicMock()
    mock_page.driver.get_cookies.return_value = [{"name": "test", "value": "val"}]
    adapter = SeleniumPageAdapter(mock_page)
    state = adapter.export_storage_state()
    assert state == {"cookies": [{"name": "test", "value": "val"}], "origins": []}


def test_selenium_page_adapter_export_storage_state_writes_file(tmp_path):
    mock_page = MagicMock()
    mock_page.driver.get_cookies.return_value = [{"name": "test", "value": "val"}]
    adapter = SeleniumPageAdapter(mock_page)
    path = tmp_path / "state.json"
    adapter.export_storage_state(path=str(path))
    import json
    data = json.loads(path.read_text())
    assert data["cookies"] == [{"name": "test", "value": "val"}]


def test_selenium_page_adapter_ele_returns_none():
    mock_page = MagicMock()
    mock_page.ele.return_value = None
    adapter = SeleniumPageAdapter(mock_page)
    result = adapter.ele("#missing", timeout=1)
    assert result is None
