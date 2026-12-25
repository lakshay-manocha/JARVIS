
"""Persistent cognitive memory and hybrid retrieval for JARVIS."""

from agent_engine.memory.embeddings import (
    EmbeddingProvider,
    OllamaEmbeddingProvider,
    cosine_similarity,
)
from agent_engine.memory.models import MemoryRecord, MemoryType
from agent_engine.memory.repository import MemoryRepository
from agent_engine.memory.retrieval import (
    HybridMemoryRetriever,
    MemorySearchFilters,
    MemorySearchResponse,
    MemorySearchResult,
)
from agent_engine.memory.sqlite_store import SQLiteMemoryStore

from agent_engine.memory.schemas import (
    MemoryOperation,
    MemoryExtractionProposal,
    MemoryExtractionBatch,
)
from agent_engine.memory.extractor import (
    MemoryExtractor,
    OllamaStructuredLLM,
    StructuredLLM,
)
from agent_engine.memory.conflict_resolver import (
    MemoryConflictResolver,
)
from agent_engine.memory.worker import (
    ExtractionTask,
    MemoryExtractionWorker,
)

__all__ = [
    # Phase 1: persistence
    "MemoryRecord",
    "MemoryType",
    "MemoryRepository",
    "SQLiteMemoryStore",

    # Phase 2: embeddings and retrieval
    "EmbeddingProvider",
    "OllamaEmbeddingProvider",
    "cosine_similarity",
    "HybridMemoryRetriever",
    "MemorySearchFilters",
    "MemorySearchResponse",
    "MemorySearchResult",

    # Phase 3: extraction and conflict resolution
    "MemoryOperation",
    "MemoryExtractionProposal",
    "MemoryExtractionBatch",
    "MemoryExtractor",
    "OllamaStructuredLLM",
    "StructuredLLM",

    "MemoryConflictResolver",
    "ExtractionTask",
    "MemoryExtractionWorker",
]
