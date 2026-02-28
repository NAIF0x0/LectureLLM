"""Lecture CRUD + recording control endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from lecture_llm.api.deps import get_lecture_service
from lecture_llm.api.schemas import (
    CreateLectureRequest,
    LectureListResponse,
    LectureResponse,
    StartRecordingResponse,
    StopRecordingResponse,
    UpdateNotesRequest,
)
from lecture_llm.application.lecture_service import LectureService
from lecture_llm.core.domain import LectureStatus
from lecture_llm.core.exceptions import (
    InvalidLectureStateError,
    LectureNotFoundError,
)

router = APIRouter(prefix="/lectures", tags=["lectures"])


@router.post("/", response_model=LectureResponse, status_code=status.HTTP_201_CREATED)
async def create_lecture(
    body: CreateLectureRequest,
    svc: LectureService = Depends(get_lecture_service),
) -> LectureResponse:
    lecture = await svc.create_lecture(title=body.title, subject=body.subject)
    return LectureResponse.model_validate(lecture, from_attributes=True)


@router.get("/", response_model=LectureListResponse)
async def list_lectures(
    limit: int = 50,
    offset: int = 0,
    svc: LectureService = Depends(get_lecture_service),
) -> LectureListResponse:
    lectures = await svc.list_lectures(limit=limit, offset=offset)
    items = [LectureResponse.model_validate(l, from_attributes=True) for l in lectures]
    return LectureListResponse(items=items, total=len(items))


@router.get("/{lecture_id}", response_model=LectureResponse)
async def get_lecture(
    lecture_id: UUID,
    svc: LectureService = Depends(get_lecture_service),
) -> LectureResponse:
    try:
        lecture = await svc.get_lecture(lecture_id)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return LectureResponse.model_validate(lecture, from_attributes=True)


@router.patch("/{lecture_id}/notes", response_model=LectureResponse)
async def update_notes(
    lecture_id: UUID,
    body: UpdateNotesRequest,
    svc: LectureService = Depends(get_lecture_service),
) -> LectureResponse:
    try:
        lecture = await svc.update_notes(lecture_id, body.notes)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return LectureResponse.model_validate(lecture, from_attributes=True)


@router.delete("/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lecture(
    lecture_id: UUID,
    svc: LectureService = Depends(get_lecture_service),
) -> None:
    try:
        await svc.delete_lecture(lecture_id)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{lecture_id}/start", response_model=StartRecordingResponse)
async def start_recording(
    lecture_id: UUID,
    svc: LectureService = Depends(get_lecture_service),
) -> StartRecordingResponse:
    try:
        lecture = await svc.start_recording(lecture_id)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InvalidLectureStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return StartRecordingResponse(
        lecture_id=lecture.id,
        status=lecture.status,
        message="Recording started",
    )


@router.post("/{lecture_id}/stop", response_model=StopRecordingResponse)
async def stop_recording(
    lecture_id: UUID,
    svc: LectureService = Depends(get_lecture_service),
) -> StopRecordingResponse:
    try:
        lecture = await svc.stop_recording(lecture_id)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InvalidLectureStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return StopRecordingResponse(
        lecture_id=lecture.id,
        status=lecture.status,
        message="Recording stopped. Processing transcription…",
    )


@router.post("/{lecture_id}/finish", response_model=LectureResponse)
async def finish_recording(
    lecture_id: UUID,
    svc: LectureService = Depends(get_lecture_service),
) -> LectureResponse:
    """
    Called by the GUI worker after the pipeline has fully drained (all transcription
    and embedding complete). Moves the lecture from RECORDING or PROCESSING → READY.
    Idempotent: already-READY lectures are returned unchanged.
    """
    try:
        lecture = await svc.get_lecture(lecture_id)
    except LectureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    if lecture.status in (LectureStatus.RECORDING, LectureStatus.PROCESSING):
        lecture = await svc.mark_ready(lecture_id)

    return LectureResponse.model_validate(lecture, from_attributes=True)
