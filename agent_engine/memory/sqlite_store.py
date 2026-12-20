"""SQLite database lifecycle and schema migration support."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from threading import RLock


DEFAULT_DB_PATH = Path.home() / ".jarvis" / "memory" / "memory.sqlite3"


class SQLiteMemoryStore:
    """Owns the SQLite connection used by the memory repository.

    A single serialized connection keeps in-memory databases useful in tests
    and avoids connection lifecycle ambiguity for the desktop application.
    SQLite WAL mode is enabled for file-backed databases.
    """

    def __init__(self, database_path: str | Path | None = None) -> None:
        configured_path = (
            database_path
            or os.getenv("JARVIS_MEMORY_DB_PATH")
            or DEFAULT_DB_PATH
        )
        self.database_path = str(configured_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(
                parents=True, exist_ok=True
            )
            self.database_path = str(Path(self.database_path).expanduser())

        self._lock = RLock()
        self._connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
            timeout=10.0,
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 10000")
            if self.database_path != ":memory:":
                self._connection.execute("PRAGMA journal_mode = WAL")
                self._connection.execute("PRAGMA synchronous = NORMAL")
            self._apply_migrations()

    @property
    def connection(self) -> sqlite3.Connection:
        """Internal connection used by repository operations."""
        if self._connection is None:
            raise RuntimeError("memory store is closed")
        return self._connection

    @property
    def lock(self) -> RLock:
        """Serialize operations on the shared SQLite connection."""
        return self._lock

    def _apply_migrations(self) -> None:
        migration_path = Path(__file__).parent / "migrations" / "001_initial.sql"
        migration_sql = migration_path.read_text(encoding="utf-8")
        self._connection.executescript(migration_sql)
        self._connection.execute(
            """
            INSERT OR IGNORE INTO schema_migrations (version, description)
            VALUES (1, 'Initial cognitive memory schema')
            """
        )
        self._connection.commit()

    def close(self) -> None:
        """Close the underlying database connection."""
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def __enter__(self) -> "SQLiteMemoryStore":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
