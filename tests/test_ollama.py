from __future__ import annotations

import io
import json
import unittest
from urllib.error import HTTPError, URLError

from jun.ai.providers.base import ModelMessage, ProviderError
from jun.ai.providers.ollama import OllamaProvider


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = io.BytesIO(body)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body.read()

    def readline(self) -> bytes:
        return self._body.readline()


class FakeOpener:
    def __init__(self, response: FakeResponse | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[tuple[object, float]] = []

    def __call__(self, request: object, *, timeout: float) -> FakeResponse:
        self.calls.append((request, timeout))
        if self.error is not None:
            raise self.error
        if self.response is None:
            raise AssertionError("no fake response configured")
        return self.response


def response_json(value: object) -> FakeResponse:
    return FakeResponse(json.dumps(value).encode("utf-8"))


class OllamaTests(unittest.TestCase):
    def test_single_chat_request_and_response(self) -> None:
        opener = FakeOpener(response_json({"message": {"role": "assistant", "content": "Hello JUN"}}))
        provider = OllamaProvider("http://localhost:11434", "test-model", timeout=4, opener=opener)
        chunks = list(provider.chat([ModelMessage("user", "Hello")]))
        self.assertEqual(chunks, ["Hello JUN"])
        request, timeout = opener.calls[0]
        self.assertEqual(timeout, 4.0)
        self.assertTrue(request.full_url.endswith("/api/chat"))
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["messages"], [{"role": "user", "content": "Hello"}])
        self.assertFalse(payload["stream"])

    def test_streaming_chat_yields_ndjson_chunks(self) -> None:
        body = (
            b'{"message":{"role":"assistant","content":"Hello "}}\n'
            b'\n'
            b'{"message":{"role":"assistant","content":"JUN"},"done":true}\n'
        )
        opener = FakeOpener(FakeResponse(body))
        provider = OllamaProvider(opener=opener)
        self.assertEqual(list(provider.chat([{"role": "user", "content": "Hi"}], stream=True)), ["Hello ", "JUN"])
        request, _ = opener.calls[0]
        self.assertTrue(json.loads(request.data)["stream"])

    def test_model_listing_and_availability(self) -> None:
        opener = FakeOpener(response_json({"models": [{"name": "one"}, {"name": "two"}]}))
        provider = OllamaProvider(opener=opener)
        self.assertEqual(provider.list_models(), ["one", "two"])
        available = OllamaProvider(opener=FakeOpener(response_json({"models": []})))
        self.assertTrue(available.is_available())
        unavailable = OllamaProvider(opener=FakeOpener(error=URLError("offline")))
        self.assertFalse(unavailable.is_available())

    def test_message_validation(self) -> None:
        with self.assertRaises(ValueError):
            ModelMessage("invalid", "text")
        with self.assertRaises(ValueError):
            ModelMessage.from_mapping({"role": "user"})
        provider = OllamaProvider(opener=FakeOpener())
        with self.assertRaises(ValueError):
            provider.chat([])

    def test_http_and_connection_errors_are_provider_errors(self) -> None:
        http_error = HTTPError("http://localhost", 500, "failed", None, None)
        provider = OllamaProvider(opener=FakeOpener(error=http_error))
        with self.assertRaises(ProviderError):
            list(provider.chat([{"role": "user", "content": "Hi"}]))
        provider = OllamaProvider(opener=FakeOpener(error=URLError("offline")))
        with self.assertRaises(ProviderError):
            provider.list_models()

    def test_invalid_responses_are_reported(self) -> None:
        provider = OllamaProvider(opener=FakeOpener(FakeResponse(b"not json")))
        with self.assertRaises(ProviderError):
            list(provider.chat([{"role": "user", "content": "Hi"}]))
        provider = OllamaProvider(opener=FakeOpener(response_json({"message": {}})))
        with self.assertRaises(ProviderError):
            list(provider.chat([{"role": "user", "content": "Hi"}]))
        provider = OllamaProvider(opener=FakeOpener(FakeResponse(b"not json\n")))
        with self.assertRaises(ProviderError):
            list(provider.chat([{"role": "user", "content": "Hi"}], stream=True))


if __name__ == "__main__":
    unittest.main()
