"""
Abstract interfaces (Protocols) that define contracts between layers.
Infrastructure implementations must satisfy these protocols.
"""

from __future__ import annotations

from typing import AsyncIterator, Protocol, runtime_checkable
from uuid import UUID

from .domain import (
    AudioChunkReady,
    Embedding,
    Lecture,
    RAGResponse,
    SearchQuery,
    SearchResult,
    Summary,
    SummaryType,
    TranscriptChunk,
)


# ---------------------------------------------------------------------------
# Repositories
# ---------------------------------------------------------------------------

@runtime_checkable
class LectureRepository(Protocol):
    async def save(self, lecture: Lecture) -> Lecture: ...
    async def get_by_id(self, lecture_id: UUID) -> Lecture | None: ...
    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Lecture]: ...
    async def update(self, lecture: Lecture) -> Lecture: ...
    async def delete(self, lecture_id: UUID) -> None: ...


@runtime_checkable
class TranscriptRepository(Protocol):
    async def save(self, chunk: TranscriptChunk) -> TranscriptChunk: ...
    async def get_by_id(self, chunk_id: UUID) -> TranscriptChunk | None: ...
    async def get_by_lecture(
        self, lecture_id: UUID, order_by_sequence: bool = True
    ) -> list[TranscriptChunk]: ...
    async def update(self, chunk: TranscriptChunk) -> TranscriptChunk: ...
    async def get_full_transcript(self, lecture_id: UUID) -> str: ...


@runtime_checkable
class SummaryRepository(Protocol):
    async def save(self, summary: Summary) -> Summary: ...
    async def get_by_lecture(
        self, lecture_id: UUID, summary_type: SummaryType | None = None
    ) -> list[Summary]: ...


@runtime_checkable
class EmbeddingRepository(Protocol):
    async def save(self, embedding: Embedding) -> Embedding: ...
    async def get_by_chunk(self, chunk_id: UUID) -> Embedding | None: ...
    async def similarity_search(
        self,
        query_vector: list[float],
        lecture_id: UUID | None,
        top_k: int,
    ) -> list[tuple[TranscriptChunk, float]]: ...


# ---------------------------------------------------------------------------
# Services (external I/O adapters)
# ---------------------------------------------------------------------------

@runtime_checkable
class AudioCaptureService(Protocol):
    async def start_capture(
        self,
        lecture_id: UUID,
        output_dir: str,
        chunk_seconds: int,
    ) -> AsyncIterator[AudioChunkReady]: ...

    async def stop_capture(self) -> None: ...

    @property
    def is_running(self) -> bool: ...


@runtime_checkable
class TranscriptionService(Protocol):
    async def transcribe(self, audio_file: str) -> tuple[str, float | None]:
        """Return (text, avg_confidence). confidence may be None."""
        ...


@runtime_checkable
class EmbeddingService(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts. Returns one vector per text."""
        ...

    @property
    def model_name(self) -> str: ...

    @property
    def dimensions(self) -> int: ...


@runtime_checkable
class LLMService(Protocol):
    async def chat(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
    ) -> tuple[str, int | None, int | None]:
        """Return (response_text, prompt_tokens, completion_tokens)."""
        ...

    async def is_available(self) -> bool: ...
