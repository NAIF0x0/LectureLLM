"""
Real-time audio -> transcription -> embedding pipeline.

Architecture:
  ┌──────────────┐   AudioChunkReady    ┌──────────────────┐
  │ AudioCapture │ ──────────────────► │ TranscriptionQ    │
  └──────────────┘                     └──────────────────┘
                                                │ TranscriptChunk
                                                ▼
                                       ┌──────────────────┐
                                       │  EmbeddingQ       │
                                       └──────────────────┘
                                                │ Embedding
                                                ▼
                                         ┌────────────┐
                                         │  SQLite DB  │
                                         └────────────┘

Each save operation uses its own short-lived session so that a single
flush error never poisons the entire recording session.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from uuid import UUID

from lecture_llm.config import get_settings
from lecture_llm.core.domain import (
    AudioChunkReady,
    ChunkStatus,
    EmbeddingComplete,
    PipelineError,
    TranscriptChunk,
    TranscriptionComplete,
)
from lecture_llm.core.events import event_bus
from lecture_llm.core.exceptions import (
    AudioCaptureError,
    EmbeddingError,
    TranscriptionError,
)
from lecture_llm.core.interfaces import (
    AudioCaptureService,
    EmbeddingService,
    TranscriptionService,
)

logger = logging.getLogger(__name__)

_SENTINEL = object()  # signals worker to stop


class RecordingPipeline:
    """
    Manages one full recording session for a single lecture.
    Lifecycle: start() → (audio chunks flow) → stop() → join()

    Sessions are created per-chunk so that a single DB error never
    poisons the entire recording session.
    """

    def __init__(
        self,
        lecture_id: UUID,
        output_dir: str,
        audio_capture: AudioCaptureService,
        transcription_svc: TranscriptionService,
        embedding_svc: EmbeddingService,
    ) -> None:
        cfg = get_settings()
        self._lecture_id = lecture_id
        self._output_dir = output_dir
        self._chunk_seconds = cfg.audio.chunk_seconds

        self._audio = audio_capture
        self._transcription = transcription_svc
        self._embedding = embedding_svc

        self._transcription_q: asyncio.Queue = asyncio.Queue(
            maxsize=cfg.app.transcription_queue_maxsize
        )
        self._embedding_q: asyncio.Queue = asyncio.Queue(
            maxsize=cfg.app.embedding_queue_maxsize
        )

        self._tasks: list[asyncio.Task] = []
        self._running = False
        self._sequence_offset: int = 0   # set in start()

    @property
    def is_running(self) -> bool:
        return self._running

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self) -> None:
        if self._running:
            raise RuntimeError("Pipeline is already running")
        self._running = True

        # Determine the starting sequence to avoid collisions with chunks
        # already saved from previous recording sessions on this lecture.
        self._sequence_offset = await self._get_sequence_offset()
        logger.info(
            "Pipeline starting for lecture %s (seq offset=%d)",
            self._lecture_id, self._sequence_offset,
        )

        self._tasks = [
            asyncio.create_task(self._transcription_worker(), name="transcription-worker"),
            asyncio.create_task(self._embedding_worker(), name="embedding-worker"),
            asyncio.create_task(self._capture_driver(), name="capture-driver"),
        ]

    async def stop(self) -> None:
        logger.info("Pipeline stop requested for lecture %s", self._lecture_id)
        await self._audio.stop_capture()

    async def join(self) -> None:
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._running = False
        logger.info("Pipeline fully stopped for lecture %s", self._lecture_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _get_sequence_offset(self) -> int:
        from lecture_llm.infrastructure.persistence.database import get_session
        from lecture_llm.infrastructure.persistence.repositories import SQLiteTranscriptRepository
        try:
            async with get_session() as session:
                repo = SQLiteTranscriptRepository(session)
                return await repo.get_next_sequence(self._lecture_id)
        except Exception as exc:
            logger.warning("Could not determine sequence offset: %s", exc)
            return 0

    # ------------------------------------------------------------------
    # Internal workers
    # ------------------------------------------------------------------

    async def _capture_driver(self) -> None:
        try:
            async for event in self._audio.start_capture(
                self._lecture_id,
                self._output_dir,
                self._chunk_seconds,
            ):
                # Apply offset so sequences continue from existing DB records
                offset_event = AudioChunkReady(
                    lecture_id=event.lecture_id,
                    sequence=event.sequence + self._sequence_offset,
                    audio_file=event.audio_file,
                    start_time=event.start_time,
                    end_time=event.end_time,
                )
                await self._transcription_q.put(offset_event)
        except AudioCaptureError as exc:
            logger.error("Audio capture error: %s", exc)
            await event_bus.publish(
                PipelineError(
                    lecture_id=self._lecture_id,
                    sequence=None,
                    stage="audio",
                    message=str(exc),
                    retriable=False,
                )
            )
        except asyncio.CancelledError:
            pass
        finally:
            await self._transcription_q.put(_SENTINEL)
            logger.debug("Capture driver done")

    async def _transcription_worker(self) -> None:
        from lecture_llm.infrastructure.persistence.database import get_session
        from lecture_llm.infrastructure.persistence.repositories import SQLiteTranscriptRepository

        while True:
            item = await self._transcription_q.get()
            if item is _SENTINEL:
                await self._embedding_q.put(_SENTINEL)
                break

            event: AudioChunkReady = item
            logger.debug("Transcription worker processing seq=%d", event.sequence)

            chunk = TranscriptChunk(
                lecture_id=event.lecture_id,
                sequence=event.sequence,
                text="",
                start_time=event.start_time,
                end_time=event.end_time,
                audio_file=event.audio_file,
                status=ChunkStatus.PENDING,
            )

            try:
                text, confidence = await self._transcription.transcribe(event.audio_file)
                chunk.text = text
                chunk.confidence = confidence
                chunk.status = ChunkStatus.TRANSCRIBED
            except TranscriptionError as exc:
                logger.error("Transcription failed for seq=%d: %s", event.sequence, exc)
                chunk.status = ChunkStatus.FAILED
                await event_bus.publish(
                    PipelineError(
                        lecture_id=self._lecture_id,
                        sequence=event.sequence,
                        stage="transcription",
                        message=str(exc),
                    )
                )

            # Each save uses its own session — an error here never affects other chunks
            try:
                async with get_session() as session:
                    repo = SQLiteTranscriptRepository(session)
                    saved_chunk = await repo.save(chunk)
                await event_bus.publish(TranscriptionComplete(chunk=saved_chunk))
                if saved_chunk.status == ChunkStatus.TRANSCRIBED:
                    await self._embedding_q.put(saved_chunk)
            except Exception as exc:
                logger.error("Failed to persist chunk seq=%d: %s", event.sequence, exc)

            # Delete the audio file after transcription to save disk space
            try:
                audio_path = Path(event.audio_file)
                if audio_path.exists():
                    audio_path.unlink()
                    logger.debug("Deleted audio chunk: %s", audio_path.name)
            except OSError as exc:
                logger.warning("Could not delete audio file %s: %s", event.audio_file, exc)

            self._transcription_q.task_done()

    async def _embedding_worker(self) -> None:
        from lecture_llm.core.domain import Embedding
        from lecture_llm.infrastructure.persistence.database import get_session
        from lecture_llm.infrastructure.persistence.repositories import (
            SQLiteEmbeddingRepository,
            SQLiteTranscriptRepository,
        )

        while True:
            item = await self._embedding_q.get()
            if item is _SENTINEL:
                break

            chunk: TranscriptChunk = item
            if not chunk.text.strip():
                self._embedding_q.task_done()
                continue

            try:
                vectors = await self._embedding.embed([chunk.text])
                vector = vectors[0]

                embedding = Embedding(
                    chunk_id=chunk.id,
                    lecture_id=chunk.lecture_id,
                    vector=vector,
                    model_used=self._embedding.model_name,
                    dimensions=len(vector),
                )

                async with get_session() as session:
                    emb_repo = SQLiteEmbeddingRepository(session)
                    saved_emb = await emb_repo.save(embedding)

                    # Update chunk status in same session
                    chunk.status = ChunkStatus.EMBEDDED
                    tr_repo = SQLiteTranscriptRepository(session)
                    await tr_repo.update(chunk)

                await event_bus.publish(EmbeddingComplete(embedding=saved_emb))
                logger.debug("Embedded chunk %s (dim=%d)", chunk.id, len(vector))

            except EmbeddingError as exc:
                logger.warning("Embedding failed for chunk %s: %s", chunk.id, exc)
                await event_bus.publish(
                    PipelineError(
                        lecture_id=self._lecture_id,
                        sequence=chunk.sequence,
                        stage="embedding",
                        message=str(exc),
                    )
                )
            except Exception as exc:
                logger.error("Unexpected embedding error for chunk %s: %s", chunk.id, exc)

            self._embedding_q.task_done()
