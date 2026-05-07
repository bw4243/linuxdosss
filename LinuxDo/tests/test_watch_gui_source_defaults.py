"""Tests for watch GUI source fallback behavior."""

from __future__ import annotations

from linux_do_gui import _normalize_watch_sources_raw


def test_watch_sources_default_to_latest_when_unset() -> None:
    assert _normalize_watch_sources_raw(None) == "latest"


def test_watch_sources_default_to_latest_when_blank() -> None:
    assert _normalize_watch_sources_raw("") == "latest"
    assert _normalize_watch_sources_raw("   ") == "latest"


def test_watch_sources_preserve_explicit_configuration() -> None:
    assert _normalize_watch_sources_raw("latest,tag:deals") == "latest,tag:deals"
