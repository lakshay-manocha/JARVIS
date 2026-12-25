
"""Structured schemas for LLM-generated memory operations."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_engine.memory.models import MemoryType


class MemoryOperation(str, Enum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    SUPERSEDE = "SUPERSEDE"
    DELETE = "DELETE"
    NOOP = "NOOP"


class MemoryExtractionProposal(BaseModel):
    """One proposed operation against the persistent memory store."""

    model_config = ConfigDict(extra="forbid")

    operation: MemoryOperation
    memory_type: MemoryType | None = None
    content: str | None = Field(default=None, max_length=100_000)
    summary: str | None = Field(default=None, max_length=2_000)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    target_memory_id: str | None = None
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    reasoning: str = ""

    @model_validator(mode="after")
    def validate_operation(self) -> "MemoryExtractionProposal":
        if self.operation == MemoryOperation.ADD:
            if self.memory_type is None:
                raise ValueError("ADD requires memory_type")
            if not self.content or not self.content.strip():
                raise ValueError("ADD requires non-empty content")

        elif self.operation in {
            MemoryOperation.UPDATE,
            MemoryOperation.SUPERSEDE,
        }:
            if not self.target_memory_id:
                raise ValueError(
                    f"{self.operation.value} requires target_memory_id"
                )
            if not self.content or not self.content.strip():
                raise ValueError(
                    f"{self.operation.value} requires non-empty content"
                )

        elif self.operation == MemoryOperation.DELETE:
            if not self.target_memory_id:
                raise ValueError("DELETE requires target_memory_id")

        elif self.operation == MemoryOperation.NOOP:
            if self.target_memory_id:
                raise ValueError("NOOP cannot target a memory")

        if self.content is not None:
            self.content = self.content.strip()

        if self.summary is not None:
            self.summary = self.summary.strip() or None

        self.tags = list(dict.fromkeys(
            tag.strip() for tag in self.tags if tag.strip()
        ))

        return self


class MemoryExtractionBatch(BaseModel):
    """Validated collection of memory proposals from one extraction."""

    model_config = ConfigDict(extra="forbid")

    proposals: list[MemoryExtractionProposal] = Field(default_factory=list)
    source: str = "conversation"
    source_ref: str | None = None

    def validate_proposals(self) -> "MemoryExtractionBatch":
        """Compatibility helper for callers that explicitly validate batches."""
        for proposal in self.proposals:
            proposal.validate_operation()
        return self
