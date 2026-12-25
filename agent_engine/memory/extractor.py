
"""LLM-based structured extraction of memory operations."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol, Sequence

from agent_engine.memory.models import MemoryRecord
from agent_engine.memory.schemas import MemoryExtractionBatch


EXTRACTION_SYSTEM_PROMPT = """
You are the memory extraction component of JARVIS.

Extract only durable, useful information from the supplied text.
Do not turn temporary conversation details into long-term memories.

Return ONLY valid JSON matching this structure:
{
  "proposals": [
    {
      "operation": "ADD | UPDATE | SUPERSEDE | DELETE | NOOP",
      "memory_type": "semantic | episodic | procedural | null",
      "content": "string or null",
      "summary": "string or null",
      "tags": ["tag"],
      "metadata": {},
      "target_memory_id": "existing memory ID or null",
      "confidence": 0.0,
      "importance": 0.0,
      "reasoning": "short explanation"
    }
  ]
}

Rules:
- ADD: create a genuinely new durable memory.
- UPDATE: revise an existing memory while preserving its identity.
- SUPERSEDE: replace an outdated or contradicted memory with a new one.
- DELETE: request removal/deactivation of an existing memory only when
  the text clearly says the information should no longer be retained.
- NOOP: use when nothing durable should be stored.
- Never invent a target_memory_id. UPDATE, SUPERSEDE and DELETE must refer
  to an ID supplied in the existing-memory context.
- Prefer UPDATE when the new information refines the same fact.
- Prefer SUPERSEDE when the old fact is no longer valid.
- Do not create duplicate memories.
- Use concise, self-contained memory content.
- Keep confidence and importance between 0 and 1.
"""


class StructuredLLM(Protocol):
    def generate(self, prompt: str) -> str:
        """Return the model's textual response."""


class OllamaStructuredLLM:
    """Minimal Ollama /api/chat client returning JSON text."""

    def __init__(
        self,
        model: str = "qwen2.5:7b",
        host: str = "http://localhost:11434",
        timeout: float = 120.0,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout

    def generate(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0.1},
        }

        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout
            ) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        try:
            return result["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise ValueError(
                "Ollama returned an unexpected response structure"
            ) from exc


class MemoryExtractor:
    """Convert conversation or agent text into validated memory proposals."""

    def __init__(self, llm: StructuredLLM) -> None:
        self.llm = llm

    @staticmethod
    def _format_existing(
        memories: Sequence[MemoryRecord],
    ) -> list[dict]:
        return [
            {
                "memory_id": item.memory_id,
                "memory_type": item.memory_type.value,
                "content": item.content,
                "summary": item.summary,
                "tags": item.tags,
                "is_active": item.is_active,
            }
            for item in memories
            if item.is_active
        ]

    def extract(
        self,
        text: str,
        source: str = "conversation",
        source_ref: str | None = None,
        existing_memories: Sequence[MemoryRecord] | None = None,
    ) -> MemoryExtractionBatch:
        if not text or not text.strip():
            raise ValueError("text must not be empty")

        context = {
            "text": text.strip(),
            "existing_memories": self._format_existing(
                existing_memories or []
            ),
        }

        prompt = (
            "Extract memory operations from this input.\n\n"
            + json.dumps(context, ensure_ascii=False, default=str)
        )

        raw = self.llm.generate(prompt)

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"LLM returned invalid JSON: {exc}"
            ) from exc

        if not isinstance(payload, dict):
            raise ValueError("LLM response must be a JSON object")

        batch = MemoryExtractionBatch(
            proposals=payload.get("proposals", []),
            source=source,
            source_ref=source_ref,
        )
        return batch.validate_proposals()
