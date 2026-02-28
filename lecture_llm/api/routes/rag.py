"""RAG query endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from lecture_llm.api.deps import get_rag_service
from lecture_llm.api.schemas import RAGQueryRequest, RAGQueryResponse, SearchResultItem
from lecture_llm.application.rag_service import RAGService
from lecture_llm.core.exceptions import OllamaUnavailableError, RAGError, SearchError

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/query", response_model=RAGQueryResponse)
async def rag_query(
    body: RAGQueryRequest,
    svc: RAGService = Depends(get_rag_service),
) -> RAGQueryResponse:
    try:
        result = await svc.query(
            query_text=body.query,
            lecture_id=body.lecture_id,
            top_k=body.top_k,
        )
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except (RAGError, SearchError) as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    sources = [
        SearchResultItem(
            chunk_id=sr.chunk.id,
            lecture_id=sr.chunk.lecture_id,
            lecture_title=sr.lecture_title,
            text=sr.chunk.text,
            start_time=sr.chunk.start_time,
            end_time=sr.chunk.end_time,
            similarity_score=sr.similarity_score,
            rank=sr.rank,
        )
        for sr in result.retrieved_chunks
    ]

    return RAGQueryResponse(
        query=result.query.query_text,
        answer=result.answer,
        sources=sources,
        model_used=result.model_used,
        grounded_in_lectures=result.grounded_in_lectures,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
    )
