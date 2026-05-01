from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from .types import AIMessage, AIOptions, AIResult


class AIBackend(ABC):
    """Provider-specific backend contract."""

    name: str
    default_model_name: str

    @abstractmethod
    def generate(self, messages: Sequence[AIMessage], options: AIOptions) -> AIResult:
        """Generate a completion and return provider-agnostic result."""
