
"""SQLite database lifecycle, migrations, and FTS5 indexing."""

from __future__ import annotations

import os
import re
import sqlite3

from pathlib import Path
from threading import RLock


DEFAULT_DB_PATH = (
    Path.home() / ".jarvis" / "memory" / "memory.sqlite3"
)


class SQLiteMemoryStore:

    def __init__(
            self,
            database_path=None,
            *,
            db_path=None,
    ):
        if database_path is not None and db_path is not None:
            raise ValueError(
                "Provide either database_path or db_path, not both."
            )

        selected_path = db_path if db_path is not None else database_path

        # Keep the remainder of your existing initialization logic.

        configured_path = (
            selected_path
            if selected_path is not None
            else os.getenv("JARVIS_MEMORY_DB_PATH") or DEFAULT_DB_PATH
        )

        self.database_path = str(configured_path)

        if self.database_path != ":memory:":
            expanded = Path(self.database_path).expanduser()
            expanded.parent.mkdir(parents=True, exist_ok=True)
            self.database_path = str(expanded)

        self._lock = RLock()

        self._connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
            timeout=10.0,
        )

        self._connection.row_factory = sqlite3.Row

        self.fts5_available = False

        with self._lock:

            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.execute("PRAGMA busy_timeout = 10000")

            if self.database_path != ":memory:":
                self.connection.execute("PRAGMA journal_mode = WAL")
                self.connection.execute("PRAGMA synchronous = NORMAL")

            self._apply_migrations()
            self._initialize_fts()

    @property
    def connection(self):
        if self._connection is None:
            raise RuntimeError("memory store is closed")

        return self._connection

    @property
    def lock(self):
        return self._lock

    def _apply_migrations(self):

        migration_dir = Path(__file__).parent / "migrations"

        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT
                    (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            )
            """
        )

        self.connection.commit()

        for path in sorted(
            migration_dir.glob("[0-9][0-9][0-9]_*.sql")
        ):

            match = re.match(
                r"^(\d{3})_(.+)\.sql$",
                path.name,
            )

            if not match:
                continue

            version = int(match.group(1))

            applied = self.connection.execute(
                """
                SELECT 1
                FROM schema_migrations
                WHERE version = ?
                """,
                (version,),
            ).fetchone()

            if applied:
                continue

            self.connection.executescript(
                path.read_text(encoding="utf-8")
            )

            self.connection.execute(
                """
                INSERT INTO schema_migrations(version, description)
                VALUES (?, ?)
                """,
                (
                    version,
                    match.group(2).replace("_", " "),
                ),
            )

            self.connection.commit()

    def _initialize_fts(self):

        try:

            existing = self.connection.execute(
                """
                SELECT 1
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'memory_fts'
                """
            ).fetchone()

            self.connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts
                USING fts5(
                    content,
                    summary,
                    tags_json,
                    content='memories',
                    content_rowid='rowid',
                    tokenize='unicode61 remove_diacritics 2'
                )
                """
            )

            self.connection.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS memories_fts_insert
                AFTER INSERT ON memories
                BEGIN
                    INSERT INTO memory_fts(
                        rowid, content, summary, tags_json
                    )
                    VALUES (
                        new.rowid,
                        new.content,
                        coalesce(new.summary, ''),
                        new.tags_json
                    );
                END;

                CREATE TRIGGER IF NOT EXISTS memories_fts_delete
                AFTER DELETE ON memories
                BEGIN
                    INSERT INTO memory_fts(
                        memory_fts,
                        rowid,
                        content,
                        summary,
                        tags_json
                    )
                    VALUES (
                        'delete',
                        old.rowid,
                        old.content,
                        coalesce(old.summary, ''),
                        old.tags_json
                    );
                END;

                CREATE TRIGGER IF NOT EXISTS memories_fts_update
                AFTER UPDATE OF content, summary, tags_json ON memories
                BEGIN
                    INSERT INTO memory_fts(
                        memory_fts,
                        rowid,
                        content,
                        summary,
                        tags_json
                    )
                    VALUES (
                        'delete',
                        old.rowid,
                        old.content,
                        coalesce(old.summary, ''),
                        old.tags_json
                    );

                    INSERT INTO memory_fts(
                        rowid, content, summary, tags_json
                    )
                    VALUES (
                        new.rowid,
                        new.content,
                        coalesce(new.summary, ''),
                        new.tags_json
                    );
                END;
                """
            )

            if not existing:
                self.connection.execute(
                    "INSERT INTO memory_fts(memory_fts) VALUES ('rebuild')"
                )

            self.connection.commit()
            self.fts5_available = True

        except sqlite3.OperationalError as exc:

            message = str(exc).lower()

            if (
                "fts5" not in message
                and "no such module" not in message
            ):
                raise

            self.fts5_available = False

    def close(self):

        with self._lock:

            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
