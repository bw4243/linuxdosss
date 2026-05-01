from __future__ import annotations

from typing import Any, Sequence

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


class OpenAICompatibleBackend(AIBackend):
    name = "openai_compatible"

    def __init__(self, *, api_key: str, base_url: str | None, model_name: str):
        if not api_key:
            raise AIConfigurationError("AI API key not configured for openai_compatible backend")

        try:
            from openai import OpenAI  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on optional dependency
            raise AIConfigurationError(
                "Missing optional dependency 'openai'. Please install openai>=1.0.0."
            ) from exc

        self._openai_module = __import__("openai")
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.default_model_name = model_name

    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        model_name = options.model_name or self.default_model_name
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in messages
            ],
            "temperature": options.temperature,
            "timeout": options.timeout_seconds,
        }
        if options.max_tokens is not None:
            payload["max_tokens"] = options.max_tokens

        try:
            response = self.client.chat.completions.create(**payload)
            text = self._extract_text(response)
            if not text:
                raise AIResponseError("OpenAI-compatible backend returned empty content")
            return AIResult(
                text=text,
                provider=self.name,
                model=model_name,
                raw=response,
            )
        except Exception as exc:
            raise self._map_error(exc)

    def _extract_text(self, response: Any) -> str:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", "") if message is not None else ""
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    text_part = item.get("text")
                    if isinstance(text_part, str):
                        parts.append(text_part)
                else:
                    text_part = getattr(item, "text", None)
                    if isinstance(text_part, str):
                        parts.append(text_part)
            return "".join(parts).strip()
        return str(content).strip()

    def _map_error(self, exc: Exception) -> AIProviderError:
        openai_module = self._openai_module
        if isinstance(exc, AIProviderError):
            return exc

        rate_limit_error = getattr(openai_module, "RateLimitError", None)
        if rate_limit_error and isinstance(exc, rate_limit_error):
            return AIRateLimitError(str(exc), original_error=exc)

        timeout_error = getattr(openai_module, "APITimeoutError", None)
        if timeout_error and isinstance(exc, timeout_error):
            return AITimeoutError(str(exc), original_error=exc)

        connection_error = getattr(openai_module, "APIConnectionError", None)
        if connection_error and isinstance(exc, connection_error):
            return AIConnectionError(str(exc), original_error=exc)

        status_error = getattr(openai_module, "APIStatusError", None)
        if status_error and isinstance(exc, status_error):
            return AIResponseError(str(exc), original_error=exc)

        return AIProviderError(str(exc), original_error=exc)
