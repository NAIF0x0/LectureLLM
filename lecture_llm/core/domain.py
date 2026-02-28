"""
Pure domain models — no ORM, no I/O, only Pydantic.
These are the canonical objects that cross all layer boundaries.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class LectureStatus(str, Enum):
    IDLE = "idle"
    RECORDING = "recording"
    PROCESSING = "processing"
    READY = "ready"
    ERROR = "error"


class ChunkStatus(str, Enum):
    PENDING = "pending"
    TRANSCRIBED = "transcribed"
    EMBEDDED = "embedded"
    FAILED = "failed"


class SummaryType(str, Enum):
    BRIEF = "brief"
    DETAILED = "detailed"
    BULLET_POINTS = "bullet_points"
    STUDY_GUIDE = "study_guide"


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

class Lecture(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    title: str
    subject: Optional[str] = None
    status: LectureStatus = LectureStatus.IDLE
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    audio_path: Optional[str] = None   # base path for audio segments
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.started_at and self.ended_at:
            return (self.ended_at - self.started_at).total_seconds()
        return None

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Transcript chunk
# ---------------------------------------------------------------------------

class TranscriptChunk(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    lecture_id: UUID
    sequence: int                       # ordered index within the lecture
    text: str
    start_time: float                   # seconds from lecture start
    end_time: float
    audio_file: Optional[str] = None    # path to the raw .wav segment
    status: ChunkStatus = ChunkStatus.PENDING
    confidence: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

class Summary(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    lecture_id: UUID
    summary_type: SummaryType = SummaryType.DETAILED
    content: str
    model_used: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

class Embedding(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    chunk_id: UUID
    lecture_id: UUID
    vector: list[float]                 # raw embedding vector
    model_used: str
    dimensions: int
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Search / RAG
# ---------------------------------------------------------------------------

class SearchQuery(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    query_text: str
    lecture_id: Optional[UUID] = None   # None = search across all lectures
    top_k: int = 5
    created_at: datetime = Field(default_factory=datetime.utcnow)


class SearchResult(BaseModel):
    chunk: TranscriptChunk
    lecture_title: str
    similarity_score: float
    rank: int


class RAGResponse(BaseModel):
    query: SearchQuery
    retrieved_chunks: list[SearchResult]
    answer: str
    model_used: str
    grounded_in_lectures: bool = True   # False = answered from general AI knowledge
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Pipeline events (passed through asyncio.Queue)
# ---------------------------------------------------------------------------

class AudioChunkReady(BaseModel):
    lecture_id: UUID
    sequence: int
    audio_file: str
    start_time: float
    end_time: float


class TranscriptionComplete(BaseModel):
    chunk: TranscriptChunk


class EmbeddingComplete(BaseModel):
    embedding: Embedding


class PipelineError(BaseModel):
    lecture_id: UUID
    sequence: Optional[int]
    stage: str   # "audio" | "transcription" | "embedding"
    message: str
    retriable: bool = True
