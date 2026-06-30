"""Unit tests for the new ``linuxdo.ai`` abstraction layer.

These tests stand independently of any provider SDK. They exercise:

- ``AIService.request_text`` / ``request_json`` / ``generate_text`` /
  ``generate_json`` with a fake backend.
- Fallback-model behaviour when the primary model raises an
  ``AIProviderError``.
- The JSON-extraction parser (plain JSON, fenced ```json blocks,
  mixed-text payloads).
- ``build_ai_service_from_config`` dispatch on ``ai_backend``, including
  the legacy ``google_api_key`` / ``google_ai_endpoint`` aliases and
  configuration errors.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Sequence
from unittest.mock import MagicMock, patch

import pytest

from linuxdo.ai import AIService, build_ai_service_from_config
from linuxdo.ai.base import AIBackend
from linuxdo.ai.errors import (
    AIConfigurationError,
    AIProviderError,
    AIRateLimitError,
    AIResponseError,
)
from linuxdo.ai.types import AIMessage, AIOptions, AIResult


# --- Test doubles -------------------------------------------------------


class _RecordingBackend(AIBackend):
    """Backend that records every ``generate`` call and returns canned text."""

    name = "recording_backend"
    default_model_name = "primary-model"

    def __init__(self, text: str = "ok"):
        self._text = text
        self.calls: list[tuple[Sequence[AIMessage], AIOptions]] = []

    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        self.calls.append((tuple(messages), options))
        return AIResult(
            text=self._text,
            provider=self.name,
            model=options.model_name or self.default_model_name,
            raw=None,
        )


class _FailingBackend(AIBackend):
    """Backend that raises ``AIProviderError`` for all but the last call."""

    name = "failing_backend"
    default_model_name = "primary-model"

    def __init__(self, *, fail_until_call: int, final_text: str = "ok"):
        self._fail_until_call = fail_until_call
        self._final_text = final_text
        self.calls: list[AIOptions] = []

    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        self.calls.append(options)
        if len(self.calls) <= self._fail_until_call:
            raise AIRateLimitError(f"call #{len(self.calls)} hit rate limit")
        return AIResult(
            text=self._final_text,
            provider=self.name,
            model=options.model_name or self.default_model_name,
        )


# --- AIService.request_text / request_json -----------------------------


class TestAIServiceTextRequests:
    def test_request_text_passes_messages_and_options(self):
        backend = _RecordingBackend(text="hello")
        service = AIService(backend=backend)
        result = service.request_text(
            system_prompt="sys",
            user_prompt="user",
            temperature=0.42,
            max_tokens=128,
            timeout_seconds=12.0,
        )
        assert result.text == "hello"
        assert result.provider == "recording_backend"
        assert len(backend.calls) == 1
        messages, options = backend.calls[0]
        assert [m.role for m in messages] == ["system", "user"]
        assert [m.content for m in messages] == ["sys", "user"]
        assert options.temperature == 0.42
        assert options.max_tokens == 128
        assert options.timeout_seconds == 12.0
        assert options.response_format == "text"

    def test_generate_text_strips_whitespace(self):
        backend = _RecordingBackend(text="  hello world  ")
        service = AIService(backend=backend)
        assert service.generate_text(system_prompt="s", user_prompt="u") == "hello world"


class TestAIServiceJsonRequests:
    def test_generate_json_parses_plain_object(self):
        backend = _RecordingBackend(text='{"reason": "ok", "ok": true}')
        service = AIService(backend=backend)
        data = service.generate_json(system_prompt="s", user_prompt="u")
        assert data == {"reason": "ok", "ok": True}

    def test_generate_json_extracts_from_fenced_block(self):
        text = "Sure!\n```json\n{\"x\": 1}\n```\nthanks"
        backend = _RecordingBackend(text=text)
        service = AIService(backend=backend)
        assert service.generate_json(system_prompt="s", user_prompt="u") == {"x": 1}

    def test_generate_json_extracts_balanced_block_from_mixed_text(self):
        text = "Here you go: {\"a\": [1, 2, {\"b\": 3}]} (rationale follows...)"
        backend = _RecordingBackend(text=text)
        service = AIService(backend=backend)
        assert service.generate_json(system_prompt="s", user_prompt="u") == {
            "a": [1, 2, {"b": 3}]
        }

    def test_generate_json_raises_response_error_on_unparseable(self):
        backend = _RecordingBackend(text="this is not json at all")
        service = AIService(backend=backend)
        with pytest.raises(AIResponseError, match="did not return valid JSON"):
            service.generate_json(system_prompt="s", user_prompt="u")


# --- Fallback model behaviour ------------------------------------------


class TestAIServiceFallback:
    def test_fallback_kicks_in_after_primary_fails(self):
        backend = _FailingBackend(fail_until_call=1, final_text="recovered")
        service = AIService(backend=backend, fallback_models=("fallback-1",))
        text = service.generate_text(system_prompt="s", user_prompt="u")
        assert text == "recovered"
        # Two calls: primary then fallback-1
        assert [opts.model_name for opts in backend.calls] == [
            "primary-model",
            "fallback-1",
        ]

    def test_fallback_skips_duplicates(self):
        backend = _FailingBackend(fail_until_call=1)
        service = AIService(
            backend=backend,
            fallback_models=("primary-model", "fallback-1"),  # primary listed twice
        )
        service.generate_text(system_prompt="s", user_prompt="u")
        # Only "primary-model" then "fallback-1" — duplicate primary is dropped.
        assert [opts.model_name for opts in backend.calls] == [
            "primary-model",
            "fallback-1",
        ]

    def test_last_provider_error_raised_when_all_fallbacks_fail(self):
        backend = _FailingBackend(fail_until_call=99)
        service = AIService(backend=backend, fallback_models=("fallback-1",))
        with pytest.raises(AIRateLimitError, match="call #2"):
            service.generate_text(system_prompt="s", user_prompt="u")
        assert [opts.model_name for opts in backend.calls] == [
            "primary-model",
            "fallback-1",
        ]


# --- Factory dispatch --------------------------------------------------


@contextmanager
def _patched_factory_cfg(**overrides: object) -> Iterator[MagicMock]:
    defaults = {
        "ai_backend": "openai_compatible",
        "ai_api_key": "test_key",
        "google_api_key": None,
        "ai_base_url": "https://example.test/v1",
        "google_ai_endpoint": None,
        "ai_model_name": "model-x",
        "ai_response_mime": None,
        "ai_model_fallbacks": (),
    }
    defaults.update(overrides)
    with patch("linuxdo.ai.factory.cfg") as mock_cfg:
        for key, value in defaults.items():
            setattr(mock_cfg, key, value)
        yield mock_cfg


class TestFactoryDispatch:
    def test_openai_compatible_path_constructs_backend(self):
        fake_backend = MagicMock(name="OpenAICompatibleBackend")
        with _patched_factory_cfg():
            with patch(
                "linuxdo.ai.factory.OpenAICompatibleBackend", return_value=fake_backend
            ) as constructor:
                service = build_ai_service_from_config()
        assert isinstance(service, AIService)
        constructor.assert_called_once_with(
            api_key="test_key",
            base_url="https://example.test/v1",
            model_name="model-x",
        )

    def test_anthropic_compatible_path_constructs_backend(self):
        fake_backend = MagicMock(name="AnthropicCompatibleBackend")
        with _patched_factory_cfg(ai_backend="anthropic_compatible"):
            with patch(
                "linuxdo.ai.factory.AnthropicCompatibleBackend", return_value=fake_backend
            ) as constructor:
                service = build_ai_service_from_config()
        assert isinstance(service, AIService)
        constructor.assert_called_once_with(
            api_key="test_key",
            base_url="https://example.test/v1",
            model_name="model-x",
        )

    def test_gemini_native_path_passes_response_mime(self):
        fake_backend = MagicMock(name="GeminiNativeBackend")
        with _patched_factory_cfg(
            ai_backend="gemini_native", ai_response_mime="application/json"
        ):
            with patch(
                "linuxdo.ai.factory.GeminiNativeBackend", return_value=fake_backend
            ) as constructor:
                build_ai_service_from_config()
        constructor.assert_called_once_with(
            api_key="test_key",
            base_url="https://example.test/v1",
            model_name="model-x",
            response_mime="application/json",
        )

    def test_legacy_google_api_key_alias_is_used_when_ai_api_key_missing(self):
        fake_backend = MagicMock()
        with _patched_factory_cfg(ai_api_key=None, google_api_key="legacy-key"):
            with patch(
                "linuxdo.ai.factory.OpenAICompatibleBackend", return_value=fake_backend
            ) as constructor:
                build_ai_service_from_config()
        kwargs = constructor.call_args.kwargs
        assert kwargs["api_key"] == "legacy-key"

    def test_legacy_google_endpoint_alias_is_used_when_base_url_missing(self):
        fake_backend = MagicMock()
        with _patched_factory_cfg(
            ai_base_url=None, google_ai_endpoint="https://legacy.test"
        ):
            with patch(
                "linuxdo.ai.factory.OpenAICompatibleBackend", return_value=fake_backend
            ) as constructor:
                build_ai_service_from_config()
        kwargs = constructor.call_args.kwargs
        assert kwargs["base_url"] == "https://legacy.test"

    def test_missing_api_key_raises_configuration_error(self):
        with _patched_factory_cfg(ai_api_key=None, google_api_key=None):
            with pytest.raises(AIConfigurationError, match="AI API key not configured"):
                build_ai_service_from_config()

    def test_missing_model_name_raises_configuration_error(self):
        with _patched_factory_cfg(ai_model_name=None):
            with pytest.raises(AIConfigurationError, match="model name not configured"):
                build_ai_service_from_config()

    def test_unsupported_backend_raises_configuration_error(self):
        with _patched_factory_cfg(ai_backend="grok"):
            with pytest.raises(AIConfigurationError, match="Unsupported AI_BACKEND"):
                build_ai_service_from_config()

    def test_fallback_models_propagated_to_service(self):
        fake_backend = MagicMock()
        with _patched_factory_cfg(ai_model_fallbacks=("alt-1", "alt-2")):
            with patch(
                "linuxdo.ai.factory.OpenAICompatibleBackend", return_value=fake_backend
            ):
                service = build_ai_service_from_config()
        assert isinstance(service, AIService)
        assert service.fallback_models == ("alt-1", "alt-2")


# --- Backend error mapping (smoke) -------------------------------------


class TestBackendErrorMapping:
    """Spot-check that backend ``_map_error`` translates SDK errors to our taxonomy."""

    def test_openai_backend_maps_rate_limit_error(self):
        from linuxdo.ai.backends.openai_compatible import OpenAICompatibleBackend

        with patch("openai.OpenAI") as fake_openai:
            fake_openai.return_value = MagicMock()
            backend = OpenAICompatibleBackend(
                api_key="key", base_url=None, model_name="model"
            )
        # Manually attach a rate-limit-like exception class onto the openai module proxy
        rate_limit_cls = type("RateLimitError", (Exception,), {})
        backend._openai_module.RateLimitError = rate_limit_cls  # type: ignore[attr-defined]
        mapped = backend._map_error(rate_limit_cls("quota exceeded"))
        assert isinstance(mapped, AIRateLimitError)

    def test_openai_backend_falls_back_to_provider_error_for_unknown_exception(self):
        from linuxdo.ai.backends.openai_compatible import OpenAICompatibleBackend

        with patch("openai.OpenAI") as fake_openai:
            fake_openai.return_value = MagicMock()
            backend = OpenAICompatibleBackend(
                api_key="key", base_url=None, model_name="model"
            )
        mapped = backend._map_error(RuntimeError("boom"))
        assert isinstance(mapped, AIProviderError)
        assert "boom" in str(mapped)
