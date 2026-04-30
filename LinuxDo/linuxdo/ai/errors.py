from __future__ import annotations


class AIError(Exception):
    """Base exception for provider-agnostic AI integration errors."""

    def __init__(self, message: str, *, original_error: Exception | None = None):
        super().__init__(message)
        self.original_error = original_error


class AIConfigurationError(AIError):
    """Raised when AI backend configuration is missing or invalid."""


class AIProviderError(AIError):
    """Base exception for provider runtime failures."""


class AIRateLimitError(AIProviderError):
    """Raised when provider rate-limit / quota is exceeded."""


class AITimeoutError(AIProviderError):
    """Raised when provider request times out."""


class AIConnectionError(AIProviderError):
    """Raised when provider request cannot reach remote service."""


class AIResponseError(AIProviderError):
    """Raised when provider returns malformed or unusable output."""


class AIContentFilteredError(AIResponseError):
    """Raised when provider filters the response for safety/content reasons."""
