"""Provider-independent message and streaming interfaces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class ModelMessage:
    """A validated chat message exchanged with a local model."""

    role: str
    content: str

    def __post_init__(self) -> None:
        if self.role not in {"system", "user", "assistant", "tool"}:
            raise ValueError(f"unsupported message role: {self.role!r}")
        if not isinstance(self.content, str):
            raise TypeError("message content must be text")

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}

    @classmethod
    def from_mapping(cls, value: Mapping[str, str]) -> "ModelMessage":
        try:
            return cls(role=value["role"], content=value["content"])
        except KeyError as exc:
            raise ValueError("messages require role and content") from exc


class ProviderError(RuntimeError):
    """Raised when a model provider cannot complete a request."""


class AIProvider(Protocol):
    """Common interface implemented by local model providers."""

    model: str

    def chat(
        self, messages: Sequence[ModelMessage | Mapping[str, str]], *, stream: bool = False
    ) -> Iterator[str]:
        """Return an iterator of response text chunks."""

    def list_models(self) -> list[str]:
        """Return model names available from the provider."""
