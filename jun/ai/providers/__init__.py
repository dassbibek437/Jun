"""Provider-independent AI interfaces."""

from jun.ai.providers.base import AIProvider, ModelMessage, ProviderError
from jun.ai.providers.ollama import OllamaProvider

__all__ = ["AIProvider", "ModelMessage", "OllamaProvider", "ProviderError"]
