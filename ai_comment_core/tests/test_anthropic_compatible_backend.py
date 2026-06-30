from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai_comment_core.ai.backends.anthropic_compatible import AnthropicCompatibleBackend
from ai_comment_core.ai.errors import AIConfigurationError, AIRateLimitError
from ai_comment_core.ai.factory import build_ai_service_from_settings
from ai_comment_core.ai.types import AIMessage, AIOptions


class _Response:
    def __init__(self, status_code: int, payload: dict, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self) -> dict:
        return self._payload


def test_anthropic_backend_posts_messages_payload(monkeypatch) -> None:
    calls: list[dict] = []

    def fake_post(url, *, headers, json, timeout):
        calls.append(
            {
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
            }
        )
        return _Response(
            200,
            {
                "content": [{"type": "text", "text": " hello "}],
                "usage": {"input_tokens": 7, "output_tokens": 3},
            },
        )

    monkeypatch.setattr(
        "ai_comment_core.ai.backends.anthropic_compatible.requests.post",
        fake_post,
    )
    backend = AnthropicCompatibleBackend(
        api_key="sk-ant-test",
        base_url="https://api.example.test/v1/",
        model_name="claude-test",
    )

    result = backend.generate(
        [
            AIMessage(role="system", content="system rules"),
            AIMessage(role="user", content="question"),
        ],
        AIOptions(max_tokens=256, timeout_seconds=12.5),
    )

    assert result.text == "hello"
    assert result.provider == "anthropic_compatible"
    assert result.model == "claude-test"
    assert result.prompt_tokens == 7
    assert result.completion_tokens == 3
    assert result.total_tokens == 10
    assert calls == [
        {
            "url": "https://api.example.test/v1/messages",
            "headers": {
                "Authorization": "Bearer sk-ant-test",
                "content-type": "application/json",
                "anthropic-version": "2023-06-01",
                "Accept-Encoding": "identity",
            },
            "json": {
                "model": "claude-test",
                "messages": [{"role": "user", "content": "question"}],
                "max_tokens": 256,
                "thinking": {"type": "disabled"},
                "system": "system rules",
            },
            "timeout": 12.5,
        }
    ]


def test_anthropic_backend_raises_rate_limit(monkeypatch) -> None:
    monkeypatch.setattr(
        "ai_comment_core.ai.backends.anthropic_compatible.requests.post",
        lambda *_args, **_kwargs: _Response(429, {}, text="rate limited"),
    )
    backend = AnthropicCompatibleBackend(
        api_key="sk-ant-test",
        base_url="https://api.example.test/v1",
        model_name="claude-test",
    )

    with pytest.raises(AIRateLimitError):
        backend.generate(
            [AIMessage(role="user", content="question")],
            AIOptions(),
        )


def test_anthropic_backend_requires_base_url() -> None:
    with pytest.raises(AIConfigurationError):
        AnthropicCompatibleBackend(
            api_key="sk-ant-test",
            base_url="",
            model_name="claude-test",
        )


def test_factory_builds_anthropic_compatible_backend_from_settings() -> None:
    settings = SimpleNamespace(
        ai_reply=SimpleNamespace(
            ai_backend="anthropic_compatible",
            ai_api_key="sk-ant-test",
            google_api_key="",
            ai_base_url="https://api.example.test/v1",
            google_ai_endpoint="",
            ai_model_name="claude-test",
            ai_model_fallbacks=("claude-fallback",),
        )
    )

    service = build_ai_service_from_settings(settings)

    assert service.backend.name == "anthropic_compatible"
    assert service.backend.default_model_name == "claude-test"
    assert service.fallback_models == ("claude-fallback",)
