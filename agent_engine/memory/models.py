"""Validated domain models for JARVIS cognitive memory."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


class MemoryType(str, Enum):
    """Long-term memory categories supported by the first storage phase."""

    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"


class MemoryRecord(BaseModel):
    """A single durable memory item.

    The model deliberately stores content and metadata only. Extraction,
    embedding generation, ranking, and agent-loop integration are later phases.
    """

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    memory_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1)
    memory_type: MemoryType
    content: str = Field(min_length=1, max_length=100_000)
    summary: str | None = Field(default=None, max_length=2_000)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default="user", min_length=1, max_length=200)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    is_active: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    last_accessed_at: datetime | None = None
    expires_at: datetime | None = None

    @field_validator("content", "source")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value.strip()

    @field_validator("summary")
    @classmethod
    def normalize_summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for item in values:
            tag = item.strip()
            if not tag:
                continue
            key = tag.casefold()
            if key not in seen:
                normalized.append(tag)
                seen.add(key)
        return normalized

    @field_validator(
        "created_at", "updated_at", "last_accessed_at", "expires_at"
    )
    @classmethod
    def normalize_datetime(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_timestamp_order(self) -> "MemoryRecord":
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot be earlier than created_at")
        return self
