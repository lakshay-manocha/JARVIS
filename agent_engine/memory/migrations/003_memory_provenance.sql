
-- Audit trail for extracted memory operations.
-- Existing memory records and embedding storage are unchanged.

CREATE TABLE IF NOT EXISTS memory_provenance (
    provenance_id INTEGER PRIMARY KEY AUTOINCREMENT,

    operation TEXT NOT NULL CHECK (
        operation IN ('ADD', 'UPDATE', 'SUPERSEDE', 'DELETE', 'NOOP')
    ),

    source TEXT NOT NULL,
    source_ref TEXT,

    target_memory_id TEXT,

    proposal_json TEXT NOT NULL,

    status TEXT NOT NULL CHECK (
        status IN ('applied', 'skipped', 'failed')
    ),

    reason TEXT,

    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_provenance_target
    ON memory_provenance(target_memory_id);

CREATE INDEX IF NOT EXISTS idx_memory_provenance_source
    ON memory_provenance(source, source_ref);

CREATE INDEX IF NOT EXISTS idx_memory_provenance_created
    ON memory_provenance(created_at);
