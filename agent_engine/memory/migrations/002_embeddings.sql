
-- Store model-specific embeddings separately from memory records.

CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id TEXT PRIMARY KEY
        REFERENCES memories(memory_id) ON DELETE CASCADE,

    model TEXT NOT NULL,

    dimensions INTEGER NOT NULL
        CHECK (dimensions > 0),

    embedding_json TEXT NOT NULL,

    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_embeddings_model
    ON memory_embeddings(model);
