from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jun.memory.conversation_store import ConversationStore


class ConversationStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "history.sqlite3"
        self.store = ConversationStore(self.path)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def test_conversation_crud_and_listing(self) -> None:
        first = self.store.create_conversation("First")
        second = self.store.create_conversation("Second")
        self.assertEqual(self.store.get_conversation(first.id).title, "First")  # type: ignore[union-attr]
        renamed = self.store.rename_conversation(first.id, "Renamed")
        self.assertEqual(renamed.title, "Renamed")  # type: ignore[union-attr]
        self.assertEqual({item.id for item in self.store.list_conversations()}, {first.id, second.id})
        self.assertIsNone(self.store.rename_conversation(999, "missing"))

    def test_ordered_messages_and_model_context_limit(self) -> None:
        conversation = self.store.create_conversation()
        self.store.add_message(conversation.id, "user", "Hello")
        self.store.add_message(conversation.id, "assistant", "Hi")
        self.store.add_message(conversation.id, "user", "Again")
        messages = self.store.get_messages(conversation.id)
        self.assertEqual([message.position for message in messages], [0, 1, 2])
        self.assertEqual([message.content for message in self.store.messages_for_model(conversation.id, limit=2)], ["Hi", "Again"])
        with self.assertRaises(ValueError):
            self.store.add_message(conversation.id, "invalid", "text")
        with self.assertRaises(ValueError):
            self.store.add_message(999, "user", "text")

    def test_credentials_persistence_and_cascade_delete(self) -> None:
        conversation = self.store.create_conversation()
        self.store.add_message(conversation.id, "user", "Hello")
        with self.assertRaises(ValueError):
            self.store.add_message(conversation.id, "user", "token: secret")
        self.store.close()
        self.store = ConversationStore(self.path)
        self.assertEqual(len(self.store.get_messages(conversation.id)), 1)
        self.assertEqual(self.store.clear_messages(conversation.id), 1)
        self.store.add_message(conversation.id, "assistant", "Hello again")
        self.assertTrue(self.store.delete_conversation(conversation.id))
        self.assertEqual(self.store.get_messages(conversation.id), [])

    def test_validation(self) -> None:
        with self.assertRaises(ValueError):
            self.store.get_conversation(0)
        with self.assertRaises(ValueError):
            self.store.list_conversations(limit=0)
        conversation = self.store.create_conversation()
        with self.assertRaises(ValueError):
            self.store.add_message(conversation.id, "user", "text", position=-1)
        with self.assertRaises(ValueError):
            self.store.get_messages(conversation.id, limit=0)


if __name__ == "__main__":
    unittest.main()
