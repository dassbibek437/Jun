"""CRUD and search for approved long-term JUN memories."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from jun.core.config import AppConfig
from jun.memory.database import MemoryDatabase

_CREDENTIAL_NAME = (
    r"(?:password|passwd|api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|token|client[_-]?secret|private[_-]?key|secret|credential)"
)
_CREDENTIAL_PATTERN = re.compile(
    r"(?i)(?:\b" + _CREDENTIAL_NAME
    + r"\b[\"']?\s*(?::|=|\bis\b)\s*[\"']?[^\s,;'\"]+|\bBearer\s+[A-Za-z0-9._~+/=-]+)"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _required(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty text")
    return value.strip()


def _validate_memory_content(content: str) -> str:
    content = _required(content, "content")
    if _CREDENTIAL_PATTERN.search(content):
        raise ValueError("passwords, tokens, and credentials cannot be stored in memory")
    return content


@dataclass(frozen=True)
class MemoryEntry:
    id: int
    category: str
    key: str
    content: str
    approved: bool
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "category": self.category,
            "key": self.key,
            "content": self.content,
            "approved": self.approved,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class MemoryManager:
    """Manage approved local memories without exposing raw SQL to callers."""

    def __init__(self, database: MemoryDatabase | str | Path) -> None:
        self.database = database if isinstance(database, MemoryDatabase) else MemoryDatabase(database)

    @classmethod
    def from_config(cls, config: AppConfig) -> "MemoryManager":
        return cls(config.database_path)

    @staticmethod
    def _entry(row: sqlite3.Row) -> MemoryEntry:
        return MemoryEntry(
            id=int(row["id"]),
            category=str(row["category"]),
            key=str(row["key"]),
            content=str(row["content"]),
            approved=bool(row["approved"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def add_memory(self, category: str, key: str, content: str, *, approved: bool = True) -> MemoryEntry:
        category = _required(category, "category")
        key = _required(key, "key")
        content = _validate_memory_content(content)
        if not isinstance(approved, bool):
            raise ValueError("approved must be a boolean")
        timestamp = _now()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO memories(category, key, content, approved, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(category, key) DO UPDATE SET
                    content = excluded.content,
                    approved = excluded.approved,
                    updated_at = excluded.updated_at
                """,
                (category, key, content, int(approved), timestamp, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM memories WHERE category = ? AND key = ?", (category, key)
            ).fetchone()
        if row is None:  # pragma: no cover - defensive against an external schema change
            raise RuntimeError("memory was not persisted")
        return self._entry(row)

    def get_memory(self, category: str, key: str) -> MemoryEntry | None:
        category = _required(category, "category")
        key = _required(key, "key")
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM memories WHERE category = ? AND key = ?", (category, key)
            ).fetchone()
        return self._entry(row) if row is not None else None

    def list_memories(
        self, category: str | None = None, *, approved: bool | None = None
    ) -> list[MemoryEntry]:
        if category is not None:
            category = _required(category, "category")
        if approved is not None and not isinstance(approved, bool):
            raise ValueError("approved must be a boolean or None")
        clauses: list[str] = []
        parameters: list[object] = []
        if category is not None:
            clauses.append("category = ?")
            parameters.append(category)
        if approved is not None:
            clauses.append("approved = ?")
            parameters.append(int(approved))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.database.transaction() as connection:
            rows = connection.execute(
                f"SELECT * FROM memories{where} ORDER BY category, key", parameters
            ).fetchall()
        return [self._entry(row) for row in rows]

    def update_memory(
        self,
        category: str,
        key: str,
        *,
        content: str | None = None,
        approved: bool | None = None,
    ) -> MemoryEntry | None:
        category = _required(category, "category")
        key = _required(key, "key")
        if content is not None:
            content = _validate_memory_content(content)
        if approved is not None and not isinstance(approved, bool):
            raise ValueError("approved must be a boolean or None")
        if content is None and approved is None:
            return self.get_memory(category, key)
        assignments = ["updated_at = ?"]
        parameters: list[object] = [_now()]
        if content is not None:
            assignments.append("content = ?")
            parameters.append(content)
        if approved is not None:
            assignments.append("approved = ?")
            parameters.append(int(approved))
        parameters.extend((category, key))
        with self.database.transaction() as connection:
            cursor = connection.execute(
                f"UPDATE memories SET {', '.join(assignments)} WHERE category = ? AND key = ?",
                parameters,
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM memories WHERE category = ? AND key = ?", (category, key)
            ).fetchone()
        return self._entry(row) if row is not None else None

    def delete_memory(self, category: str, key: str) -> bool:
        category = _required(category, "category")
        key = _required(key, "key")
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM memories WHERE category = ? AND key = ?", (category, key)
            )
            return cursor.rowcount > 0

    def clear_category(self, category: str) -> int:
        category = _required(category, "category")
        with self.database.transaction() as connection:
            cursor = connection.execute("DELETE FROM memories WHERE category = ?", (category,))
            return cursor.rowcount

    def search_memories(
        self, query: str, *, category: str | None = None, limit: int = 50
    ) -> list[MemoryEntry]:
        query = _required(query, "query")
        if category is not None:
            category = _required(category, "category")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be an integer between 1 and 200")
        clauses = ["instr(lower(content), lower(?)) > 0"]
        parameters: list[object] = [query]
        if category is not None:
            clauses.append("category = ?")
            parameters.append(category)
        parameters.append(limit)
        with self.database.transaction() as connection:
            rows = connection.execute(
                f"SELECT * FROM memories WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [self._entry(row) for row in rows]

    def close(self) -> None:
        self.database.close()

    def __enter__(self) -> "MemoryManager":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
