# tests/test_cookie_codec.py
"""Tests for cookie codec."""
import pytest
from cookie_codec import (
    selenium_cookie_to_playwright,
    playwright_cookie_to_selenium,
    to_flat_dict,
    from_flat_dict,
)


def test_selenium_to_playwright_basic():
    selenium = {"name": "test", "value": "val", "domain": "linux.do", "path": "/"}
    result = selenium_cookie_to_playwright(selenium)
    assert result["name"] == "test"
    assert result["value"] == "val"
    assert result["domain"] == "linux.do"
    assert result["path"] == "/"


def test_selenium_to_playwright_with_expiry():
    selenium = {"name": "test", "value": "val", "expiry": 1234567890}
    result = selenium_cookie_to_playwright(selenium)
    assert result["expires"] == 1234567890.0


def test_selenium_to_playwright_with_samesite():
    selenium = {"name": "test", "value": "val", "sameSite": "Lax"}
    result = selenium_cookie_to_playwright(selenium)
    assert result["sameSite"] == "Lax"


def test_playwright_to_selenium_basic():
    pw = {"name": "test", "value": "val", "domain": "linux.do", "path": "/"}
    result = playwright_cookie_to_selenium(pw)
    assert result["name"] == "test"
    assert result["value"] == "val"


def test_playwright_to_selenium_with_expires():
    pw = {"name": "test", "value": "val", "expires": 1234567890.5}
    result = playwright_cookie_to_selenium(pw)
    assert result["expiry"] == 1234567890


def test_to_flat_dict():
    cookies = [
        {"name": "a", "value": "1"},
        {"name": "b", "value": "2"},
        {"name": "c", "value": None},
    ]
    result = to_flat_dict(cookies)
    assert result == {"a": "1", "b": "2"}


def test_from_flat_dict():
    flat = {"a": "1", "b": "2"}
    result = from_flat_dict(flat)
    assert len(result) == 2
    assert result[0]["name"] == "a"
    assert result[0]["value"] == "1"


def test_from_flat_dict_filters_empty():
    flat = {"a": "1", "b": "", "c": None}
    result = from_flat_dict(flat)
    assert len(result) == 1
    assert result[0]["name"] == "a"
