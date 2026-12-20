-- JARVIS cognitive memory: initial durable schema.
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS memories (
    memory_id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL CHECK (
        memory_type IN ('semantic', 'episodic', 'procedural')
    ),
    content TEXT NOT NULL CHECK (length(trim(content)) > 0),
    summary TEXT,
    tags_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    source TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    importance REAL NOT NULL CHECK (importance >= 0.0 AND importance <= 1.0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_accessed_at TEXT,
    expires_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_memories_type_active
    ON memories(memory_type, is_active);
CREATE INDEX IF NOT EXISTS idx_memories_created_at
    ON memories(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_memories_importance
    ON memories(importance DESC);
