"""
LectureService — CRUD use cases for lectures.
No infrastructure knowledge; depends only on domain + repository interfaces.
"""

from __future__ import annotations

import logging
from datetime import datetime
from uuid import UUID

from lecture_llm.core.domain import Lecture, LectureStatus
from lecture_llm.core.exceptions import InvalidLectureStateError, LectureNotFoundError
from lecture_llm.core.interfaces import LectureRepository

logger = logging.getLogger(__name__)


class LectureService:
    def __init__(self, lecture_repo: LectureRepository) -> None:
        self._repo = lecture_repo

    async def create_lecture(self, title: str, subject: str | None = None) -> Lecture:
        lecture = Lecture(title=title, subject=subject)
        saved = await self._repo.save(lecture)
        logger.info("Created lecture: %s (%s)", saved.title, saved.id)
        return saved

    async def get_lecture(self, lecture_id: UUID) -> Lecture:
        lecture = await self._repo.get_by_id(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)
        return lecture

    async def list_lectures(self, limit: int = 100, offset: int = 0) -> list[Lecture]:
        return await self._repo.list_all(limit=limit, offset=offset)

    async def start_recording(self, lecture_id: UUID) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        if lecture.status == LectureStatus.RECORDING:
            raise InvalidLectureStateError(lecture_id, lecture.status.value, "!= recording")
        lecture.status = LectureStatus.RECORDING
        lecture.started_at = datetime.utcnow()
        lecture.updated_at = datetime.utcnow()
        return await self._repo.update(lecture)

    async def stop_recording(self, lecture_id: UUID) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        if lecture.status != LectureStatus.RECORDING:
            raise InvalidLectureStateError(
                lecture_id, lecture.status.value, LectureStatus.RECORDING.value
            )
        lecture.status = LectureStatus.PROCESSING
        lecture.ended_at = datetime.utcnow()
        lecture.updated_at = datetime.utcnow()
        return await self._repo.update(lecture)

    async def mark_ready(self, lecture_id: UUID) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        lecture.status = LectureStatus.READY
        lecture.updated_at = datetime.utcnow()
        return await self._repo.update(lecture)

    async def mark_error(self, lecture_id: UUID) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        lecture.status = LectureStatus.ERROR
        lecture.updated_at = datetime.utcnow()
        return await self._repo.update(lecture)

    async def update_notes(self, lecture_id: UUID, notes: str) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        lecture.notes = notes
        lecture.updated_at = datetime.utcnow()
        return await self._repo.update(lecture)

    async def delete_lecture(self, lecture_id: UUID) -> None:
        await self.get_lecture(lecture_id)  # raises if not found
        await self._repo.delete(lecture_id)
        logger.info("Deleted lecture %s", lecture_id)
