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
