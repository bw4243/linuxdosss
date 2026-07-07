"""Tests for browser protocol compliance."""
import pytest
from browser_protocol import BrowserPage, BrowserElement


def test_browser_page_protocol_has_required_methods():
    """Verify BrowserPage protocol defines all required methods."""
    required_methods = [
        "get", "reload", "ele", "run_js", "save_screenshot",
        "stop_loading", "cookies", "add_cookies", "delete_cookie",
        "export_storage_state", "has_human_verification",
        "try_handle_bot_challenge", "back", "quit",
    ]
    for method in required_methods:
        assert hasattr(BrowserPage, method), f"BrowserPage missing: {method}"


def test_browser_page_protocol_has_required_properties():
    """Verify BrowserPage protocol defines all required properties."""
    required_props = ["title", "url", "page_source"]
    for prop in required_props:
        assert hasattr(BrowserPage, prop), f"BrowserPage missing property: {prop}"


def test_browser_element_protocol_has_required_methods():
    """Verify BrowserElement protocol defines all required methods."""
    required_methods = ["clear", "input", "click", "attr"]
    for method in required_methods:
        assert hasattr(BrowserElement, method), f"BrowserElement missing: {method}"
