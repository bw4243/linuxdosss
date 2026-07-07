# tests/test_cloakbrowser_backend.py
"""Tests for CloakBrowser backend."""
import pytest
from unittest.mock import MagicMock, patch
from cloakbrowser_backend import CBElement, CBPage, create_cb_page


def test_cb_element_clear():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.clear()
    locator.fill.assert_called_once_with("")
    assert result is element


def test_cb_element_input():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.input("test")
    locator.click.assert_called_once()
    locator.type.assert_called_once_with("test")
    assert result is element


def test_cb_element_click():
    locator = MagicMock()
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.click()
    locator.click.assert_called_once()
    assert result is element


def test_cb_element_attr():
    locator = MagicMock()
    locator.get_attribute.return_value = "value"
    page = MagicMock()
    element = CBElement(page, locator)
    result = element.attr("name")
    locator.get_attribute.assert_called_once_with("name")
    assert result == "value"


def test_cb_page_properties():
    page = MagicMock()
    page.title.return_value = "Test"
    page.url = "https://example.com"
    page.content.return_value = "<html></html>"
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    assert cb_page.title == "Test"
    assert cb_page.url == "https://example.com"
    assert cb_page.page_source == "<html></html>"


def test_cb_page_cookies():
    page = MagicMock()
    context = MagicMock()
    context.cookies.return_value = [{"name": "test"}]

    cb_page = CBPage(page=page, context=context)
    assert cb_page.cookies() == [{"name": "test"}]


def test_cb_page_add_cookies():
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    result = cb_page.add_cookies([{"name": "test"}])
    context.add_cookies.assert_called_once_with([{"name": "test"}])
    assert result == 1


def test_cb_page_delete_cookie():
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    result = cb_page.delete_cookie("test")
    context.clear_cookies.assert_called_once_with(name="test")
    assert result is True


def test_cb_page_back_delegates_to_playwright_page():
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    cb_page.back()

    page.go_back.assert_called_once_with(wait_until="domcontentloaded")


def test_cb_page_quit_persistent():
    """Persistent context: close context only."""
    page = MagicMock()
    context = MagicMock()

    cb_page = CBPage(page=page, context=context)
    cb_page.quit()
    context.close.assert_called_once()


def test_cb_page_quit_non_persistent():
    """Non-persistent: close via close_owner."""
    page = MagicMock()
    context = MagicMock()
    close_owner = MagicMock()

    cb_page = CBPage(page=page, context=context, close_owner=close_owner)
    cb_page.quit()
    close_owner.assert_called_once()


def test_create_cb_page_treats_blank_proxy_as_disabled(tmp_path):
    """Blank GUI proxy setting must not be passed as an invalid URL."""
    context = MagicMock()
    context.new_page.return_value = MagicMock()

    with patch("cloakbrowser.launch_persistent_context", return_value=context) as launch:
        create_cb_page(
            headless=True,
            proxy="",
            user_data_dir=str(tmp_path / "profile"),
        )

    assert launch.call_args.kwargs["proxy"] is None


def test_create_cb_page_adds_scheme_to_host_port_proxy(tmp_path):
    context = MagicMock()
    context.new_page.return_value = MagicMock()

    with patch("cloakbrowser.launch_persistent_context", return_value=context) as launch:
        create_cb_page(
            headless=True,
            proxy="127.0.0.1:7897",
            user_data_dir=str(tmp_path / "profile"),
        )

    assert launch.call_args.kwargs["proxy"] == "http://127.0.0.1:7897"
