"""Assistant orchestration for real local-model conversations."""

from __future__ import annotations

import copy
from collections.abc import Iterator

from jun.ai.model_manager import ModelManager, manager_from_config
from jun.ai.providers.base import AIProvider, ProviderError
from jun.core.config import AppConfig
from jun.core.conversation import ConversationManager


class AssistantError(RuntimeError):
    """Raised when an assistant request cannot produce a valid response."""


class Assistant:
    """Coordinate a model manager and a multi-turn conversation."""

    def __init__(
        self,
        provider: AIProvider | ModelManager,
        conversation: ConversationManager | None = None,
    ) -> None:
        self.model_manager = provider if isinstance(provider, ModelManager) else ModelManager(provider)
        self.conversation = conversation if conversation is not None else ConversationManager()

    @classmethod
    def from_config(cls, config: AppConfig) -> "Assistant":
        return cls(
            manager_from_config(config),
            ConversationManager(max_messages=config.max_history_messages),
        )

    @property
    def model(self) -> str:
        return self.model_manager.model

    def select_model(self, model: str, *, require_available: bool = False) -> str:
        return self.model_manager.select_model(model, require_available=require_available)

    def list_models(self) -> list[str]:
        return self.model_manager.list_models()

    def chat(self, user_text: str, *, stream: bool = False) -> Iterator[str]:
        """Return response chunks and record a turn after successful completion.

        A private copy of the conversation is used for the request. If the
        provider fails or returns no text, the visible conversation is unchanged.
        """

        if not isinstance(user_text, str) or not user_text.strip():
            raise ValueError("user_text must be non-empty text")
        pending = copy.deepcopy(self.conversation)
        pending.add_user(user_text)
        try:
            chunks = self.model_manager.chat(pending.messages_for_model(), stream=stream)
        except ProviderError as exc:
            raise AssistantError(str(exc)) from exc

        def generate() -> Iterator[str]:
            collected: list[str] = []
            try:
                for chunk in chunks:
                    if not isinstance(chunk, str):
                        raise AssistantError("model returned a non-text chunk")
                    collected.append(chunk)
                    yield chunk
                response = "".join(collected)
                if not response.strip():
                    raise AssistantError("model returned an empty response")
                self.conversation.add_exchange(user_text, response)
            except ProviderError as exc:
                raise AssistantError(str(exc)) from exc

        return generate()

    def respond(self, user_text: str) -> str:
        """Return one complete response without streaming."""

        return "".join(self.chat(user_text, stream=False))

    def stream_response(self, user_text: str) -> Iterator[str]:
        """Return a streaming response iterator."""

        return self.chat(user_text, stream=True)

    def reset(self) -> None:
        self.conversation.clear()
