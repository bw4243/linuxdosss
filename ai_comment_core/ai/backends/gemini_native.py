from __future__ import annotations

from typing import Any, Sequence

from ..base import AIBackend
from ..errors import (
    AIConfigurationError,
    AIConnectionError,
    AIContentFilteredError,
    AIProviderError,
    AIRateLimitError,
    AIResponseError,
    AITimeoutError,
)
from ..types import AIMessage, AIOptions, AIResult


class GeminiNativeBackend(AIBackend):
    name = "gemini_native"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str | None,
        model_name: str,
        response_mime: str | None = None,
    ):
        if not api_key:
            raise AIConfigurationError("AI API key not configured for gemini_native backend")

        try:
            import google.generativeai as genai  # type: ignore
            from google.api_core import exceptions as google_exceptions  # type: ignore
            from google.generativeai.types import HarmBlockThreshold, HarmCategory  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on optional dependency
            raise AIConfigurationError(
                "Missing optional dependency 'google-generativeai'."
            ) from exc

        self._genai = genai
        self._google_exceptions = google_exceptions
        self.default_model_name = model_name
        self.response_mime = response_mime
        self.safety_settings = {
            HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        }

        genai.configure(api_key=api_key)
        if base_url:
            genai.configure(api_endpoint=base_url)

    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        model_name = options.model_name or self.default_model_name
        generation_config: dict[str, Any] = {
            "temperature": options.temperature,
        }
        if options.max_tokens is not None:
            generation_config["max_output_tokens"] = options.max_tokens
        if options.response_format == "json" and self.response_mime:
            generation_config["response_mime_type"] = self.response_mime

        prompt = self._render_messages(messages)
        model = self._genai.GenerativeModel(
            model_name=model_name,
            safety_settings=self.safety_settings,
        )
        try:
            response = model.generate_content(
                prompt,
                generation_config=generation_config,
            )
            text = getattr(response, "text", "") or ""
            if text:
                return AIResult(
                    text=text.strip(),
                    provider=self.name,
                    model=model_name,
                    raw=response,
                    prompt_tokens=_usage_int(response, "prompt_token_count"),
                    completion_tokens=_usage_int(response, "candidates_token_count"),
                    total_tokens=_usage_int(response, "total_token_count"),
                )

            feedback = getattr(response, "prompt_feedback", None)
            block_reason = getattr(feedback, "block_reason", None) if feedback else None
            if block_reason:
                raise AIContentFilteredError(
                    f"Gemini filtered the response: {block_reason}"
                )
            raise AIResponseError("Gemini backend returned empty content")
        except Exception as exc:
            raise self._map_error(exc)

    def _render_messages(self, messages: Sequence[AIMessage]) -> str:
        sections: list[str] = []
        for message in messages:
            if not message.content.strip():
                continue
            if message.role == "system":
                sections.append(f"[System]\n{message.content.strip()}")
            elif message.role == "assistant":
                sections.append(f"[Assistant]\n{message.content.strip()}")
            else:
                sections.append(f"[User]\n{message.content.strip()}")
        return "\n\n".join(sections).strip()

    def _map_error(self, exc: Exception) -> AIProviderError:
        google_exceptions = self._google_exceptions
        if isinstance(exc, AIProviderError):
            return exc
        if isinstance(exc, google_exceptions.ResourceExhausted):
            return AIRateLimitError(str(exc), original_error=exc)
        if isinstance(exc, google_exceptions.DeadlineExceeded):
            return AITimeoutError(str(exc), original_error=exc)
        if isinstance(exc, (google_exceptions.ServiceUnavailable, ConnectionError)):
            return AIConnectionError(str(exc), original_error=exc)
        if isinstance(exc, google_exceptions.InvalidArgument):
            return AIResponseError(str(exc), original_error=exc)
        return AIProviderError(str(exc), original_error=exc)


def _usage_int(response: Any, field: str) -> int | None:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return None
    value = getattr(usage, field, None)
    if value is None and isinstance(usage, dict):
        value = usage.get(field)
    try:
        return None if value is None else int(value)
    except (TypeError, ValueError):
        return None
