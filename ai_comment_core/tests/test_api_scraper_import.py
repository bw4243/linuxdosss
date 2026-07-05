"""Regression tests for optional Selenium imports in watch-mode paths."""

from __future__ import annotations

import builtins
import importlib
import sys
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import patch


_TARGET_MODULES = (
    "ai_comment_core.cloudflare",
    "ai_comment_core.api_scraper",
)


@contextmanager
def _force_missing_selenium() -> Iterator[None]:
    """Import target modules as if ``selenium`` were not installed."""

    real_import = builtins.__import__
    saved_modules = {name: sys.modules.get(name) for name in _TARGET_MODULES}
    package = sys.modules.get("ai_comment_core")
    saved_package_attrs = {}
    if package is not None:
        for name in _TARGET_MODULES:
            attr_name = name.rsplit(".", 1)[1]
            saved_package_attrs[attr_name] = (
                hasattr(package, attr_name),
                getattr(package, attr_name, None),
            )

    def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "selenium" or name.startswith("selenium."):
            raise ModuleNotFoundError("No module named 'selenium'")
        return real_import(name, globals, locals, fromlist, level)

    try:
        for name in _TARGET_MODULES:
            sys.modules.pop(name, None)
        with patch("builtins.__import__", side_effect=_guarded_import):
            yield
    finally:
        for name in _TARGET_MODULES:
            sys.modules.pop(name, None)
        for name, module in saved_modules.items():
            if module is not None:
                sys.modules[name] = module
        package = sys.modules.get("ai_comment_core")
        if package is not None:
            for attr_name, (existed, value) in saved_package_attrs.items():
                if existed:
                    setattr(package, attr_name, value)
                elif hasattr(package, attr_name):
                    delattr(package, attr_name)


def test_api_scraper_imports_without_selenium_dependency() -> None:
    """Pure-HTTP watch imports must not hard-require Selenium."""

    with _force_missing_selenium():
        cloudflare = importlib.import_module("ai_comment_core.cloudflare")
        api_scraper = importlib.import_module("ai_comment_core.api_scraper")

    assert issubclass(cloudflare.WebDriverException, Exception)
    client = api_scraper.LinuxDoAPIClient()
    assert client.base_url
