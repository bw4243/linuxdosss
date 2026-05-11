from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import replace
from typing import Any, Sequence

from .base import AIBackend
from .errors import AIProviderError, AIResponseError
from .types import AIMessage, AIOptions, AIResult

try:
    from ..structured_logging import get_logger

    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class AIService:
    """High-level AI facade used by business modules."""

    def __init__(self, backend: AIBackend, fallback_models: Sequence[str] = ()):
        self.backend = backend
        self.fallback_models = tuple(
            model.strip()
            for model in fallback_models
            if isinstance(model, str) and model.strip()
        )

    def request(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        timeout_seconds: float = 30.0,
        response_format: str = "text",
    ) -> AIResult:
        messages = (
            AIMessage(role="system", content=system_prompt),
            AIMessage(role="user", content=user_prompt),
        )
        options = AIOptions(
            temperature=temperature,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
            response_format=response_format,  # type: ignore[arg-type]
        )
        started = time.monotonic()
        result = self._request_with_fallback(messages, options)
        if result.latency_ms is None:
            return replace(result, latency_ms=int((time.monotonic() - started) * 1000))
        return result

    def request_text(self, **kwargs: Any) -> AIResult:
        return self.request(response_format="text", **kwargs)

    def request_json(self, **kwargs: Any) -> tuple[Any, AIResult]:
        result = self.request(response_format="json", **kwargs)
        return self._parse_json(result.text), result

    def generate_text(self, **kwargs: Any) -> str:
        return self.request_text(**kwargs).text.strip()

    def generate_json(self, **kwargs: Any) -> Any:
        data, _ = self.request_json(**kwargs)
        return data

    def _request_with_fallback(
        self,
        messages: Sequence[AIMessage],
        options: AIOptions,
    ) -> AIResult:
        primary_model = options.model_name or self.backend.default_model_name
        model_candidates = [primary_model]
        for fallback in self.fallback_models:
            if fallback not in model_candidates:
                model_candidates.append(fallback)

        last_error: AIProviderError | None = None
        for index, model_name in enumerate(model_candidates):
            try:
                return self.backend.generate(messages, replace(options, model_name=model_name))
            except AIProviderError as exc:
                last_error = exc
                is_last = index == len(model_candidates) - 1
                if is_last:
                    raise
                log.warning(
                    "AI backend call failed, trying fallback model",
                    backend=self.backend.name,
                    failed_model=model_name,
                    fallback_model=model_candidates[index + 1],
                    error=str(exc),
                )

        if last_error is not None:
            raise last_error
        raise AIResponseError("AI request failed before producing a provider response")

    def _parse_json(self, text: str) -> Any:
        candidates = self._collect_json_candidates(text)
        last_error: Exception | None = None
        for candidate in candidates:
            try:
                return json.loads(candidate)
            except Exception as exc:  # pragma: no cover - best effort parser loop
                last_error = exc
                continue

        preview = text[:200] + ("..." if len(text) > 200 else "")
        raise AIResponseError(
            f"AI model did not return valid JSON. Preview: {preview}",
            original_error=last_error,
        )

    def _collect_json_candidates(self, text: str) -> list[str]:
        stripped = text.strip()
        candidates: list[str] = []

        def add(candidate: str) -> None:
            candidate = candidate.strip()
            if candidate and candidate not in candidates:
                candidates.append(candidate)

        add(stripped)

        for block in re.findall(r"```(?:json)?\s*(.*?)```", stripped, flags=re.IGNORECASE | re.DOTALL):
            add(block)

        block = self._extract_balanced_json(stripped)
        if block:
            add(block)

        return candidates

    def _extract_balanced_json(self, text: str) -> str | None:
        openings = {"{": "}", "[": "]"}
        for start_index, char in enumerate(text):
            if char not in openings:
                continue
            closing_char = openings[char]
            depth = 0
            in_string = False
            escape = False
            for end_index in range(start_index, len(text)):
                current = text[end_index]
                if in_string:
                    if escape:
                        escape = False
                    elif current == "\\":
                        escape = True
                    elif current == '"':
                        in_string = False
                    continue

                if current == '"':
                    in_string = True
                    continue
                if current == char:
                    depth += 1
                    continue
                if current == closing_char:
                    depth -= 1
                    if depth == 0:
                        return text[start_index:end_index + 1]
            break
        return None
