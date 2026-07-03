# cloudflare_detector_adapter.py
"""Adapter to make Playwright Page compatible with CloudflareDetector."""
from typing import Any

from ai_comment_core.cloudflare import CloudflareDetector


class CloudflareDetectorAdapter:
    """Adapt Playwright Page to Selenium-style interface for CloudflareDetector.

    CloudflareDetector expects: title, current_url, page_source, execute_script()
    Playwright Page provides: title(), url, content(), evaluate()
    """

    def __init__(self, page):
        self._page = page

    @property
    def title(self) -> str:
        return self._page.title()

    @property
    def current_url(self) -> str:
        return self._page.url

    @property
    def page_source(self) -> str:
        return self._page.content()

    def execute_script(self, script: str) -> Any:
        return self._page.evaluate("(source) => (new Function(source))()", script)

    def has_challenge(self, strict: bool = False) -> bool:
        return CloudflareDetector().has_challenge(self, strict=strict)
