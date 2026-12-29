from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from jun.ai.providers.base import ProviderError
from jun.core.assistant import Assistant
from jun.core.config import ConfigError
from jun.core.conversation import ConversationManager
from jun.core.terminal import run_terminal_chat
from jun.main import main


class FakeProvider:
    def __init__(self, fail_first: bool = False) -> None:
        self.model = "fake"
        self.fail_first = fail_first
        self.calls = 0

    def list_models(self) -> list[str]:
        return [self.model]

    def chat(self, messages: object, *, stream: bool = False):
        self.calls += 1
        if self.fail_first and self.calls == 1:
            raise ProviderError("model offline")
        return iter(["Hello ", "JUN"])


class TerminalTests(unittest.TestCase):
    def test_streaming_chat_and_exit(self) -> None:
        assistant = Assistant(FakeProvider(), ConversationManager())
        answers = iter(["Hello", "exit"])
        output: list[str] = []
        result = run_terminal_chat(
            assistant, input_fn=lambda prompt: next(answers), write=output.append
        )
        self.assertEqual(result, 0)
        self.assertIn("JUN: Hello JUN", "".join(output))
        self.assertEqual(len(assistant.conversation), 2)

    def test_clear_resets_context(self) -> None:
        assistant = Assistant(FakeProvider(), ConversationManager())
        assistant.respond("before")
        answers = iter(["/clear", "quit"])
        output: list[str] = []
        run_terminal_chat(assistant, input_fn=lambda prompt: next(answers), write=output.append)
        self.assertEqual(len(assistant.conversation), 0)
        self.assertIn("Conversation cleared.", "".join(output))

    def test_model_error_is_reported_and_chat_continues(self) -> None:
        assistant = Assistant(FakeProvider(fail_first=True), ConversationManager())
        answers = iter(["first", "second", "exit"])
        output: list[str] = []
        run_terminal_chat(assistant, input_fn=lambda prompt: next(answers), write=output.append)
        text = "".join(output)
        self.assertIn("JUN error: model offline", text)
        self.assertIn("Hello JUN", text)
        self.assertEqual(len(assistant.conversation), 2)

    def test_eof_exits_cleanly(self) -> None:
        def eof(prompt: str) -> str:
            raise EOFError

        output: list[str] = []
        result = run_terminal_chat(
            Assistant(FakeProvider(), ConversationManager()), input_fn=eof, write=output.append
        )
        self.assertEqual(result, 0)
        self.assertIn("Goodbye.", "".join(output))

    def test_main_chat_wires_bootstrap_and_closes_context(self) -> None:
        context = Mock()
        with (
            patch("jun.main.bootstrap", return_value=context),
            patch("jun.main.Assistant.from_config") as from_config,
            patch("jun.main.run_terminal_chat", return_value=0) as run_chat,
        ):
            self.assertEqual(main(["--chat"]), 0)
        from_config.assert_called_once_with(context.config)
        run_chat.assert_called_once_with(from_config.return_value)
        context.close.assert_called_once_with()

    def test_main_chat_reports_configuration_failure(self) -> None:
        with patch("jun.main.bootstrap", side_effect=ConfigError("bad settings")):
            self.assertEqual(main(["--chat"]), 1)


if __name__ == "__main__":
    unittest.main()
