"""Domain-level exceptions — no dependency on external libraries."""

from __future__ import annotations

from uuid import UUID


class LectureLLMError(Exception):
    """Base exception for all application errors."""


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class LectureNotFoundError(LectureLLMError):
    def __init__(self, lecture_id: UUID) -> None:
        super().__init__(f"Lecture not found: {lecture_id}")
        self.lecture_id = lecture_id


class ChunkNotFoundError(LectureLLMError):
    def __init__(self, chunk_id: UUID) -> None:
        super().__init__(f"Transcript chunk not found: {chunk_id}")
        self.chunk_id = chunk_id


class LectureAlreadyRecordingError(LectureLLMError):
    def __init__(self, lecture_id: UUID) -> None:
        super().__init__(f"Lecture {lecture_id} is already in RECORDING state")
        self.lecture_id = lecture_id


class InvalidLectureStateError(LectureLLMError):
    def __init__(self, lecture_id: UUID, current: str, expected: str) -> None:
        super().__init__(
            f"Lecture {lecture_id} is in state '{current}', expected '{expected}'"
        )


# ---------------------------------------------------------------------------
# Infrastructure errors
# ---------------------------------------------------------------------------

class AudioCaptureError(LectureLLMError):
    """Raised when FFmpeg fails to start or crashes mid-recording."""


class TranscriptionError(LectureLLMError):
    """Raised when whisper.cpp returns a non-zero exit code."""


class EmbeddingError(LectureLLMError):
    """Raised when the embedding model call fails."""


class OllamaUnavailableError(LectureLLMError):
    """Raised when Ollama is not reachable."""


class ModelNotFoundError(LectureLLMError):
    """Raised when the requested Ollama model is not pulled."""
    def __init__(self, model: str) -> None:
        super().__init__(f"Ollama model not found: '{model}'. Run: ollama pull {model}")
        self.model = model


class WhisperExecutableNotFoundError(TranscriptionError):
    """Raised when whisper-cli binary cannot be found on PATH."""
    def __init__(self, executable: str) -> None:
        super().__init__(
            f"whisper.cpp executable not found: '{executable}'. "
            "Download whisper.cpp from https://github.com/ggerganov/whisper.cpp/releases "
            "and place whisper-cli.exe on your PATH."
        )
        self.executable = executable


# ---------------------------------------------------------------------------
# Application errors
# ---------------------------------------------------------------------------

class RAGError(LectureLLMError):
    """Raised when the RAG pipeline fails end-to-end."""


class SearchError(LectureLLMError):
    """Raised when semantic search encounters an irrecoverable error."""


class SummaryGenerationError(LectureLLMError):
    """Raised when summary generation fails."""
