from __future__ import annotations

from typing import Any, Sequence

import requests

from ..base import AIBackend
from ..errors import (
    AIConfigurationError,
    AIConnectionError,
    AIProviderError,
    AIRateLimitError,
    AIResponseError,
    AITimeoutError,
)
from ..types import AIMessage, AIOptions, AIResult


class AnthropicCompatibleBackend(AIBackend):
    """Backend for Anthropic-compatible APIs (Claude-style endpoints)."""

    name = "anthropic_compatible"

    def __init__(self, *, api_key: str, base_url: str, model_name: str):
        if not api_key:
            raise AIConfigurationError(
                "AI API key not configured for anthropic_compatible backend"
            )
        if not base_url:
            raise AIConfigurationError(
                "AI base URL not configured for anthropic_compatible backend"
            )

        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.default_model_name = model_name

    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        model_name = options.model_name or self.default_model_name

        system_prompt = ""
        user_messages = []
        for msg in messages:
            if msg.role == "system":
                system_prompt = msg.content
            else:
                user_messages.append({"role": msg.role, "content": msg.content})

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": user_messages,
            "max_tokens": options.max_tokens or 1024,
            "thinking": {
                "type": "disabled",
            },
        }

        if system_prompt:
            payload["system"] = system_prompt

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "Accept-Encoding": "identity",
        }

        try:
            url = f"{self.base_url}/messages"
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=options.timeout_seconds,
            )

            if response.status_code == 429:
                raise AIRateLimitError(
                    f"Rate limit exceeded: {response.text}",
                    original_error=None,
                )

            if response.status_code != 200:
                raise AIResponseError(
                    f"API returned status {response.status_code}: {response.text[:200]}",
                    original_error=None,
                )

            data = response.json()
            text = self._extract_text(data)

            if not text:
                raise AIResponseError(
                    "Anthropic-compatible backend returned empty content",
                    original_error=None,
                )

            usage = data.get("usage", {})
            prompt_tokens = usage.get("input_tokens")
            completion_tokens = usage.get("output_tokens")
            total_tokens = (
                (prompt_tokens + completion_tokens)
                if prompt_tokens is not None and completion_tokens is not None
                else None
            )

            return AIResult(
                text=text,
                provider=self.name,
                model=model_name,
                raw=data,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            )

        except requests.exceptions.Timeout as exc:
            raise AITimeoutError(
                f"Request timed out: {exc}",
                original_error=exc,
            )
        except requests.exceptions.ConnectionError as exc:
            raise AIConnectionError(
                f"Connection error: {exc}",
                original_error=exc,
            )
        except AIProviderError:
            raise
        except Exception as exc:
            raise AIProviderError(
                f"Unexpected error: {exc}",
                original_error=exc,
            )

    def _extract_text(self, data: dict[str, Any]) -> str:
        """Extract text from Anthropic API response."""
        # Anthropic format: {"content": [{"type": "text", "text": "..."}]}
        content = data.get("content", [])
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text", "")
                    if isinstance(text, str):
                        parts.append(text)
            return "".join(parts).strip()

        # Fallback: try to get text directly
        if isinstance(content, str):
            return content.strip()

        return ""
