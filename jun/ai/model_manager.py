"""Model discovery and selection without loading multiple models at once."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Iterator

from jun.ai.providers.base import AIProvider, ModelMessage
from jun.ai.providers.ollama import OllamaProvider
from jun.core.config import AppConfig


class ModelNotFoundError(LookupError):
    """Raised when a requested model is not installed on the provider."""


class ModelManager:
    """Own the active model name and delegate inference to one provider.

    Ollama loads a model for a request and manages its own memory/unloading;
    this class never keeps several model inference sessions open.
    """

    def __init__(self, provider: AIProvider, model: str | None = None) -> None:
        if not isinstance(provider.model, str) or not provider.model.strip():
            raise ValueError("provider must declare a model")
        self.provider = provider
        selected = provider.model if model is None else model
        if not isinstance(selected, str) or not selected.strip():
            raise ValueError("model must be a non-empty string")
        self._model = selected.strip()
        self.provider.model = self._model

    @property
    def model(self) -> str:
        return self._model

    def list_models(self) -> list[str]:
        return self.provider.list_models()

    def select_model(self, model: str, *, require_available: bool = False) -> str:
        """Select a model, optionally requiring it in the provider's inventory."""

        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        selected = model.strip()
        if require_available and selected not in self.list_models():
            raise ModelNotFoundError(f"model is not installed: {selected}")
        self._model = selected
        self.provider.model = selected
        return selected

    def switch_model(self, model: str, *, require_available: bool = False) -> str:
        """Alias for :meth:`select_model` for UI callers."""

        return self.select_model(model, require_available=require_available)

    def chat(
        self, messages: Sequence[ModelMessage | Mapping[str, str]], *, stream: bool = False
    ) -> Iterator[str]:
        """Send messages using the currently selected model."""

        self.provider.model = self._model
        return self.provider.chat(messages, stream=stream)


def manager_from_config(config: AppConfig) -> ModelManager:
    """Create the default Ollama-backed manager from validated settings."""

    provider = OllamaProvider(
        config.ollama_host,
        config.model,
        timeout=config.request_timeout,
    )
    return ModelManager(provider, config.model)
