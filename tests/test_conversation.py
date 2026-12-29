from __future__ import annotations

import unittest

from jun.ai.providers.base import ModelMessage
from jun.core.conversation import ConversationError, ConversationManager


class ConversationTests(unittest.TestCase):
    def test_history_snapshot_and_model_context(self) -> None:
        conversation = ConversationManager(max_messages=4, system_prompt="test system")
        conversation.add_user("hello")
        conversation.add_assistant("hi")
        snapshot = conversation.history
        self.assertIsInstance(snapshot, tuple)
        self.assertEqual([message.content for message in snapshot], ["hello", "hi"])
        context = conversation.messages_for_model()
        self.assertEqual(context[0], ModelMessage("system", "test system"))
        self.assertEqual([message.role for message in context[1:]], ["user", "assistant"])

    def test_old_turns_are_trimmed(self) -> None:
        conversation = ConversationManager(max_messages=4)
        conversation.add_exchange("one", "first")
        conversation.add_exchange("two", "second")
        conversation.add_exchange("three", "third")
        self.assertEqual(len(conversation), 4)
        self.assertEqual([message.content for message in conversation.history], ["two", "second", "three", "third"])

    def test_clear_and_system_prompt_validation(self) -> None:
        conversation = ConversationManager(system_prompt="initial")
        conversation.add_user("hello")
        conversation.clear()
        self.assertEqual(len(conversation), 0)
        conversation.set_system_prompt("updated")
        self.assertEqual(conversation.system_prompt, "updated")
        with self.assertRaises(ConversationError):
            conversation.set_system_prompt(" ")
        with self.assertRaises(ConversationError):
            ConversationManager(max_messages=0)

    def test_add_message_validates_turns(self) -> None:
        conversation = ConversationManager()
        conversation.add_message({"role": "user", "content": "hello"})
        self.assertEqual(conversation.history[0].content, "hello")
        with self.assertRaises(ConversationError):
            conversation.add_message(ModelMessage("system", "not a turn"))
        with self.assertRaises(ConversationError):
            conversation.add_user("")


if __name__ == "__main__":
    unittest.main()
