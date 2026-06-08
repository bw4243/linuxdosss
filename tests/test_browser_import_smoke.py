"""Non-live browser backend import smoke tests."""
from __future__ import annotations

import importlib


def test_browser_factory_imports_without_launching_browser() -> None:
    module = importlib.import_module("browser_factory")

    assert callable(module.create_browser_page)
    assert callable(module.create_uc_page)


def test_selenium_fallback_backend_imports_without_launching_browser() -> None:
    seleniumbase_uc = importlib.import_module("seleniumbase_uc")
    selenium_backend = importlib.import_module("selenium_backend")

    assert callable(seleniumbase_uc.create_uc_page)
    assert callable(selenium_backend.create_sb_page)


def test_cloakbrowser_backend_imports_without_launching_browser() -> None:
    module = importlib.import_module("cloakbrowser_backend")

    assert callable(module.create_cb_page)
