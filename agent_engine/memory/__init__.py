"""Persistent cognitive-memory foundation for JARVIS.

This package is intentionally independent from workflow execution and from
the existing `agent_engine.workflow_memory` retrieval subsystem.
"""

"""Persistent cognitive memory and hybrid retrieval for JARVIS."""

from agent_engine.memory.embeddings import (
    EmbeddingProvider,
    OllamaEmbeddingProvider,
    cosine_similarity,
)

from agent_engine.memory.models import (
    MemoryRecord,
    MemoryType,
)

from agent_engine.memory.repository import MemoryRepository

from agent_engine.memory.retrieval import (
    HybridMemoryRetriever,
    MemorySearchFilters,
    MemorySearchResponse,
    MemorySearchResult,
)

from agent_engine.memory.sqlite_store import SQLiteMemoryStore


__all__ = [
    "MemoryRecord",
    "MemoryType",
    "MemoryRepository",
    "SQLiteMemoryStore",
    "EmbeddingProvider",
    "OllamaEmbeddingProvider",
    "cosine_similarity",
    "HybridMemoryRetriever",
    "MemorySearchFilters",
    "MemorySearchResponse",
    "MemorySearchResult",
]
