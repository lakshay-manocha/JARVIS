
"""Embedding-provider contracts and a local Ollama implementation."""

from __future__ import annotations

import json
import math
from typing import Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class EmbeddingProvider(Protocol):
    @property
    def model_name(self) -> str:
        ...

    def embed(self, text: str) -> list[float]:
        ...


class OllamaEmbeddingProvider:
    """Generate embeddings using a locally running Ollama server."""

    def __init__(
        self,
        model: str = "nomic-embed-text",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 30.0,
    ) -> None:
        if not model.strip():
            raise ValueError("model must not be blank")
        if timeout <= 0:
            raise ValueError("timeout must be positive")

        self._model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @property
    def model_name(self) -> str:
        return self._model

    def embed(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("text must not be blank")

        payload = json.dumps({
            "model": self._model,
            "input": text,
        }).encode("utf-8")

        request = Request(
            f"{self.base_url}/api/embed",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))

        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"Ollama embedding request failed ({exc.code}): {detail}"
            ) from exc

        except URLError as exc:
            raise RuntimeError(
                f"Could not connect to Ollama at {self.base_url}: {exc.reason}"
            ) from exc

        embeddings = body.get("embeddings")

        if not isinstance(embeddings, list) or not embeddings:
            raise RuntimeError("Ollama returned no embeddings")

        vector = embeddings[0]

        if not isinstance(vector, list) or not vector:
            raise RuntimeError("Ollama returned an invalid embedding vector")

        result = [float(value) for value in vector]

        if not all(math.isfinite(value) for value in result):
            raise RuntimeError("Ollama returned non-finite embedding values")

        return result


def cosine_similarity(
    left: Sequence[float],
    right: Sequence[float],
) -> float:
    """Calculate cosine similarity between two vectors."""

    if len(left) != len(right) or not left:
        return 0.0

    dot = sum(a * b for a, b in zip(left, right))

    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))

    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0

    return max(-1.0, min(1.0, dot / (left_norm * right_norm)))
