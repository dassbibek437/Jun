from __future__ import annotations

import unittest

from jun.ai.providers.base import ProviderError
from jun.core.assistant import Assistant, AssistantError
from jun.core.conversation import ConversationManager


class FakeProvider:
    def __init__(self, chunks: list[str] | None = None) -> None:
        self.model = "fake"
        self.chunks = ["Hello ", "JUN"] if chunks is None else chunks
        self.calls: list[tuple[list[object], bool]] = []

    def list_models(self) -> list[str]:
        return [self.model]

    def chat(self, messages: object, *, stream: bool = False):
        self.calls.append((list(messages), stream))  # type: ignore[arg-type]
        return iter(self.chunks)


class BrokenProvider(FakeProvider):
    def chat(self, messages: object, *, stream: bool = False):
        def generate():
            yield "partial"
            raise ProviderError("connection lost")

        return generate()


class AssistantTests(unittest.TestCase):
    def test_respond_records_complete_turn(self) -> None:
        provider = FakeProvider()
        conversation = ConversationManager()
        assistant = Assistant(provider, conversation)
        self.assertIs(assistant.conversation, conversation)
        self.assertEqual(assistant.respond("Hello"), "Hello JUN")
        self.assertEqual([message.role for message in conversation.history], ["user", "assistant"])
        self.assertEqual(conversation.history[-1].content, "Hello JUN")
        self.assertEqual(provider.calls[0][1], False)
        self.assertEqual(provider.calls[0][0][0].role, "system")

    def test_streaming_records_after_completion(self) -> None:
        assistant = Assistant(FakeProvider())
        chunks = assistant.stream_response("Hello")
        self.assertEqual(len(assistant.conversation), 0)
        self.assertEqual(list(chunks), ["Hello ", "JUN"])
        self.assertEqual(len(assistant.conversation), 2)

    def test_failed_and_empty_responses_do_not_change_history(self) -> None:
        broken = Assistant(BrokenProvider(), ConversationManager())
        with self.assertRaises(AssistantError):
            broken.respond("Hello")
        self.assertEqual(len(broken.conversation), 0)

        empty = Assistant(FakeProvider([]), ConversationManager())
        with self.assertRaises(AssistantError):
            empty.respond("Hello")
        self.assertEqual(len(empty.conversation), 0)

    def test_model_operations_and_input_validation(self) -> None:
        assistant = Assistant(FakeProvider())
        self.assertEqual(assistant.list_models(), ["fake"])
        self.assertEqual(assistant.select_model("fake"), "fake")
        with self.assertRaises(ValueError):
            assistant.respond(" ")
        assistant.reset()
        self.assertEqual(len(assistant.conversation), 0)


if __name__ == "__main__":
    unittest.main()
