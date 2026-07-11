"""Credential-contained browser context request helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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
