
"""Apply structured memory proposals and resolve conflicts."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from agent_engine.memory.models import MemoryRecord
from agent_engine.memory.repository import MemoryRepository
from agent_engine.memory.schemas import (
    MemoryExtractionProposal,
    MemoryOperation,
)


class MemoryConflictResolver:
    def __init__(self, repository: MemoryRepository) -> None:
        self.repository = repository

    def _record_provenance(
        self,
        proposal: MemoryExtractionProposal,
        *,
        source: str,
        source_ref: str | None,
        target_memory_id: str | None,
        status: str,
        reason: str | None = None,
    ) -> None:
        payload = proposal.model_dump(mode="json")

        with self.repository.store.lock, self.repository.store.connection:
            self.repository.store.connection.execute(
                """
                INSERT INTO memory_provenance (
                    operation,
                    source,
                    source_ref,
                    target_memory_id,
                    proposal_json,
                    status,
                    reason,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal.operation.value,
                    source,
                    source_ref,
                    target_memory_id,
                    json.dumps(payload, ensure_ascii=False),
                    status,
                    reason,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def _finish(
        self,
        proposal: MemoryExtractionProposal,
        result: str,
        *,
        source: str,
        source_ref: str | None,
        target_memory_id: str | None = None,
    ) -> str:
        self._record_provenance(
            proposal,
            source=source,
            source_ref=source_ref,
            target_memory_id=target_memory_id,
            status="applied" if result not in {
                "duplicate", "noop", "target_not_found"
            } else "skipped",
            reason=result,
        )
        return result

    def apply(
        self,
        proposal: MemoryExtractionProposal,
        source: str = "conversation",
        source_ref: str | None = None,
    ) -> str:
        """Apply one proposal and return its lifecycle status."""

        proposal.validate_operation()
        operation = proposal.operation

        # No operation requested.
        if operation == MemoryOperation.NOOP:
            return self._finish(
                proposal,
                "noop",
                source=source,
                source_ref=source_ref,
            )

        # Add a new memory, unless an exact duplicate exists.
        if operation == MemoryOperation.ADD:
            assert proposal.content is not None
            assert proposal.memory_type is not None

            existing = self.repository.list_all(
                memory_type=proposal.memory_type,
                include_inactive=False,
                limit=10_000,
            )

            normalized = proposal.content.casefold().strip()

            duplicate = next(
                (
                    item for item in existing
                    if item.content.casefold().strip() == normalized
                ),
                None,
            )

            if duplicate is not None:
                return self._finish(
                    proposal,
                    "duplicate",
                    source=source,
                    source_ref=source_ref,
                    target_memory_id=duplicate.memory_id,
                )

            record = MemoryRecord(
                memory_type=proposal.memory_type,
                content=proposal.content,
                summary=proposal.summary,
                tags=proposal.tags,
                metadata=proposal.metadata,
                source=source,
                confidence=proposal.confidence,
                importance=proposal.importance,
            )

            saved = self.repository.save(record)

            return self._finish(
                proposal,
                "added",
                source=source,
                source_ref=source_ref,
                target_memory_id=saved.memory_id,
            )

        # All remaining operations require an existing target.
        target_id = proposal.target_memory_id
        assert target_id is not None

        current = self.repository.get(target_id)

        if current is None:
            return self._finish(
                proposal,
                "target_not_found",
                source=source,
                source_ref=source_ref,
                target_memory_id=target_id,
            )

        # Soft-delete: retain the record for historical traceability.
        if operation == MemoryOperation.DELETE:
            self.repository.update(
                target_id,
                is_active=False,
                source=source,
            )

            return self._finish(
                proposal,
                "deactivated",
                source=source,
                source_ref=source_ref,
                target_memory_id=target_id,
            )

        assert proposal.content is not None

        if operation == MemoryOperation.UPDATE:
            changes = {
                "content": proposal.content,
                "summary": proposal.summary,
                "tags": proposal.tags,
                "metadata": {
                    **current.metadata,
                    **proposal.metadata,
                },
                "confidence": proposal.confidence,
                "importance": proposal.importance,
                "source": source,
            }

            if proposal.memory_type is not None:
                changes["memory_type"] = proposal.memory_type

            self.repository.update(target_id, **changes)

            return self._finish(
                proposal,
                "updated",
                source=source,
                source_ref=source_ref,
                target_memory_id=target_id,
            )

        if operation == MemoryOperation.SUPERSEDE:
            # Preserve the old record but deactivate it.
            self.repository.update(
                target_id,
                is_active=False,
                source=source,
            )

            replacement = MemoryRecord(
                memory_type=proposal.memory_type or current.memory_type,
                content=proposal.content,
                summary=proposal.summary,
                tags=proposal.tags or current.tags,
                metadata={
                    **current.metadata,
                    **proposal.metadata,
                    "supersedes": target_id,
                },
                source=source,
                confidence=proposal.confidence,
                importance=proposal.importance,
            )

            saved = self.repository.save(replacement)

            return self._finish(
                proposal,
                "superseded",
                source=source,
                source_ref=source_ref,
                target_memory_id=saved.memory_id,
            )

        raise ValueError(f"Unsupported operation: {operation}")
