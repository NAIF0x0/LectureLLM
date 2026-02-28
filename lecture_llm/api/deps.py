"""
FastAPI dependency injection — provides service instances per request.
All services are constructed fresh per request but share the same
session-factory (connection pool).

LLM backend is selected by settings.backend:
  "ollama"   → OllamaLLMClient  + OllamaEmbedClient   (port 11434)
  "llamacpp" → LlamaCppLLMClient + LlamaCppEmbedClient (port 8080 by default)
"""

from __future__ import annotations

from typing import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lecture_llm.application.lecture_service import LectureService
from lecture_llm.application.rag_service import RAGService
from lecture_llm.application.summary_service import SummaryService
from lecture_llm.config import get_settings
from lecture_llm.core.interfaces import EmbeddingService, LLMService
from lecture_llm.infrastructure.ollama.client import OllamaEmbedClient, OllamaLLMClient
from lecture_llm.infrastructure.llamacpp.client import LlamaCppEmbedClient, LlamaCppLLMClient
from lecture_llm.infrastructure.persistence.database import get_session
from lecture_llm.infrastructure.persistence.repositories import (
    SQLiteEmbeddingRepository,
    SQLiteLectureRepository,
    SQLiteSummaryRepository,
    SQLiteTranscriptRepository,
)

import logging

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DB Session
# ---------------------------------------------------------------------------

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with get_session() as session:
        yield session


# ---------------------------------------------------------------------------
# Repositories
# ---------------------------------------------------------------------------

async def get_lecture_repo(db: AsyncSession = Depends(get_db)) -> SQLiteLectureRepository:
    return SQLiteLectureRepository(db)


async def get_transcript_repo(db: AsyncSession = Depends(get_db)) -> SQLiteTranscriptRepository:
    return SQLiteTranscriptRepository(db)


async def get_summary_repo(db: AsyncSession = Depends(get_db)) -> SQLiteSummaryRepository:
    return SQLiteSummaryRepository(db)


async def get_embedding_repo(db: AsyncSession = Depends(get_db)) -> SQLiteEmbeddingRepository:
    return SQLiteEmbeddingRepository(db)


# ---------------------------------------------------------------------------
# External service clients (module-level singletons, one per backend)
# ---------------------------------------------------------------------------

_ollama_llm = OllamaLLMClient()
_ollama_embed = OllamaEmbedClient()

_llamacpp_llm = LlamaCppLLMClient()
_llamacpp_embed = LlamaCppEmbedClient()


def get_llm() -> LLMService:
    backend = get_settings().backend.lower()
    if backend == "llamacpp":
        return _llamacpp_llm
    return _ollama_llm


def get_embed() -> EmbeddingService:
    backend = get_settings().backend.lower()
    if backend == "llamacpp":
        return _llamacpp_embed
    return _ollama_embed


# ---------------------------------------------------------------------------
# Application services
# ---------------------------------------------------------------------------

async def get_lecture_service(
    repo: SQLiteLectureRepository = Depends(get_lecture_repo),
) -> LectureService:
    return LectureService(repo)


async def get_summary_service(
    lecture_repo: SQLiteLectureRepository = Depends(get_lecture_repo),
    transcript_repo: SQLiteTranscriptRepository = Depends(get_transcript_repo),
    summary_repo: SQLiteSummaryRepository = Depends(get_summary_repo),
    llm: LLMService = Depends(get_llm),
) -> SummaryService:
    return SummaryService(lecture_repo, transcript_repo, summary_repo, llm)


async def get_rag_service(
    lecture_repo: SQLiteLectureRepository = Depends(get_lecture_repo),
    embedding_repo: SQLiteEmbeddingRepository = Depends(get_embedding_repo),
    embed_svc: EmbeddingService = Depends(get_embed),
    llm: LLMService = Depends(get_llm),
) -> RAGService:
    return RAGService(lecture_repo, embedding_repo, embed_svc, llm)
