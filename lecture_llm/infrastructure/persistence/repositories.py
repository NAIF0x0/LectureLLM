"""
Concrete repository implementations backed by SQLAlchemy async sessions.
"""

from __future__ import annotations

import logging
from typing import Sequence
from uuid import UUID

import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lecture_llm.core.domain import (
    ChunkStatus,
    Embedding,
    Lecture,
    LectureStatus,
    Summary,
    SummaryType,
    TranscriptChunk,
)
from lecture_llm.core.exceptions import ChunkNotFoundError, LectureNotFoundError

from .models import (
    EmbeddingModel,
    LectureModel,
    QueryLogModel,
    SummaryModel,
    TranscriptChunkModel,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers: ORM ↔ domain model conversion
# ---------------------------------------------------------------------------

def _lecture_to_domain(m: LectureModel) -> Lecture:
    return Lecture.model_validate(m, from_attributes=True)


def _chunk_to_domain(m: TranscriptChunkModel) -> TranscriptChunk:
    return TranscriptChunk.model_validate(m, from_attributes=True)


def _summary_to_domain(m: SummaryModel) -> Summary:
    return Summary.model_validate(m, from_attributes=True)


def _embedding_to_domain(m: EmbeddingModel) -> Embedding:
    return Embedding.model_validate(m, from_attributes=True)


# ---------------------------------------------------------------------------
# LectureRepository
# ---------------------------------------------------------------------------

class SQLiteLectureRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, lecture: Lecture) -> Lecture:
        data = lecture.model_dump()
        data["id"] = str(data["id"])
        m = LectureModel(**data)
        self._session.add(m)
        await self._session.flush()
        logger.debug("Saved lecture %s", lecture.id)
        return _lecture_to_domain(m)

    async def get_by_id(self, lecture_id: UUID) -> Lecture | None:
        result = await self._session.get(LectureModel, str(lecture_id))
        return _lecture_to_domain(result) if result else None

    async def list_all(self, limit: int = 100, offset: int = 0) -> list[Lecture]:
        stmt = (
            select(LectureModel)
            .order_by(LectureModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_lecture_to_domain(r) for r in rows]

    async def update(self, lecture: Lecture) -> Lecture:
        m = await self._session.get(LectureModel, str(lecture.id))
        if m is None:
            raise LectureNotFoundError(lecture.id)
        data = lecture.model_dump(exclude={"id", "created_at"})
        for k, v in data.items():
            setattr(m, k, v)
        await self._session.flush()
        return _lecture_to_domain(m)

    async def delete(self, lecture_id: UUID) -> None:
        m = await self._session.get(LectureModel, str(lecture_id))
        if m is None:
            raise LectureNotFoundError(lecture_id)
        await self._session.delete(m)
        await self._session.flush()


# ---------------------------------------------------------------------------
# TranscriptRepository
# ---------------------------------------------------------------------------

class SQLiteTranscriptRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, chunk: TranscriptChunk) -> TranscriptChunk:
        data = chunk.model_dump()
        data["id"] = str(data["id"])
        data["lecture_id"] = str(data["lecture_id"])
        m = TranscriptChunkModel(**data)
        self._session.add(m)
        await self._session.flush()
        return _chunk_to_domain(m)

    async def get_by_id(self, chunk_id: UUID) -> TranscriptChunk | None:
        result = await self._session.get(TranscriptChunkModel, str(chunk_id))
        return _chunk_to_domain(result) if result else None

    async def get_by_lecture(
        self, lecture_id: UUID, order_by_sequence: bool = True
    ) -> list[TranscriptChunk]:
        stmt = select(TranscriptChunkModel).where(
            TranscriptChunkModel.lecture_id == str(lecture_id)
        )
        if order_by_sequence:
            stmt = stmt.order_by(TranscriptChunkModel.sequence)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_chunk_to_domain(r) for r in rows]

    async def update(self, chunk: TranscriptChunk) -> TranscriptChunk:
        m = await self._session.get(TranscriptChunkModel, str(chunk.id))
        if m is None:
            raise ChunkNotFoundError(chunk.id)
        data = chunk.model_dump(exclude={"id", "lecture_id", "created_at"})
        for k, v in data.items():
            setattr(m, k, v)
        await self._session.flush()
        return _chunk_to_domain(m)

    async def get_next_sequence(self, lecture_id: UUID) -> int:
        """Return max(sequence)+1 for this lecture, or 0 if no chunks exist yet."""
        result = await self._session.execute(
            select(func.max(TranscriptChunkModel.sequence)).where(
                TranscriptChunkModel.lecture_id == str(lecture_id)
            )
        )
        max_seq = result.scalar_one_or_none()
        return (max_seq + 1) if max_seq is not None else 0

    async def get_full_transcript(self, lecture_id: UUID) -> str:
        chunks = await self.get_by_lecture(lecture_id)
        return "\n\n".join(c.text for c in chunks if c.text)


# ---------------------------------------------------------------------------
# SummaryRepository
# ---------------------------------------------------------------------------

class SQLiteSummaryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, summary: Summary) -> Summary:
        data = summary.model_dump()
        data["id"] = str(data["id"])
        data["lecture_id"] = str(data["lecture_id"])
        m = SummaryModel(**data)
        self._session.add(m)
        await self._session.flush()
        return _summary_to_domain(m)

    async def get_by_lecture(
        self, lecture_id: UUID, summary_type: SummaryType | None = None
    ) -> list[Summary]:
        stmt = select(SummaryModel).where(SummaryModel.lecture_id == str(lecture_id))
        if summary_type:
            stmt = stmt.where(SummaryModel.summary_type == summary_type.value)
        stmt = stmt.order_by(SummaryModel.created_at.desc())
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_summary_to_domain(r) for r in rows]


# ---------------------------------------------------------------------------
# EmbeddingRepository
# ---------------------------------------------------------------------------

class SQLiteEmbeddingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, embedding: Embedding) -> Embedding:
        data = embedding.model_dump()
        data["id"] = str(data["id"])
        data["chunk_id"] = str(data["chunk_id"])
        data["lecture_id"] = str(data["lecture_id"])
        m = EmbeddingModel(**data)
        self._session.add(m)
        await self._session.flush()
        return _embedding_to_domain(m)

    async def get_by_chunk(self, chunk_id: UUID) -> Embedding | None:
        stmt = select(EmbeddingModel).where(EmbeddingModel.chunk_id == str(chunk_id))
        result = (await self._session.execute(stmt)).scalar_one_or_none()
        return _embedding_to_domain(result) if result else None

    async def similarity_search(
        self,
        query_vector: list[float],
        lecture_id: UUID | None,
        top_k: int,
    ) -> list[tuple[TranscriptChunk, float]]:
        """
        Brute-force cosine similarity over stored embeddings.

        For production deployments with >100k chunks, swap to sqlite-vss
        or an external vector store. This implementation is correct and
        sufficient for typical lecture volumes.
        """
        stmt = select(EmbeddingModel, TranscriptChunkModel).join(
            TranscriptChunkModel, EmbeddingModel.chunk_id == TranscriptChunkModel.id
        )
        if lecture_id:
            stmt = stmt.where(EmbeddingModel.lecture_id == str(lecture_id))

        rows = (await self._session.execute(stmt)).all()

        if not rows:
            return []

        q = np.array(query_vector, dtype=np.float32)
        q_norm = np.linalg.norm(q)
        if q_norm == 0:
            return []
        q = q / q_norm

        scored: list[tuple[float, TranscriptChunk]] = []
        for emb_model, chunk_model in rows:
            v = np.array(emb_model.vector, dtype=np.float32)
            v_norm = np.linalg.norm(v)
            if v_norm == 0:
                continue
            similarity = float(np.dot(q, v / v_norm))
            scored.append((similarity, _chunk_to_domain(chunk_model)))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [(chunk, score) for score, chunk in scored[:top_k]]
