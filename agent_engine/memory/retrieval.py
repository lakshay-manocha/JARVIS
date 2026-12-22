
"""Hybrid lexical and semantic retrieval for JARVIS cognitive memory."""

from __future__ import annotations

import json
import math
import re

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from agent_engine.memory.embeddings import (
    EmbeddingProvider,
    cosine_similarity,
)
from agent_engine.memory.models import MemoryRecord, MemoryType
from agent_engine.memory.repository import MemoryRepository
from agent_engine.memory.sqlite_store import SQLiteMemoryStore


TOKEN_RE = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True)
class MemorySearchFilters:
    memory_types: tuple[MemoryType, ...] = ()
    tags: tuple[str, ...] = ()
    source: str | None = None
    min_importance: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    include_inactive: bool = False


@dataclass(frozen=True)
class MemorySearchResult:
    memory: MemoryRecord
    score: float
    lexical_score: float
    semantic_score: float
    matched_by: tuple[str, ...]


@dataclass(frozen=True)
class MemorySearchResponse:
    query: str
    results: tuple[MemorySearchResult, ...]
    lexical_available: bool
    semantic_available: bool


@dataclass
class Candidate:
    memory: MemoryRecord
    lexical_score: float = 0.0
    semantic_score: float = 0.0
    vector: list[float] | None = None

    @property
    def score(self) -> float:
        lexical = self.lexical_score
        semantic = self.semantic_score

        if lexical > 0 and semantic > 0:
            return 0.40 * lexical + 0.60 * semantic

        return semantic if semantic > 0 else lexical


class HybridMemoryRetriever:
    """Combines FTS5 keyword retrieval with optional vector retrieval."""

    def __init__(
        self,
        store: SQLiteMemoryStore,
        repository: MemoryRepository | None = None,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.store = store
        self.repository = repository or MemoryRepository(store)
        self.embedding_provider = embedding_provider

    def index_memory(self, memory_id: str) -> bool:
        """Generate and persist the embedding for one memory."""

        if self.embedding_provider is None:
            return False

        memory = self.repository.get(memory_id)

        if memory is None:
            return False

        text = "\n".join(
            part
            for part in (
                memory.summary,
                memory.content,
                " ".join(memory.tags),
            )
            if part
        )

        vector = self.embedding_provider.embed(text)

        self._store_vector(
            memory_id,
            vector,
            getattr(self.embedding_provider, "model_name", "default"),
        )

        return True

    def index_all(self, batch_limit: int = 500) -> int:
        """Index all active memories."""

        if self.embedding_provider is None:
            return 0

        if batch_limit < 1:
            raise ValueError("batch_limit must be >= 1")

        indexed = 0
        offset = 0

        while True:
            records = self.repository.list_all(
                limit=batch_limit,
                offset=offset,
            )

            if not records:
                break

            for record in records:
                self.index_memory(record.memory_id)
                indexed += 1

            offset += len(records)

        return indexed

    def _store_vector(
        self,
        memory_id: str,
        vector: list[float],
        model: str,
    ) -> None:
        if not vector or not all(math.isfinite(v) for v in vector):
            raise ValueError("Embedding must contain finite numbers")

        with self.store.lock, self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO memory_embeddings (
                    memory_id,
                    model,
                    dimensions,
                    embedding_json,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?)

                ON CONFLICT(memory_id) DO UPDATE SET
                    model = excluded.model,
                    dimensions = excluded.dimensions,
                    embedding_json = excluded.embedding_json,
                    updated_at = excluded.updated_at
                """,
                (
                    memory_id,
                    model,
                    len(vector),
                    json.dumps(vector),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def remove_vector(self, memory_id: str) -> bool:
        with self.store.lock, self.store.connection:
            cursor = self.store.connection.execute(
                "DELETE FROM memory_embeddings WHERE memory_id = ?",
                (memory_id,),
            )

            return cursor.rowcount > 0

    def _filtered_rows(
        self,
        filters: MemorySearchFilters,
    ) -> tuple[str, list[Any]]:

        clauses = []
        params = []

        if not filters.include_inactive:
            clauses.append("m.is_active = 1")

        if filters.memory_types:
            placeholders = ",".join(
                "?" for _ in filters.memory_types
            )

            clauses.append(
                f"m.memory_type IN ({placeholders})"
            )

            params.extend(
                item.value if isinstance(item, MemoryType)
                else MemoryType(item).value
                for item in filters.memory_types
            )

        if filters.source is not None:
            clauses.append("m.source = ?")
            params.append(filters.source)

        if filters.min_importance is not None:
            if not 0 <= filters.min_importance <= 1:
                raise ValueError(
                    "min_importance must be between 0 and 1"
                )

            clauses.append("m.importance >= ?")
            params.append(filters.min_importance)

        for tag in filters.tags:
            clauses.append(
                """
                EXISTS (
                    SELECT 1
                    FROM json_each(m.tags_json)
                    WHERE lower(value) = lower(?)
                )
                """
            )

            params.append(tag)

        for key, value in filters.metadata.items():
            path = '$."' + key.replace("\\", "\\\\").replace('"', '\\"') + '"'

            clauses.append(
                "json_extract(m.metadata_json, ?) = ?"
            )

            params.extend([path, value])

        where = " AND ".join(clauses) if clauses else "1 = 1"

        return where, params

    @staticmethod
    def _fts_expression(query: str) -> str:
        tokens = TOKEN_RE.findall(query)

        # Quote tokens so user-provided text cannot inject FTS operators.
        return " OR ".join(
            '"' + token.replace('"', '""') + '"'
            for token in tokens
        )

    def _lexical_candidates(
        self,
        query: str,
        where: str,
        params: list[Any],
        candidate_limit: int,
    ) -> list[tuple[MemoryRecord, float]]:

        expression = self._fts_expression(query)

        if not expression:
            return []

        with self.store.lock:
            rows = []

            if self.store.fts5_available:
                try:
                    rows = self.store.connection.execute(
                        f"""
                        SELECT m.*, bm25(memory_fts) AS bm25_rank

                        FROM memory_fts

                        JOIN memories m
                            ON m.rowid = memory_fts.rowid

                        WHERE memory_fts MATCH ?
                            AND {where}

                        ORDER BY bm25_rank ASC

                        LIMIT ?
                        """,
                        [expression, *params, candidate_limit],
                    ).fetchall()

                except Exception:
                    rows = []

            if not rows:
                tokens = TOKEN_RE.findall(query)

                like_clauses = []
                like_params = []

                for token in tokens:
                    like_clauses.append(
                        """
                        (
                            lower(m.content) LIKE ?
                            OR lower(coalesce(m.summary, '')) LIKE ?
                        )
                        """
                    )

                    needle = f"%{token.casefold()}%"

                    like_params.extend([needle, needle])

                if not like_clauses:
                    return []

                rows = self.store.connection.execute(
                    f"""
                    SELECT m.*, 0.0 AS bm25_rank

                    FROM memories m

                    WHERE (
                        {' OR '.join(like_clauses)}
                    )
                    AND {where}

                    ORDER BY m.importance DESC, m.created_at DESC

                    LIMIT ?
                    """,
                    [*like_params, *params, candidate_limit],
                ).fetchall()

        results = []

        for rank, row in enumerate(rows):
            score = 1.0 / math.log2(rank + 2.0)

            results.append(
                (
                    self.repository._deserialize(row),
                    score,
                )
            )

        return results

    def _semantic_candidates(
        self,
        query: str,
        where: str,
        params: list[Any],
        candidate_limit: int,
    ) -> list[tuple[MemoryRecord, float, list[float]]]:

        if self.embedding_provider is None:
            return []

        query_vector = self.embedding_provider.embed(query)

        with self.store.lock:
            rows = self.store.connection.execute(
                f"""
                SELECT
                    m.*,
                    e.embedding_json,
                    e.dimensions

                FROM memory_embeddings e

                JOIN memories m
                    ON m.memory_id = e.memory_id

                WHERE e.model = ?
                    AND {where}
                """,
                [getattr(self.embedding_provider, "model_name", "default"), *params],
            ).fetchall()

        scored = []

        for row in rows:
            vector = json.loads(row["embedding_json"])

            if row["dimensions"] != len(query_vector):
                continue

            similarity = cosine_similarity(
                query_vector,
                vector,
            )

            normalized = max(
                0.0,
                min(1.0, (similarity + 1.0) / 2.0),
            )

            scored.append(
                (
                    self.repository._deserialize(row),
                    normalized,
                    vector,
                )
            )

        scored.sort(
            key=lambda item: item[1],
            reverse=True,
        )

        return scored[:candidate_limit]

    @staticmethod
    def _diversity_similarity(
        left: Candidate,
        right: Candidate,
    ) -> float:

        if left.vector is not None and right.vector is not None:
            return max(
                0.0,
                cosine_similarity(left.vector, right.vector),
            )

        left_terms = set(
            TOKEN_RE.findall(left.memory.content.casefold())
        )

        right_terms = set(
            TOKEN_RE.findall(right.memory.content.casefold())
        )

        union = left_terms | right_terms

        if not union:
            return 0.0

        return len(left_terms & right_terms) / len(union)

    def search(
        self,
        query: str,
        *,
        top_k: int = 8,
        filters: MemorySearchFilters | None = None,
        candidate_limit: int = 80,
        mmr_lambda: float = 0.75,
    ) -> MemorySearchResponse:

        if not query or not query.strip():
            raise ValueError("query must not be blank")

        if top_k < 1 or candidate_limit < top_k:
            raise ValueError(
                "require top_k >= 1 and candidate_limit >= top_k"
            )

        if not 0 <= mmr_lambda <= 1:
            raise ValueError("mmr_lambda must be between 0 and 1")

        active_filters = filters or MemorySearchFilters()

        where, params = self._filtered_rows(active_filters)

        lexical = self._lexical_candidates(
            query,
            where,
            params,
            candidate_limit,
        )

        semantic = self._semantic_candidates(
            query,
            where,
            params,
            candidate_limit,
        )

        candidates = {}

        for memory, score in lexical:
            candidates[memory.memory_id] = Candidate(
                memory=memory,
                lexical_score=score,
            )

        for memory, score, vector in semantic:
            candidate = candidates.setdefault(
                memory.memory_id,
                Candidate(memory=memory),
            )

            candidate.semantic_score = score
            candidate.vector = vector

        remaining = list(candidates.values())
        selected = []

        while remaining and len(selected) < top_k:
            best = None
            best_mmr = float("-inf")

            for candidate in remaining:
                redundancy = max(
                    (
                        self._diversity_similarity(candidate, chosen)
                        for chosen in selected
                    ),
                    default=0.0,
                )

                mmr = (
                    mmr_lambda * candidate.score
                    - (1.0 - mmr_lambda) * redundancy
                )

                if mmr > best_mmr:
                    best_mmr = mmr
                    best = candidate

            if best is None:
                break

            selected.append(best)
            remaining.remove(best)

        results = tuple(
            MemorySearchResult(
                memory=item.memory,
                score=item.score,
                lexical_score=item.lexical_score,
                semantic_score=item.semantic_score,
                matched_by=tuple(
                    channel
                    for channel, score in (
                        ("keyword", item.lexical_score),
                        ("semantic", item.semantic_score),
                    )
                    if score > 0
                ),
            )
            for item in selected
        )

        return MemorySearchResponse(
            query=query,
            results=results,
            lexical_available=self.store.fts5_available,
            semantic_available=bool(semantic),
        )
