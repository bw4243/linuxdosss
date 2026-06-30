from __future__ import annotations

from .errors import AIConfigurationError
from .service import AIService
from .backends.anthropic_compatible import AnthropicCompatibleBackend
from .backends.gemini_native import GeminiNativeBackend
from .backends.openai_compatible import OpenAICompatibleBackend
from ..config import cfg


def build_ai_service_from_config() -> AIService:
    """Build AI service from global config with backward-compatible aliases."""
    backend_name = (getattr(cfg, "ai_backend", None) or "gemini_native").strip().lower()
    ai_api_key = getattr(cfg, "ai_api_key", None) or getattr(cfg, "google_api_key", None)
    ai_base_url = getattr(cfg, "ai_base_url", None) or getattr(cfg, "google_ai_endpoint", None)
    ai_model_name = getattr(cfg, "ai_model_name", None)

    if not ai_api_key:
        raise AIConfigurationError("AI API key not configured")
    if not ai_model_name:
        raise AIConfigurationError("AI model name not configured")

    if backend_name == "openai_compatible":
        backend = OpenAICompatibleBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
        )
    elif backend_name == "anthropic_compatible":
        backend = AnthropicCompatibleBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
        )
    elif backend_name == "gemini_native":
        backend = GeminiNativeBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
            response_mime=getattr(cfg, "ai_response_mime", None),
        )
    else:
        raise AIConfigurationError(f"Unsupported AI_BACKEND: {backend_name}")

    fallback_models = getattr(cfg, "ai_model_fallbacks", ()) or ()
    return AIService(backend=backend, fallback_models=fallback_models)


def build_ai_service_from_settings(settings) -> AIService:
    """Build AI service from an ``AppSettings`` snapshot.

    Web Admin hot settings are applied to ``AppSettings`` by
    ``web_admin.services.runtime_settings``; using this builder avoids
    falling back to the process-global env-backed ``cfg`` after a runtime
    settings update.
    """
    ai = settings.ai_reply
    backend_name = (getattr(ai, "ai_backend", None) or "gemini_native").strip().lower()
    ai_api_key = getattr(ai, "ai_api_key", None) or getattr(ai, "google_api_key", None)
    ai_base_url = getattr(ai, "ai_base_url", None) or getattr(ai, "google_ai_endpoint", None)
    ai_model_name = getattr(ai, "ai_model_name", None)

    if not ai_api_key:
        raise AIConfigurationError("AI API key not configured")
    if not ai_model_name:
        raise AIConfigurationError("AI model name not configured")

    if backend_name == "openai_compatible":
        backend = OpenAICompatibleBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
        )
    elif backend_name == "anthropic_compatible":
        backend = AnthropicCompatibleBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
        )
    elif backend_name == "gemini_native":
        backend = GeminiNativeBackend(
            api_key=ai_api_key,
            base_url=ai_base_url,
            model_name=ai_model_name,
            response_mime=getattr(ai, "ai_response_mime", None),
        )
    else:
        raise AIConfigurationError(f"Unsupported AI_BACKEND: {backend_name}")

    fallback_models = getattr(ai, "ai_model_fallbacks", ()) or ()
    return AIService(backend=backend, fallback_models=fallback_models)
