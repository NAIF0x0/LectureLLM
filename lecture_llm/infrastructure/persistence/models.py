"""
SQLAlchemy ORM models.

Embeddings are stored as JSON-serialised float arrays.
Cosine similarity is computed in Python (numpy) after fetching candidates.
For production scale, swap to sqlite-vss or a vector DB.
"""

from __future__ import annotations

import json
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, VARCHAR

from lecture_llm.core.domain import ChunkStatus, LectureStatus, SummaryType

from .database import Base


# ---------------------------------------------------------------------------
# Custom type: UUID stored as VARCHAR(36)
# ---------------------------------------------------------------------------

class UUIDType(TypeDecorator):
    impl = VARCHAR(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):  # type: ignore[override]
        if value is None:
            return None
        return str(value)

    def process_result_value(self, value, dialect):  # type: ignore[override]
        if value is None:
            return None
        return UUID(value)


# ---------------------------------------------------------------------------
# Custom type: float list stored as JSON text
# ---------------------------------------------------------------------------

class VectorType(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):  # type: ignore[override]
        if value is None:
            return None
        return json.dumps(value)

    def process_result_value(self, value, dialect):  # type: ignore[override]
        if value is None:
            return None
        return json.loads(value)


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

class LectureModel(Base):
    __tablename__ = "lectures"

    id: Mapped[UUID] = mapped_column(UUIDType, primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(
        Enum(LectureStatus, values_callable=lambda e: [i.value for i in e]),
        default=LectureStatus.IDLE.value,
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    audio_path: Mapped[str | None] = mapped_column(String(1024))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    chunks: Mapped[list["TranscriptChunkModel"]] = relationship(
        "TranscriptChunkModel", back_populates="lecture", cascade="all, delete-orphan"
    )
    summaries: Mapped[list["SummaryModel"]] = relationship(
        "SummaryModel", back_populates="lecture", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_lectures_status", "status"),
        Index("ix_lectures_created_at", "created_at"),
    )


# ---------------------------------------------------------------------------
# TranscriptChunk
# ---------------------------------------------------------------------------

class TranscriptChunkModel(Base):
    __tablename__ = "transcript_chunks"

    id: Mapped[UUID] = mapped_column(UUIDType, primary_key=True, default=uuid4)
    lecture_id: Mapped[UUID] = mapped_column(
        UUIDType, ForeignKey("lectures.id", ondelete="CASCADE"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    audio_file: Mapped[str | None] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(
        Enum(ChunkStatus, values_callable=lambda e: [i.value for i in e]),
        default=ChunkStatus.PENDING.value,
        nullable=False,
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    lecture: Mapped["LectureModel"] = relationship("LectureModel", back_populates="chunks")
    embedding: Mapped["EmbeddingModel | None"] = relationship(
        "EmbeddingModel", back_populates="chunk", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_tc_lecture_sequence", "lecture_id", "sequence"),
        Index("ix_tc_status", "status"),
        UniqueConstraint("lecture_id", "sequence", name="uq_tc_lecture_sequence"),
    )


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

class SummaryModel(Base):
    __tablename__ = "summaries"

    id: Mapped[UUID] = mapped_column(UUIDType, primary_key=True, default=uuid4)
    lecture_id: Mapped[UUID] = mapped_column(
        UUIDType, ForeignKey("lectures.id", ondelete="CASCADE"), nullable=False
    )
    summary_type: Mapped[str] = mapped_column(
        Enum(SummaryType, values_callable=lambda e: [i.value for i in e]),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str] = mapped_column(String(256), nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    lecture: Mapped["LectureModel"] = relationship("LectureModel", back_populates="summaries")

    __table_args__ = (Index("ix_summaries_lecture_type", "lecture_id", "summary_type"),)


# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

class EmbeddingModel(Base):
    __tablename__ = "embeddings"

    id: Mapped[UUID] = mapped_column(UUIDType, primary_key=True, default=uuid4)
    chunk_id: Mapped[UUID] = mapped_column(
        UUIDType, ForeignKey("transcript_chunks.id", ondelete="CASCADE"),
        nullable=False, unique=True,
    )
    lecture_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    vector: Mapped[list[float]] = mapped_column(VectorType, nullable=False)
    model_used: Mapped[str] = mapped_column(String(256), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    chunk: Mapped["TranscriptChunkModel"] = relationship(
        "TranscriptChunkModel", back_populates="embedding"
    )

    __table_args__ = (Index("ix_embeddings_lecture", "lecture_id"),)


# ---------------------------------------------------------------------------
# Query log (optional history)
# ---------------------------------------------------------------------------

class QueryLogModel(Base):
    __tablename__ = "query_logs"

    id: Mapped[UUID] = mapped_column(UUIDType, primary_key=True, default=uuid4)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    lecture_id: Mapped[UUID | None] = mapped_column(UUIDType)
    answer: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(256))
    top_k: Mapped[int] = mapped_column(Integer, default=5)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (Index("ix_query_logs_created_at", "created_at"),)
