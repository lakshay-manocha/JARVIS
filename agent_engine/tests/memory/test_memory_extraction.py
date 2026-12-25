
"""Phase 3 memory extraction and lifecycle tests."""

import json

import pytest

from agent_engine.memory import (
    MemoryRecord,
    MemoryType,
    SQLiteMemoryStore,
    MemoryRepository,
    MemoryOperation,
    MemoryExtractionProposal,
    MemoryExtractionBatch,
    MemoryExtractor,
    MemoryConflictResolver,
    MemoryExtractionWorker,
)


class FakeLLM:

    def __init__(self, response):
        self.response = response
        self.calls = 0

    def generate(self, prompt):
        self.calls += 1
        return self.response


@pytest.fixture
def memory_env():
    store = SQLiteMemoryStore(":memory:")
    repository = MemoryRepository(store)
    resolver = MemoryConflictResolver(repository)

    yield store, repository, resolver

    store.close()


def make_proposal(operation, **kwargs):
    return MemoryExtractionProposal(
        operation=operation,
        **kwargs,
    )


def test_add_proposal(memory_env):
    _, repository, resolver = memory_env

    proposal = make_proposal(
        MemoryOperation.ADD,
        memory_type=MemoryType.SEMANTIC,
        content="The user prefers Python for AI projects.",
        importance=0.9,
    )

    result = resolver.apply(proposal)

    assert result == "added"
    assert repository.count() == 1


def test_duplicate_memory_is_not_inserted(memory_env):
    _, repository, resolver = memory_env

    proposal = make_proposal(
        MemoryOperation.ADD,
        memory_type=MemoryType.SEMANTIC,
        content="The user likes Python programming.",
    )

    assert resolver.apply(proposal) == "added"

    duplicate = make_proposal(
        MemoryOperation.ADD,
        memory_type=MemoryType.SEMANTIC,
        content="The user likes Python programming.",
    )

    assert resolver.apply(duplicate) == "duplicate"
    assert repository.count() == 1


def test_update_existing_memory(memory_env):
    _, repository, resolver = memory_env

    record = repository.save(
        MemoryRecord(
            memory_type=MemoryType.SEMANTIC,
            content="The user uses Python.",
        )
    )

    proposal = make_proposal(
        MemoryOperation.UPDATE,
        target_memory_id=record.memory_id,
        content="The user uses Python and C++.",
    )

    assert resolver.apply(proposal) == "updated"

    updated = repository.get(record.memory_id)

    assert updated.content == "The user uses Python and C++."
    assert repository.count() == 1


def test_supersede_preserves_old_memory(memory_env):
    _, repository, resolver = memory_env

    old = repository.save(
        MemoryRecord(
            memory_type=MemoryType.SEMANTIC,
            content="The user is learning Java.",
        )
    )

    proposal = make_proposal(
        MemoryOperation.SUPERSEDE,
        target_memory_id=old.memory_id,
        memory_type=MemoryType.SEMANTIC,
        content="The user has completed Java fundamentals.",
    )

    assert resolver.apply(proposal) == "superseded"

    assert repository.get(old.memory_id).is_active is False

    active = repository.list_all()

    assert len(active) == 1
    assert active[0].content == (
        "The user has completed Java fundamentals."
    )


def test_delete_deactivates_memory(memory_env):
    _, repository, resolver = memory_env

    record = repository.save(
        MemoryRecord(
            memory_type=MemoryType.SEMANTIC,
            content="Temporary test fact.",
        )
    )

    proposal = make_proposal(
        MemoryOperation.DELETE,
        target_memory_id=record.memory_id,
    )

    assert resolver.apply(proposal) == "deactivated"
    assert repository.get(record.memory_id).is_active is False


def test_noop_does_not_change_database(memory_env):
    _, repository, resolver = memory_env

    proposal = make_proposal(MemoryOperation.NOOP)

    assert resolver.apply(proposal) == "noop"
    assert repository.count() == 0


def test_invalid_add_requires_content():
    with pytest.raises(ValueError):
        make_proposal(
            MemoryOperation.ADD,
            memory_type=MemoryType.SEMANTIC,
        ).validate_operation()


def test_invalid_update_requires_target():
    with pytest.raises(ValueError):
        make_proposal(
            MemoryOperation.UPDATE,
            content="Updated information.",
        ).validate_operation()


def test_missing_target_does_not_create_memory(memory_env):
    _, repository, resolver = memory_env

    proposal = make_proposal(
        MemoryOperation.UPDATE,
        target_memory_id="missing-id",
        content="Updated information.",
    )

    assert resolver.apply(proposal) == "target_not_found"
    assert repository.count() == 0


def test_extractor_validates_llm_output():
    response = {
        "proposals": [
            {
                "operation": "ADD",
                "memory_type": "semantic",
                "content": "The user builds AI projects.",
                "confidence": 0.95,
                "importance": 0.8,
            }
        ]
    }

    llm = FakeLLM(json.dumps(response))
    extractor = MemoryExtractor(llm)

    batch = extractor.extract("I build AI projects.")

    assert len(batch.proposals) == 1
    assert batch.proposals[0].operation == MemoryOperation.ADD
    assert llm.calls == 1


def test_extractor_rejects_invalid_json():
    extractor = MemoryExtractor(
        FakeLLM("this is not JSON")
    )

    with pytest.raises(ValueError):
        extractor.extract("Remember something.")


def test_extractor_rejects_unknown_operation():
    response = {
        "proposals": [
            {
                "operation": "MAGIC",
                "content": "Invalid operation",
            }
        ]
    }

    extractor = MemoryExtractor(
        FakeLLM(json.dumps(response))
    )

    with pytest.raises(ValueError):
        extractor.extract("Some information.")


def test_provenance_is_recorded(memory_env):
    store, _, resolver = memory_env

    proposal = make_proposal(
        MemoryOperation.ADD,
        memory_type=MemoryType.EPISODIC,
        content="Completed an Arduino robotics project.",
    )

    resolver.apply(
        proposal,
        source="conversation",
        source_ref="session-001",
    )

    row = store.connection.execute(
        "SELECT * FROM memory_provenance"
    ).fetchone()

    assert row is not None
    assert row["source"] == "conversation"
    assert row["source_ref"] == "session-001"


def test_worker_processes_background_task(memory_env):
    _, repository, resolver = memory_env

    response = {
        "proposals": [
            {
                "operation": "ADD",
                "memory_type": "episodic",
                "content": "Built an automatic night lamp.",
                "confidence": 0.95,
                "importance": 0.8,
            }
        ]
    }

    extractor = MemoryExtractor(
        FakeLLM(json.dumps(response))
    )

    worker = MemoryExtractionWorker(
        extractor,
        resolver,
    )

    worker.start()

    try:
        future = worker.submit(
            "I built an automatic night lamp.",
            source="conversation",
        )

        results = future.result(timeout=5)

        assert results == ["added"]
        assert repository.count() == 1

    finally:
        worker.stop(wait=True, timeout=5)


def test_worker_rejects_submission_when_stopped(memory_env):
    _, _, resolver = memory_env

    extractor = MemoryExtractor(
        FakeLLM('{"proposals": []}')
    )

    worker = MemoryExtractionWorker(
        extractor,
        resolver,
    )

    with pytest.raises(RuntimeError):
        worker.submit("Test input")
