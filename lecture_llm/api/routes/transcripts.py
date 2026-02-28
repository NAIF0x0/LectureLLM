"""Transcript + Summary endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from lecture_llm.api.deps import get_summary_service, get_transcript_repo
from lecture_llm.api.schemas import (
    GenerateSummaryRequest,
    SummaryResponse,
    TranscriptResponse,
)
from lecture_llm.application.summary_service import SummaryService
from lecture_llm.core.exceptions import (
    LectureNotFoundError,
    ModelNotFoundError,
    OllamaUnavailableError,
    SummaryGenerationError,
)
from lecture_llm.infrastructure.persistence.repositories import SQLiteTranscriptRepository

router = APIRouter(prefix="/lectures", tags=["transcripts"])


@router.get("/{lecture_id}/transcript", response_model=TranscriptResponse)
async def get_transcript(
    lecture_id: UUID,
    repo: SQLiteTranscriptRepository = Depends(get_transcript_repo),
) -> TranscriptResponse:
    chunks = await repo.get_by_lecture(lecture_id)
    full_text = "\n\n".join(c.text for c in chunks if c.text)
    from lecture_llm.api.schemas import TranscriptChunkResponse
    return TranscriptResponse(
        lecture_id=lecture_id,
        chunks=[TranscriptChunkResponse.model_validate(c, from_attributes=True) for c in chunks],
        full_text=full_text,
    )


@router.post("/{lecture_id}/summaries", response_model=SummaryResponse, status_code=201)
async def generate_summary(
    lecture_id: UUID,
    body: GenerateSummaryRequest,
    svc: SummaryService = Depends(get_summary_service),
) -> SummaryResponse:
    try:
        summary = await svc.generate_summary(lecture_id, body.summary_type)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except OllamaUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except SummaryGenerationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return SummaryResponse.model_validate(summary, from_attributes=True)


@router.get("/{lecture_id}/summaries", response_model=list[SummaryResponse])
async def list_summaries(
    lecture_id: UUID,
    svc: SummaryService = Depends(get_summary_service),
) -> list[SummaryResponse]:
    summaries = await svc.get_summaries(lecture_id)
    return [SummaryResponse.model_validate(s, from_attributes=True) for s in summaries]
