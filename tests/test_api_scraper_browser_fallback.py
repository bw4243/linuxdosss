from __future__ import annotations

import builtins
import sys
from types import ModuleType

from ai_comment_core.api_scraper import LinuxDoAPIClient


def test_browser_fallback_records_missing_dependency(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "browser_factory":
            raise ModuleNotFoundError("No module named 'cloakbrowser'")
        return real_import(name, *args, **kwargs)

    client = LinuxDoAPIClient()
    monkeypatch.setattr(builtins, "__import__", fake_import)

    assert client._get_browser_topic_page() is None
    assert client.browser_fallback_health()["available"] is False
    assert client.browser_fallback_health()["reason"] == "missing_dependency"
    assert "cloakbrowser" in client.browser_fallback_health()["detail"]


def test_browser_fallback_create_failure_classifies_missing_dependency(monkeypatch):
    module = ModuleType("browser_factory")

    def create_browser_page(**_kwargs):
        raise ModuleNotFoundError("No module named 'cloakbrowser'")

    module.create_browser_page = create_browser_page  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "browser_factory", module)

    client = LinuxDoAPIClient()

    assert client._get_browser_topic_page() is None
    assert client.browser_fallback_health()["available"] is False
    assert client.browser_fallback_health()["reason"] == "missing_dependency"
    assert "cloakbrowser" in client.browser_fallback_health()["detail"]
