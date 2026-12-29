"""Ollama REST API provider using only Python's standard library."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from jun.ai.providers.base import ModelMessage, ProviderError

Opener = Callable[..., Any]


class OllamaProvider:
    """Chat with an Ollama server over its local HTTP API.

    ``opener`` is injectable for tests and alternative HTTP transports. It must
    accept a ``Request`` and a ``timeout`` keyword, like ``urlopen``.
    """

    def __init__(
        self,
        host: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5:1.5b",
        *,
        timeout: float = 120.0,
        opener: Opener | None = None,
    ) -> None:
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty URL")
        parsed = urlparse(host)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("host must be an absolute http(s) URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("host must not contain embedded credentials")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self.host = host.strip().rstrip("/")
        self.model = model.strip()
        self.timeout = float(timeout)
        self._opener = opener or urlopen

    def _request(self, path: str, payload: Mapping[str, Any] | None = None) -> Request:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        return Request(f"{self.host}{path}", data=data, headers=headers)

    def _open(self, request: Request) -> Any:
        try:
            return self._opener(request, timeout=self.timeout)
        except HTTPError as exc:
            raise ProviderError(f"Ollama returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ProviderError(f"could not connect to Ollama at {self.host}: {exc.reason if isinstance(exc, URLError) else exc}") from exc

    @staticmethod
    def _messages(messages: Sequence[ModelMessage | Mapping[str, str]]) -> list[dict[str, str]]:
        if not messages:
            raise ValueError("at least one message is required")
        normalized: list[dict[str, str]] = []
        for message in messages:
            if isinstance(message, ModelMessage):
                normalized.append(message.to_dict())
            elif isinstance(message, Mapping):
                normalized.append(ModelMessage.from_mapping(message).to_dict())
            else:
                raise TypeError("messages must be ModelMessage objects or mappings")
        return normalized

    @staticmethod
    def _content(payload: Mapping[str, Any]) -> str:
        message = payload.get("message")
        if not isinstance(message, Mapping) or not isinstance(message.get("content"), str):
            raise ProviderError("Ollama response did not contain message content")
        return message["content"]

    def chat(
        self, messages: Sequence[ModelMessage | Mapping[str, str]], *, stream: bool = False
    ) -> Iterator[str]:
        """Return response text chunks from Ollama's ``/api/chat`` endpoint."""

        request = self._request(
            "/api/chat",
            {"model": self.model, "messages": self._messages(messages), "stream": bool(stream)},
        )
        if stream:
            return self._stream(request)
        return iter(self._single(request))

    def _single(self, request: Request) -> list[str]:
        try:
            with self._open(request) as response:
                raw = response.read()
        except ProviderError:
            raise
        except (OSError, ValueError) as exc:
            raise ProviderError(f"could not read Ollama response: {exc}") from exc
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Ollama returned invalid JSON") from exc
        if not isinstance(payload, Mapping):
            raise ProviderError("Ollama returned an unexpected response")
        if payload.get("error"):
            raise ProviderError(f"Ollama error: {payload['error']}")
        return [self._content(payload)]

    def _stream(self, request: Request) -> Iterator[str]:
        try:
            with self._open(request) as response:
                while True:
                    raw_line = response.readline()
                    if not raw_line:
                        break
                    if not raw_line.strip():
                        continue
                    try:
                        payload = json.loads(raw_line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise ProviderError("Ollama returned invalid streaming JSON") from exc
                    if not isinstance(payload, Mapping):
                        raise ProviderError("Ollama returned an unexpected streaming response")
                    if payload.get("error"):
                        raise ProviderError(f"Ollama error: {payload['error']}")
                    content = self._content(payload)
                    if content:
                        yield content
        except ProviderError:
            raise
        except (OSError, ValueError) as exc:
            raise ProviderError(f"could not read Ollama stream: {exc}") from exc

    def list_models(self) -> list[str]:
        """Return names from Ollama's ``/api/tags`` endpoint."""

        try:
            with self._open(self._request("/api/tags")) as response:
                raw = response.read()
        except ProviderError:
            raise
        except (OSError, ValueError) as exc:
            raise ProviderError(f"could not list Ollama models: {exc}") from exc
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Ollama returned invalid model-list JSON") from exc
        if not isinstance(payload, Mapping) or not isinstance(payload.get("models"), list):
            raise ProviderError("Ollama model list was missing")
        names: list[str] = []
        for item in payload["models"]:
            if isinstance(item, Mapping) and isinstance(item.get("name"), str):
                names.append(item["name"])
        return names

    def is_available(self) -> bool:
        """Return whether the configured Ollama server responds successfully."""

        try:
            self.list_models()
        except ProviderError:
            return False
        return True
