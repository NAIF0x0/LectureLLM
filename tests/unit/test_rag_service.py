"""Unit tests for RAGService with all external deps mocked."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from lecture_llm.application.rag_service import RAGService
from lecture_llm.core.domain import Lecture, LectureStatus, TranscriptChunk, ChunkStatus


@pytest.fixture
def mock_lecture():
    return Lecture(title="ML Fundamentals", subject="CS", status=LectureStatus.READY)


@pytest.fixture
def mock_chunk(mock_lecture):
    return TranscriptChunk(
        lecture_id=mock_lecture.id,
        sequence=0,
        text="The gradient descent algorithm minimises the loss function.",
        start_time=0.0,
        end_time=20.0,
        status=ChunkStatus.EMBEDDED,
    )


@pytest.fixture
def rag_service(mock_lecture, mock_chunk):
    lecture_repo = AsyncMock()
    lecture_repo.get_by_id.return_value = mock_lecture

    emb_repo = AsyncMock()
    emb_repo.similarity_search.return_value = [(mock_chunk, 0.92)]

    emb_svc = AsyncMock()
    emb_svc.embed.return_value = [[0.1] * 768]

    llm = AsyncMock()
    llm.is_available.return_value = True
    llm.chat.return_value = (
        "Gradient descent minimises loss by iterating in the negative gradient direction.",
        50,
        80,
    )

    return RAGService(lecture_repo, emb_repo, emb_svc, llm)


@pytest.mark.asyncio
async def test_rag_query_returns_answer(rag_service, mock_chunk):
    result = await rag_service.query("What is gradient descent?")
    assert "gradient" in result.answer.lower()
    assert len(result.retrieved_chunks) == 1
    assert result.retrieved_chunks[0].similarity_score == pytest.approx(0.92)


@pytest.mark.asyncio
async def test_rag_empty_results_graceful(mock_lecture):
    lecture_repo = AsyncMock()
    emb_repo = AsyncMock()
    emb_repo.similarity_search.return_value = []
    emb_svc = AsyncMock()
    emb_svc.embed.return_value = [[0.0] * 768]
    llm = AsyncMock()
    llm.is_available.return_value = True

    svc = RAGService(lecture_repo, emb_repo, emb_svc, llm)
    result = await svc.query("What is backpropagation?")
    assert result.answer  # should return a canned response
    assert result.retrieved_chunks == []
    llm.chat.assert_not_called()  # no LLM call when no context
