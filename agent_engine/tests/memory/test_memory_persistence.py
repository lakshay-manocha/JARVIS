"""Unit tests for Phase 1 cognitive memory models and SQLite persistence."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from agent_engine.memory import MemoryRecord, MemoryRepository, MemoryType, SQLiteMemoryStore


def make_record(**overrides):
    payload = {
        "memory_type": MemoryType.SEMANTIC,
        "content": "The user prefers concise technical explanations.",
        "summary": "Communication preference",
        "tags": ["preference", "communication"],
        "metadata": {"origin": "unit_test", "project": "JARVIS"},
        "source": "conversation",
        "confidence": 0.95,
        "importance": 0.8,
    }
    payload.update(overrides)
    return MemoryRecord(**payload)


@pytest.fixture
def memory_env():
    store = SQLiteMemoryStore(":memory:")
    repository = MemoryRepository(store)
    yield store, repository
    store.close()


def test_memory_record_defaults_and_normalization():
    record = make_record(tags=[" AI ", "ai", "", " Robotics "])
    assert record.memory_id
    assert record.tags == ["AI", "Robotics"]
    assert record.is_active is True
    assert record.created_at.tzinfo is not None
    assert record.updated_at.tzinfo is not None


@pytest.mark.parametrize("memory_type", list(MemoryType))
def test_all_memory_categories_are_supported(memory_type):
    assert make_record(memory_type=memory_type).memory_type is memory_type


@pytest.mark.parametrize(
    "payload",
    [
        {"content": "   "},
        {"content": ""},
        {"confidence": 1.1},
        {"confidence": -0.1},
        {"importance": 1.01},
        {"unexpected": "field"},
    ],
)
def test_memory_model_rejects_invalid_values(payload):
    with pytest.raises(ValidationError):
        make_record(**payload)


def test_naive_datetimes_are_normalized_to_utc():
    naive = datetime(2026, 1, 1, 12, 0, 0)
    record = make_record(created_at=naive, updated_at=naive)
    assert record.created_at.tzinfo == timezone.utc


def test_save_and_get_round_trip(memory_env):
    _, repository = memory_env
    record = make_record()
    saved = repository.save(record)
    loaded = repository.get(record.memory_id)
    assert saved == record
    assert loaded == record
    assert loaded.metadata == record.metadata
    assert loaded.tags == record.tags


def test_persistence_survives_store_reopen(tmp_path):
    db_path = tmp_path / "jarvis-memory.sqlite3"
    first_store = SQLiteMemoryStore(db_path)
    first_repository = MemoryRepository(first_store)
    record = make_record()
    first_repository.save(record)
    first_store.close()

    second_store = SQLiteMemoryStore(db_path)
    try:
        loaded = MemoryRepository(second_store).get(record.memory_id)
        assert loaded == record
    finally:
        second_store.close()


def test_save_returns_and_stores_independent_objects(memory_env):
    _, repository = memory_env
    record = make_record()
    repository.save(record)
    loaded = repository.get(record.memory_id)
    loaded.metadata["mutated"] = True
    assert "mutated" not in repository.get(record.memory_id).metadata


def test_update_validates_fields_and_preserves_creation_time(memory_env):
    _, repository = memory_env
    record = repository.save(make_record())
    updated = repository.update(record.memory_id, content="Updated fact", importance=0.9)
    assert updated.content == "Updated fact"
    assert updated.importance == 0.9
    assert updated.created_at == record.created_at
    assert updated.updated_at >= record.updated_at


def test_update_rejects_invalid_values_and_immutable_fields(memory_env):
    _, repository = memory_env
    record = repository.save(make_record())
    with pytest.raises(ValidationError):
        repository.update(record.memory_id, confidence=2.0)
    with pytest.raises(ValueError):
        repository.update(record.memory_id, created_at=datetime.now(timezone.utc))


def test_update_missing_record_returns_none(memory_env):
    _, repository = memory_env
    assert repository.update("missing", content="No-op") is None


def test_touch_updates_access_timestamp(memory_env):
    _, repository = memory_env
    record = repository.save(make_record())
    touched = repository.touch(record.memory_id)
    assert touched.last_accessed_at is not None


def test_list_filters_and_pagination(memory_env):
    _, repository = memory_env
    semantic = repository.save(make_record())
    episodic = repository.save(make_record(memory_type=MemoryType.EPISODIC, content="A meaningful event"))
    repository.save(make_record(memory_type=MemoryType.PROCEDURAL, content="A reusable workflow"))

    assert repository.count() == 3
    assert repository.count(memory_type=MemoryType.SEMANTIC) == 1
    assert len(repository.list_all(memory_type="episodic")) == 1
    assert len(repository.list_all(limit=2)) == 2
    assert repository.list_all(offset=3) == []


def test_soft_deactivation_and_include_inactive(memory_env):
    _, repository = memory_env
    record = repository.save(make_record())
    repository.update(record.memory_id, is_active=False)
    assert repository.get(record.memory_id).is_active is False
    assert repository.count() == 0
    assert repository.count(include_inactive=True) == 1
    assert len(repository.list_all(include_inactive=True)) == 1


def test_delete_and_missing_delete(memory_env):
    _, repository = memory_env
    record = repository.save(make_record())
    assert repository.delete(record.memory_id) is True
    assert repository.get(record.memory_id) is None
    assert repository.delete(record.memory_id) is False


def test_duplicate_save_updates_existing_record_without_duplicate_rows(memory_env):
    _, repository = memory_env
    record = make_record()
    repository.save(record)
    repository.save(record.model_copy(update={"content": "Replacement"}))
    assert repository.count() == 1
    assert repository.get(record.memory_id).content == "Replacement"


def test_repository_rejects_wrong_record_type(memory_env):
    _, repository = memory_env
    with pytest.raises(TypeError):
        repository.save({"content": "not a model"})


def test_invalid_memory_type_filter_fails_fast(memory_env):
    _, repository = memory_env
    with pytest.raises(ValueError):
        repository.list_all(memory_type="unknown")


def test_invalid_pagination_fails_fast(memory_env):
    _, repository = memory_env
    with pytest.raises(ValueError):
        repository.list_all(limit=0)
