"""
Qt Worker for managing the recording pipeline in a background thread.

PySide6's QThread is used so the asyncio event loop runs in a dedicated thread,
keeping the main GUI thread fully responsive.

Signals emitted to the main thread (thread-safe via Qt's signal/slot mechanism):
  - chunk_transcribed(str, int)       — text, sequence number
  - recording_error(str)              — error message
  - recording_stopped()               — capture ended cleanly
"""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from PySide6.QtCore import QThread, Signal

from lecture_llm.application.pipeline import RecordingPipeline
from lecture_llm.config import get_settings
from lecture_llm.core.domain import PipelineError, TranscriptionComplete
from lecture_llm.core.events import event_bus
from lecture_llm.infrastructure.audio.capture import FFmpegAudioCapture
from lecture_llm.infrastructure.whisper.client import WhisperCppClient

logger = logging.getLogger(__name__)


class RecordingWorker(QThread):
    """
    Runs the full recording pipeline in a background thread with its own
    asyncio event loop.
    """

    chunk_transcribed = Signal(str, int)    # (text, sequence)
    recording_error = Signal(str)
    recording_stopped = Signal()

    def __init__(self, lecture_id: UUID, parent=None) -> None:
        super().__init__(parent)
        self._lecture_id = lecture_id
        self._pipeline: RecordingPipeline | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def run(self) -> None:
        """Called in the background QThread — sets up asyncio and runs pipeline."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._run_pipeline())
        except Exception as exc:
            logger.exception("RecordingWorker fatal error")
            self.recording_error.emit(str(exc))
        finally:
            self._loop.close()
            self.recording_stopped.emit()

    async def _run_pipeline(self) -> None:
        cfg = get_settings()
        output_dir = str(cfg.paths.audio_dir / str(self._lecture_id))

        # Register event bus handlers (they emit Qt signals thread-safely).
        # Use programmatic register() — not the decorator form — so we can
        # capture self._lecture_id in the closure correctly.
        async def _on_transcription(event: TranscriptionComplete) -> None:
            if event.chunk.lecture_id == self._lecture_id:
                self.chunk_transcribed.emit(event.chunk.text, event.chunk.sequence)

        async def _on_error(event: PipelineError) -> None:
            if event.lecture_id == self._lecture_id:
                self.recording_error.emit(f"[{event.stage}] {event.message}")

        event_bus.register(TranscriptionComplete, _on_transcription)
        event_bus.register(PipelineError, _on_error)

        backend = cfg.backend.lower()
        if backend == "llamacpp":
            from lecture_llm.infrastructure.llamacpp.client import LlamaCppEmbedClient
            embed_svc = LlamaCppEmbedClient()
        else:
            from lecture_llm.infrastructure.ollama.client import OllamaEmbedClient
            embed_svc = OllamaEmbedClient()

        pipeline = RecordingPipeline(
            lecture_id=self._lecture_id,
            output_dir=output_dir,
            audio_capture=FFmpegAudioCapture(),
            transcription_svc=WhisperCppClient(),
            embedding_svc=embed_svc,
        )
        self._pipeline = pipeline
        await pipeline.start()
        await pipeline.join()

    def request_stop(self) -> None:
        """Called from the main thread — schedules pipeline.stop() on the worker loop."""
        if self._loop and self._pipeline:
            asyncio.run_coroutine_threadsafe(
                self._pipeline.stop(), self._loop
            )
