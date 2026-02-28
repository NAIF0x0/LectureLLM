"""Unit tests for pure domain models — no I/O, no mocking needed."""

from __future__ import annotations

import pytest
from uuid import uuid4

from lecture_llm.core.domain import (
    Lecture,
    LectureStatus,
    TranscriptChunk,
    ChunkStatus,
    Summary,
    SummaryType,
)


class TestLecture:
    def test_default_status_is_idle(self):
        lecture = Lecture(title="Test Lecture")
        assert lecture.status == LectureStatus.IDLE

    def test_duration_none_when_not_started(self):
        lecture = Lecture(title="Test Lecture")
        assert lecture.duration_seconds is None

    def test_duration_calculated(self):
        from datetime import datetime, timedelta

        start = datetime(2024, 1, 1, 10, 0, 0)
        end = start + timedelta(minutes=90)
        lecture = Lecture(title="Test", started_at=start, ended_at=end)
        assert lecture.duration_seconds == 90 * 60

    def test_uuid_auto_generated(self):
        l1 = Lecture(title="L1")
        l2 = Lecture(title="L2")
        assert l1.id != l2.id


class TestTranscriptChunk:
    def test_duration(self):
        chunk = TranscriptChunk(
            lecture_id=uuid4(),
            sequence=0,
            text="Hello",
            start_time=0.0,
            end_time=20.0,
        )
        assert chunk.duration == 20.0

    def test_default_status_pending(self):
        chunk = TranscriptChunk(
            lecture_id=uuid4(),
            sequence=0,
            text="text",
            start_time=0,
            end_time=20,
        )
        assert chunk.status == ChunkStatus.PENDING


class TestEventBus:
    @pytest.mark.asyncio
    async def test_publish_calls_handler(self):
        from lecture_llm.core.events import EventBus
        from dataclasses import dataclass

        bus = EventBus()
        received = []

        @bus.subscribe(Lecture)
        async def handler(event: Lecture) -> None:
            received.append(event)

        lecture = Lecture(title="test")
        await bus.publish(lecture)
        assert len(received) == 1
        assert received[0] is lecture

    @pytest.mark.asyncio
    async def test_handler_exception_does_not_propagate(self):
        from lecture_llm.core.events import EventBus

        bus = EventBus()

        @bus.subscribe(Lecture)
        async def bad_handler(event: Lecture) -> None:
            raise RuntimeError("oops")

        # Should NOT raise
        await bus.publish(Lecture(title="test"))
