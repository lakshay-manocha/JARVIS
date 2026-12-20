"""CRUD repository for durable JARVIS cognitive memories."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from agent_engine.memory.models import MemoryRecord, MemoryType
from agent_engine.memory.sqlite_store import SQLiteMemoryStore


class MemoryRepository:
    """Persist and retrieve validated MemoryRecord objects."""

    def __init__(self, store: SQLiteMemoryStore) -> None:
        if not isinstance(store, SQLiteMemoryStore):
            raise TypeError("store must be an SQLiteMemoryStore")
        self.store = store

    @staticmethod
    def _serialize(record: MemoryRecord) -> tuple[Any, ...]:
        return (
            record.memory_id,
            record.memory_type.value,
            record.content,
            record.summary,
            json.dumps(record.tags, ensure_ascii=False),
            json.dumps(record.metadata, ensure_ascii=False, default=str),
            record.source,
            record.confidence,
            record.importance,
            int(record.is_active),
            record.created_at.isoformat(),
            record.updated_at.isoformat(),
            record.last_accessed_at.isoformat() if record.last_accessed_at else None,
            record.expires_at.isoformat() if record.expires_at else None,
        )

    @staticmethod
    def _deserialize(row) -> MemoryRecord:
        return MemoryRecord(
            memory_id=row["memory_id"],
            memory_type=MemoryType(row["memory_type"]),
            content=row["content"],
            summary=row["summary"],
            tags=json.loads(row["tags_json"]),
            metadata=json.loads(row["metadata_json"]),
            source=row["source"],
            confidence=row["confidence"],
            importance=row["importance"],
            is_active=bool(row["is_active"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            last_accessed_at=(
                datetime.fromisoformat(row["last_accessed_at"])
                if row["last_accessed_at"] else None
            ),
            expires_at=(
                datetime.fromisoformat(row["expires_at"])
                if row["expires_at"] else None
            ),
        )

    def save(self, record: MemoryRecord) -> MemoryRecord:
        """Insert or replace a record by its stable memory_id."""
        if not isinstance(record, MemoryRecord):
            raise TypeError("record must be a MemoryRecord")
        values = self._serialize(record)
        with self.store.lock, self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO memories (
                    memory_id, memory_type, content, summary, tags_json,
                    metadata_json, source, confidence, importance, is_active,
                    created_at, updated_at, last_accessed_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(memory_id) DO UPDATE SET
                    memory_type=excluded.memory_type,
                    content=excluded.content,
                    summary=excluded.summary,
                    tags_json=excluded.tags_json,
                    metadata_json=excluded.metadata_json,
                    source=excluded.source,
                    confidence=excluded.confidence,
                    importance=excluded.importance,
                    is_active=excluded.is_active,
                    updated_at=excluded.updated_at,
                    last_accessed_at=excluded.last_accessed_at,
                    expires_at=excluded.expires_at
                """,
                values,
            )
        return record.model_copy(deep=True)

    def get(self, memory_id: str) -> MemoryRecord | None:
        with self.store.lock:
            row = self.store.connection.execute(
                "SELECT * FROM memories WHERE memory_id = ?",
                (memory_id,),
            ).fetchone()
        return self._deserialize(row) if row else None

    def list_all(
        self,
        *,
        memory_type: MemoryType | str | None = None,
        include_inactive: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MemoryRecord]:
        if limit < 1 or offset < 0:
            raise ValueError("limit must be >= 1 and offset must be >= 0")
        clauses: list[str] = []
        params: list[Any] = []
        if memory_type is not None:
            kind = memory_type.value if isinstance(memory_type, MemoryType) else MemoryType(memory_type).value
            clauses.append("memory_type = ?")
            params.append(kind)
        if not include_inactive:
            clauses.append("is_active = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])
        with self.store.lock:
            rows = self.store.connection.execute(
                f"""
                SELECT * FROM memories {where}
                ORDER BY created_at DESC, memory_id ASC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()
        return [self._deserialize(row) for row in rows]

    def update(self, memory_id: str, **changes: Any) -> MemoryRecord | None:
        """Validate and persist partial updates; identity/creation time are immutable."""
        forbidden = {"memory_id", "created_at"} & changes.keys()
        if forbidden:
            raise ValueError(f"immutable fields cannot be updated: {sorted(forbidden)}")
        current = self.get(memory_id)
        if current is None:
            return None
        payload = current.model_dump(mode="python")
        payload.update(changes)
        payload["updated_at"] = datetime.now(timezone.utc)
        updated = MemoryRecord.model_validate(payload)
        return self.save(updated)

    def touch(self, memory_id: str) -> MemoryRecord | None:
        """Update last-access time without changing the memory's content."""
        return self.update(memory_id, last_accessed_at=datetime.now(timezone.utc))

    def delete(self, memory_id: str) -> bool:
        with self.store.lock, self.store.connection:
            cursor = self.store.connection.execute(
                "DELETE FROM memories WHERE memory_id = ?",
                (memory_id,),
            )
            return cursor.rowcount > 0

    def count(
        self,
        *,
        memory_type: MemoryType | str | None = None,
        include_inactive: bool = False,
    ) -> int:
        clauses: list[str] = []
        params: list[Any] = []
        if memory_type is not None:
            kind = memory_type.value if isinstance(memory_type, MemoryType) else MemoryType(memory_type).value
            clauses.append("memory_type = ?")
            params.append(kind)
        if not include_inactive:
            clauses.append("is_active = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.store.lock:
            row = self.store.connection.execute(
                f"SELECT COUNT(*) AS total FROM memories {where}",
                params,
            ).fetchone()
        return int(row["total"])
