from __future__ import annotations

from unittest.mock import MagicMock

from ai_comment_core import api_scraper
from ai_comment_core.api_scraper import LinuxDoAPIClient


def test_api_client_impersonation_uses_shared_selector(monkeypatch) -> None:
    selector = MagicMock(return_value="chrome115")
    monkeypatch.setattr(api_scraper, "choose_impersonate", selector)

    result = LinuxDoAPIClient._derive_impersonate_from_ua("Mozilla/5.0 Chrome/148.0.0.0")

    assert result == "chrome115"
    selector.assert_called_once_with("Mozilla/5.0 Chrome/148.0.0.0")
