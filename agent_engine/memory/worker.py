
"""Background worker for asynchronous memory extraction."""

from __future__ import annotations

import queue
import threading
from concurrent.futures import Future
from dataclasses import dataclass, field

from agent_engine.memory.extractor import MemoryExtractor
from agent_engine.memory.models import MemoryRecord
from agent_engine.memory.schemas import MemoryExtractionBatch
from agent_engine.memory.conflict_resolver import MemoryConflictResolver


@dataclass
class ExtractionTask:
    text: str
    source: str = "conversation"
    source_ref: str | None = None
    existing_memories: list[MemoryRecord] = field(default_factory=list)
    future: Future = field(default_factory=Future)


class MemoryExtractionWorker:
    """Single-threaded background worker with an explicit lifecycle."""

    def __init__(
        self,
        extractor: MemoryExtractor,
        resolver: MemoryConflictResolver,
        *,
        max_queue_size: int = 100,
        autostart: bool = False,
    ) -> None:
        if max_queue_size < 1:
            raise ValueError("max_queue_size must be at least 1")

        self.extractor = extractor
        self.resolver = resolver

        self.tasks: queue.Queue[ExtractionTask | None] = queue.Queue(
            maxsize=max_queue_size
        )

        self._thread = threading.Thread(
            target=self._run,
            name="jarvis-memory-worker",
            daemon=True,
        )

        self._started = False
        self._stopping = False
        self._state_lock = threading.Lock()

        if autostart:
            self.start()

    def start(self) -> None:
        with self._state_lock:
            if self._stopping:
                raise RuntimeError("Cannot restart a stopped worker")

            if self._started:
                return

            self._started = True
            self._thread.start()

    def submit(
        self,
        text: str,
        *,
        source: str = "conversation",
        source_ref: str | None = None,
        existing_memories: list[MemoryRecord] | None = None,
        timeout: float | None = None,
    ) -> Future:
        if not text or not text.strip():
            raise ValueError("text must not be empty")

        with self._state_lock:
            if not self._started or self._stopping:
                raise RuntimeError(
                    "Worker must be started and not stopped before submission"
                )

            task = ExtractionTask(
                text=text,
                source=source,
                source_ref=source_ref,
                existing_memories=existing_memories or [],
            )

            # Hold the lifecycle lock during enqueue so stop() cannot
            # place the sentinel before this task.
            self.tasks.put(task, timeout=timeout)

        return task.future

    def _process(self, task: ExtractionTask) -> list[str]:
        batch: MemoryExtractionBatch = self.extractor.extract(
            task.text,
            source=task.source,
            source_ref=task.source_ref,
            existing_memories=task.existing_memories,
        )

        results: list[str] = []

        for proposal in batch.proposals:
            result = self.resolver.apply(
                proposal,
                source=task.source,
                source_ref=task.source_ref,
            )
            results.append(result)

        return results

    def _run(self) -> None:
        while True:
            task = self.tasks.get()

            try:
                if task is None:
                    return

                if task.future.set_running_or_notify_cancel():
                    try:
                        results = self._process(task)
                        task.future.set_result(results)
                    except Exception as exc:
                        task.future.set_exception(exc)

            finally:
                self.tasks.task_done()

    def stop(
        self,
        *,
        wait: bool = True,
        timeout: float | None = None,
    ) -> None:
        with self._state_lock:
            if self._stopping:
                thread_started = self._started
            else:
                self._stopping = True
                thread_started = self._started

                if thread_started:
                    self.tasks.put(None, timeout=timeout)

        if wait and thread_started:
            self._thread.join(timeout=timeout)

            if self._thread.is_alive():
                raise TimeoutError(
                    "Memory extraction worker did not stop before timeout"
                )

    def __enter__(self) -> "MemoryExtractionWorker":
        self.start()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.stop(wait=True)
