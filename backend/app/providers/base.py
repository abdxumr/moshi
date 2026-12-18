"""Abstract interface implemented by local model providers."""

from abc import ABC, abstractmethod
from typing import Any


class ProviderError(Exception):
    """Raised when a provider returns data that cannot be used safely."""


class ModelProvider(ABC):
    @abstractmethod
    def list_models(self) -> list[str]:
        """Return installed model names."""

    @abstractmethod
    def health(self) -> bool:
        """Return whether the provider endpoint is reachable."""

    @abstractmethod
    def chat_json(
        self,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any],
        options: dict[str, Any],
    ) -> dict[str, Any]:
        """Request a schema-constrained JSON response."""
