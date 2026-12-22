
"""Tests for Phase 2: hybrid memory retrieval.

Run:
    python -m pytest agent_engine/tests/memory/test_memory_retrieval.py -v
"""

from __future__ import annotations

import pytest

from agent_engine.memory import (
    HybridMemoryRetriever,
    MemoryRecord,
    MemoryRepository,
    MemorySearchFilters,
    MemoryType,
    SQLiteMemoryStore,
)


class FakeEmbeddingProvider:
    """Deterministic embedding provider for tests; no Ollama required."""

    def __init__(self):
        self.dimensions = 4

    def embed(self, texts):
        """Return simple deterministic vectors for the supplied texts."""
        vectors = []

        for text in texts:
            text = text.lower()
            vector = [
                float("robot" in text or "arduino" in text),
                float("python" in text or "programming" in text),
                float("memory" in text or "recall" in text),
                float("database" in text or "sqlite" in text),
            ]

            # Avoid zero-length vectors.
            if not any(vector):
                vector = [0.1, 0.1, 0.1, 0.1]

            vectors.append(vector)

        return vectors


@pytest.fixture
def memory_system(tmp_path):
    """Create an isolated SQLite memory system for each test."""
    db_path = tmp_path / "test_memory.sqlite3"

    store = SQLiteMemoryStore(db_path=str(db_path))
    repository = MemoryRepository(store)

    retriever = HybridMemoryRetriever(
        store=store,
        repository=repository,
        embedding_provider=FakeEmbeddingProvider(),
    )

    yield store, repository, retriever

    store.close()


def add_memory(
    repository,
    content,
    memory_type=MemoryType.SEMANTIC,
    tags=None,
    source="test",
    importance=0.5,
    metadata=None,
):
    """Insert a memory record into the repository."""
    record = MemoryRecord(
        memory_type=memory_type,
        content=content,
        tags=tags or [],
        source=source,
        importance=importance,
        metadata=metadata or {},
    )

    return repository.save(record)


def result_contents(response):
    return [result.memory.content for result in response.results]


def test_keyword_search_returns_relevant_memory(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino Uno is a microcontroller board used in robotics projects.",
    )
    add_memory(
        repository,
        "Python is a programming language used for software development.",
    )

    response = retriever.search("Arduino Uno robotics", top_k=5)

    assert response.results
    assert any("Arduino Uno" in content for content in result_contents(response))


def test_search_respects_top_k(memory_system):
    _, repository, retriever = memory_system

    for index in range(6):
        add_memory(
            repository,
            f"Robotics project memory number {index}.",
        )

    response = retriever.search("robotics project", top_k=3)

    assert len(response.results) <= 3


def test_search_filters_by_memory_type(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino is used in robotics.",
        memory_type=MemoryType.SEMANTIC,
    )
    add_memory(
        repository,
        "The user completed an Arduino robotics project.",
        memory_type=MemoryType.EPISODIC,
    )

    response = retriever.search(
        "Arduino robotics",
        top_k=10,
        filters=MemorySearchFilters(
            memory_types=(MemoryType.EPISODIC,),
        ),
    )

    assert response.results
    assert all(
        result.memory.memory_type == MemoryType.EPISODIC
        for result in response.results
    )


def test_search_filters_by_source(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino robotics fundamentals.",
        source="course",
    )
    add_memory(
        repository,
        "Arduino robotics project experience.",
        source="personal_project",
    )

    response = retriever.search(
        "Arduino robotics",
        top_k=10,
        filters=MemorySearchFilters(source="personal_project"),
    )

    assert response.results
    assert all(
        result.memory.source == "personal_project"
        for result in response.results
    )


def test_search_filters_by_minimum_importance(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Important robotics project information.",
        importance=0.9,
    )
    add_memory(
        repository,
        "Less important robotics information.",
        importance=0.2,
    )

    response = retriever.search(
        "robotics information",
        top_k=10,
        filters=MemorySearchFilters(min_importance=0.7),
    )

    assert response.results
    assert all(
        result.memory.importance >= 0.7
        for result in response.results
    )


def test_search_filters_by_tags(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino sensor project.",
        tags=["arduino", "robotics"],
    )
    add_memory(
        repository,
        "Python backend project.",
        tags=["python", "backend"],
    )

    response = retriever.search(
        "project",
        top_k=10,
        filters=MemorySearchFilters(tags=("arduino",)),
    )

    assert response.results
    assert all(
        "arduino" in result.memory.tags
        for result in response.results
    )


def test_search_excludes_inactive_memories(memory_system):
    _, repository, retriever = memory_system

    record = add_memory(
        repository,
        "Inactive robotics memory.",
    )

    repository.update(
        record.memory_id,
    )

    response = retriever.search("robotics", top_k=10)

    assert all(
        result.memory.memory_id != record.memory_id
        for result in response.results
    )


def test_search_returns_match_information(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino robotics and microcontroller fundamentals.",
    )

    response = retriever.search("Arduino robotics", top_k=5)

    assert response.results

    result = response.results[0]

    assert result.memory is not None
    assert isinstance(result.score, (int, float))
    assert result.matched_by


def test_semantic_indexing_and_search(memory_system):
    _, repository, retriever = memory_system

    add_memory(
        repository,
        "Arduino robotics and microcontroller fundamentals.",
    )
    add_memory(
        repository,
        "Python programming and backend development.",
    )

    indexed_count = retriever.index_all()

    assert indexed_count >= 2

    response = retriever.search(
        "robotics microcontroller",
        top_k=5,
    )

    assert response.results
    assert any(
        "Arduino" in content
        for content in result_contents(response)
    )


def test_search_handles_empty_database(memory_system):
    _, _, retriever = memory_system

    response = retriever.search("robotics", top_k=5)

    assert response.results == []


def test_search_rejects_invalid_top_k(memory_system):
    _, _, retriever = memory_system

    with pytest.raises((ValueError, TypeError)):
        retriever.search("robotics", top_k=0)
