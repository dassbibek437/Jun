"""Persistent, separate storage for JUN conversation history."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from jun.ai.providers.base import ModelMessage
from jun.memory.database import MemoryDatabase
from jun.memory.memory_manager import _validate_memory_content


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id(value: int, name: str = "conversation_id") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _title(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("title must be text")
    value = value.strip()
    if value:
        _validate_memory_content(value)
    return value


@dataclass(frozen=True)
class ConversationRecord:
    id: int
    title: str
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ConversationMessageRecord:
    id: int
    conversation_id: int
    role: str
    content: str
    position: int
    created_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "content": self.content,
            "position": self.position,
            "created_at": self.created_at,
        }


class ConversationStore:
    """Store conversation turns independently from approved long-term memory."""

    def __init__(self, database: MemoryDatabase | str | Path) -> None:
        self.database = database if isinstance(database, MemoryDatabase) else MemoryDatabase(database)

    @staticmethod
    def _conversation(row: sqlite3.Row) -> ConversationRecord:
        return ConversationRecord(
            id=int(row["id"]),
            title=str(row["title"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _message(row: sqlite3.Row) -> ConversationMessageRecord:
        return ConversationMessageRecord(
            id=int(row["id"]),
            conversation_id=int(row["conversation_id"]),
            role=str(row["role"]),
            content=str(row["content"]),
            position=int(row["position"]),
            created_at=str(row["created_at"]),
        )

    def create_conversation(self, title: str = "") -> ConversationRecord:
        title = _title(title)
        timestamp = _now()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO conversations(title, created_at, updated_at) VALUES (?, ?, ?)",
                (title, timestamp, timestamp),
            )
            conversation_id = int(cursor.lastrowid)
            row = connection.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        if row is None:  # pragma: no cover - defensive
            raise RuntimeError("conversation was not persisted")
        return self._conversation(row)

    def get_conversation(self, conversation_id: int) -> ConversationRecord | None:
        conversation_id = _id(conversation_id)
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        return self._conversation(row) if row is not None else None

    def list_conversations(self, *, limit: int = 100) -> list[ConversationRecord]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        with self.database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._conversation(row) for row in rows]

    def rename_conversation(self, conversation_id: int, title: str) -> ConversationRecord | None:
        conversation_id = _id(conversation_id)
        title = _title(title)
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, _now(), conversation_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        return self._conversation(row) if row is not None else None

    def delete_conversation(self, conversation_id: int) -> bool:
        conversation_id = _id(conversation_id)
        with self.database.transaction() as connection:
            cursor = connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cursor.rowcount > 0

    def add_message(
        self, conversation_id: int, role: str, content: str, *, position: int | None = None
    ) -> ConversationMessageRecord:
        conversation_id = _id(conversation_id)
        if role not in {"system", "user", "assistant", "tool"}:
            raise ValueError(f"unsupported message role: {role!r}")
        content = _validate_memory_content(content)
        if position is not None and (
            isinstance(position, bool) or not isinstance(position, int) or position < 0
        ):
            raise ValueError("position must be a non-negative integer or None")
        timestamp = _now()
        with self.database.transaction() as connection:
            if not connection.execute(
                "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone():
                raise ValueError(f"conversation does not exist: {conversation_id}")
            if position is None:
                row = connection.execute(
                    "SELECT COALESCE(MAX(position) + 1, 0) FROM conversation_messages WHERE conversation_id = ?",
                    (conversation_id,),
                ).fetchone()
                position = int(row[0])
            try:
                connection.execute(
                    "INSERT INTO conversation_messages(conversation_id, role, content, position, created_at) VALUES (?, ?, ?, ?, ?)",
                    (conversation_id, role, content, position, timestamp),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("message position already exists") from exc
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (timestamp, conversation_id)
            )
            row = connection.execute(
                "SELECT * FROM conversation_messages WHERE conversation_id = ? AND position = ?",
                (conversation_id, position),
            ).fetchone()
        if row is None:  # pragma: no cover - defensive
            raise RuntimeError("message was not persisted")
        return self._message(row)

    def get_messages(self, conversation_id: int, *, limit: int | None = None) -> list[ConversationMessageRecord]:
        conversation_id = _id(conversation_id)
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000
        ):
            raise ValueError("limit must be None or an integer between 1 and 1000")
        with self.database.transaction() as connection:
            if limit is None:
                rows = connection.execute(
                    "SELECT * FROM conversation_messages WHERE conversation_id = ? ORDER BY position",
                    (conversation_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM conversation_messages
                        WHERE conversation_id = ? ORDER BY position DESC LIMIT ?
                    ) ORDER BY position
                    """,
                    (conversation_id, limit),
                ).fetchall()
        return [self._message(row) for row in rows]

    def messages_for_model(self, conversation_id: int, *, limit: int | None = None) -> list[ModelMessage]:
        return [
            ModelMessage(message.role, message.content)
            for message in self.get_messages(conversation_id, limit=limit)
        ]

    def clear_messages(self, conversation_id: int) -> int:
        conversation_id = _id(conversation_id)
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM conversation_messages WHERE conversation_id = ?", (conversation_id,)
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (_now(), conversation_id)
            )
            return cursor.rowcount

    def close(self) -> None:
        self.database.close()

    def __enter__(self) -> "ConversationStore":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
