from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jun.memory.memory_manager import MemoryManager


class MemoryManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "memory.sqlite3"
        self.manager = MemoryManager(self.path)

    def tearDown(self) -> None:
        self.manager.close()
        self.temporary.cleanup()

    def test_crud_upsert_and_approval_state(self) -> None:
        created = self.manager.add_memory("preference", "theme", "dark mode")
        self.assertTrue(created.approved)
        updated = self.manager.add_memory("preference", "theme", "light mode", approved=False)
        self.assertEqual(updated.content, "light mode")
        self.assertFalse(updated.approved)
        self.assertEqual(len(self.manager.list_memories()), 1)
        changed = self.manager.update_memory("preference", "theme", content="dark mode", approved=True)
        self.assertIsNotNone(changed)
        self.assertEqual(changed.content, "dark mode")  # type: ignore[union-attr]
        self.assertTrue(changed.approved)  # type: ignore[union-attr]
        self.assertTrue(self.manager.delete_memory("preference", "theme"))
        self.assertFalse(self.manager.delete_memory("preference", "theme"))
        self.assertIsNone(self.manager.get_memory("preference", "theme"))

    def test_search_filters_and_limits(self) -> None:
        self.manager.add_memory("preference", "theme", "Dark mode")
        self.manager.add_memory("project", "language", "Python and dark themes")
        self.assertEqual(len(self.manager.search_memories("DARK")), 2)
        self.assertEqual(len(self.manager.search_memories("dark", category="preference")), 1)
        self.assertEqual(len(self.manager.search_memories("dark", limit=1)), 1)
        with self.assertRaises(ValueError):
            self.manager.search_memories("dark", limit=0)

    def test_credentials_are_not_stored(self) -> None:
        samples = [
            "password=hunter2",
            "api_key: abc123",
            "token: abc123",
            "client_secret: abc123",
            '"password": "hunter2"',
            '"api_key": "abc123"',
            "'token': 'xyz789'",
            "Bearer secret-token",
            "password is hunter2",
        ]
        for content in samples:
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.manager.add_memory("private", "credential", content)
        self.assertEqual(self.manager.list_memories(), [])
        self.manager.add_memory("preference", "theme", "I prefer dark mode")

    def test_persistence_and_category_deletion(self) -> None:
        self.manager.add_memory("preference", "theme", "dark")
        self.manager.add_memory("preference", "language", "English")
        self.manager.add_memory("project", "name", "Research")
        self.manager.close()
        self.manager = MemoryManager(self.path)
        self.assertEqual(len(self.manager.list_memories(category="preference")), 2)
        self.assertEqual(self.manager.clear_category("preference"), 2)
        self.assertEqual(len(self.manager.list_memories()), 1)

    def test_validation_and_missing_updates(self) -> None:
        with self.assertRaises(ValueError):
            self.manager.add_memory("", "key", "content")
        with self.assertRaises(ValueError):
            self.manager.add_memory("category", "key", " ")
        with self.assertRaises(ValueError):
            self.manager.add_memory("category", "key", "content", approved=1)  # type: ignore[arg-type]
        self.assertIsNone(self.manager.update_memory("missing", "key", content="new"))


if __name__ == "__main__":
    unittest.main()
