"""Credential-contained browser context request helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .models import FailureCategory


class BrowserSession:
    @dataclass(frozen=True)
    class FetchFailure(Exception):
        category: FailureCategory
        detail: str

    def __init__(self, context: Any) -> None:
        self._context = context

    async def fetch_json(self, url: str) -> dict[str, Any]:
        response = await self._context.request.get(url)
        if response.status in (401, 403):
            raise self.FetchFailure(FailureCategory.CHALLENGE_REQUIRED, "browser session requires verification")
        if response.status == 429:
            raise self.FetchFailure(FailureCategory.RATE_LIMITED, "upstream rate limited browser session")
        if response.status >= 500:
            raise self.FetchFailure(FailureCategory.UPSTREAM_UNAVAILABLE, "upstream browser request unavailable")
        if response.status >= 400:
            raise self.FetchFailure(FailureCategory.AUTH_EXPIRED, "browser session request was rejected")
        payload = await response.json()
        if not isinstance(payload, dict):
            raise self.FetchFailure(FailureCategory.UPSTREAM_UNAVAILABLE, "browser endpoint returned invalid JSON")
        return payload


class PersistentBrowserSession:
    """Lazy owner of one persistent async Chromium context."""

    def __init__(
        self,
        profile_path: Path,
        *,
        headless: bool = False,
        playwright_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._profile_path = profile_path
        self._headless = headless
        self._playwright_factory = playwright_factory
        self._playwright: Any = None
        self._context: Any = None
        self._lock = __import__("asyncio").Lock()

    async def _ensure_context(self) -> Any:
        async with self._lock:
            if self._context is not None:
                return self._context
            self._profile_path.mkdir(parents=True, exist_ok=True)
            if self._playwright_factory is None:
                from playwright.async_api import async_playwright

                self._playwright = await async_playwright().start()
            else:
                self._playwright = self._playwright_factory()
            self._context = await self._playwright.chromium.launch_persistent_context(
                str(self._profile_path),
                headless=self._headless,
                locale="zh-CN",
            )
            return self._context

    async def fetch_json(self, url: str) -> dict[str, Any]:
        context = await self._ensure_context()
        return await BrowserSession(context).fetch_json(url)

    async def close(self) -> None:
        async with self._lock:
            if self._context is not None:
                await self._context.close()
                self._context = None
            if self._playwright is not None:
                await self._playwright.stop()
                self._playwright = None
