from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from jun.memory.database import MemoryDatabase


class MemoryDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "jun.sqlite3"
        self.db = MemoryDatabase(self.path)

    def tearDown(self) -> None:
        self.db.close()
        self.temporary.cleanup()

    def test_schema_is_versioned_and_contains_memory_tables(self) -> None:
        self.assertEqual(self.db.schema_version, 1)
        names = {
            row[0]
            for row in self.db.connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        self.assertTrue({"memories", "conversations", "conversation_messages"}.issubset(names))
        self.assertEqual(self.db.connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_data_persists_after_reopening(self) -> None:
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO memories(category, key, content, created_at, updated_at) VALUES ('preference', 'theme', 'dark', 'now', 'now')"
            )
            connection.execute("INSERT INTO conversations(title, created_at, updated_at) VALUES ('chat', 'now', 'now')")
            conversation_id = connection.execute("SELECT id FROM conversations").fetchone()[0]
            connection.execute(
                "INSERT INTO conversation_messages(conversation_id, role, content, position, created_at) VALUES (?, 'user', 'hello', 0, 'now')",
                (conversation_id,),
            )
        self.db.close()
        self.db = MemoryDatabase(self.path)
        self.assertEqual(self.db.connection.execute("SELECT content FROM memories").fetchone()[0], "dark")
        self.assertEqual(self.db.connection.execute("SELECT content FROM conversation_messages").fetchone()[0], "hello")

    def test_transaction_rolls_back_on_error(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.db.transaction() as connection:
                connection.execute(
                    "INSERT INTO memories(category, key, content, created_at, updated_at) VALUES ('x', 'x', 'x', 'now', 'now')"
                )
                raise RuntimeError("rollback")
        self.assertEqual(self.db.connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 0)

    def test_foreign_keys_and_cascade_delete(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.transaction() as connection:
                connection.execute(
                    "INSERT INTO conversation_messages(conversation_id, role, content, position, created_at) VALUES (999, 'user', 'bad', 0, 'now')"
                )
        with self.db.transaction() as connection:
            connection.execute("INSERT INTO conversations(title, created_at, updated_at) VALUES ('chat', 'now', 'now')")
            conversation_id = connection.execute("SELECT id FROM conversations").fetchone()[0]
            connection.execute(
                "INSERT INTO conversation_messages(conversation_id, role, content, position, created_at) VALUES (?, 'user', 'hello', 0, 'now')",
                (conversation_id,),
            )
            connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        self.assertEqual(self.db.connection.execute("SELECT COUNT(*) FROM conversation_messages").fetchone()[0], 0)

    def test_in_memory_database(self) -> None:
        db = MemoryDatabase(":memory:")
        try:
            self.assertEqual(db.schema_version, 1)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
