"""
Request/response Pydantic schemas for the API layer.
Separate from domain models to allow API evolution without touching core.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from lecture_llm.core.domain import ChunkStatus, LectureStatus, SummaryType


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

class CreateLectureRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=512)
    subject: Optional[str] = Field(None, max_length=256)


class UpdateNotesRequest(BaseModel):
    notes: str


class LectureResponse(BaseModel):
    id: UUID
    title: str
    subject: Optional[str]
    status: LectureStatus
    started_at: Optional[datetime]
    ended_at: Optional[datetime]
    duration_seconds: Optional[float]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LectureListResponse(BaseModel):
    items: list[LectureResponse]
    total: int


# ---------------------------------------------------------------------------
# Recording control
# ---------------------------------------------------------------------------

class StartRecordingResponse(BaseModel):
    lecture_id: UUID
    status: LectureStatus
    message: str


class StopRecordingResponse(BaseModel):
    lecture_id: UUID
    status: LectureStatus
    message: str


# ---------------------------------------------------------------------------
# Transcript
# ---------------------------------------------------------------------------

class TranscriptChunkResponse(BaseModel):
    id: UUID
    sequence: int
    text: str
    start_time: float
    end_time: float
    status: ChunkStatus
    confidence: Optional[float]
    created_at: datetime

    class Config:
        from_attributes = True


class TranscriptResponse(BaseModel):
    lecture_id: UUID
    chunks: list[TranscriptChunkResponse]
    full_text: str


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

class GenerateSummaryRequest(BaseModel):
    summary_type: SummaryType = SummaryType.DETAILED


class SummaryResponse(BaseModel):
    id: UUID
    lecture_id: UUID
    summary_type: SummaryType
    content: str
    model_used: str
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# RAG / Search
# ---------------------------------------------------------------------------

class RAGQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    lecture_id: Optional[UUID] = None
    top_k: int = Field(default=5, ge=1, le=20)


class SearchResultItem(BaseModel):
    chunk_id: UUID
    lecture_id: UUID
    lecture_title: str
    text: str
    start_time: float
    end_time: float
    similarity_score: float
    rank: int


class RAGQueryResponse(BaseModel):
    query: str
    answer: str
    sources: list[SearchResultItem]
    model_used: str
    grounded_in_lectures: bool
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status: str
    ollama_available: bool
    db_ok: bool
    version: str
