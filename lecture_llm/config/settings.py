"""
Central configuration — all tuneable values live here.
Uses pydantic-settings so values can be overridden via env vars or a .env file.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DATA_DIR = Path(os.environ.get("LECTURE_LLM_DATA_DIR", _PROJECT_ROOT / "data"))


class PathSettings(BaseSettings):
    data_dir: Path = _DATA_DIR
    db_path: Path = _DATA_DIR / "lecture_llm.db"
    audio_dir: Path = _DATA_DIR / "audio"
    models_dir: Path = _DATA_DIR / "models"
    logs_dir: Path = _DATA_DIR / "logs"

    # Use the multilingual model (no .en suffix) to support Arabic and other languages.
    # Download: bash models/download-ggml-model.sh base
    whisper_model_path: Path = _DATA_DIR / "models" / "ggml-base.bin"
    whisper_executable: Path = Path("whisper-cli")  # must be on PATH or absolute

    def create_dirs(self) -> None:
        for field_name in ("data_dir", "audio_dir", "models_dir", "logs_dir"):
            getattr(self, field_name).mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Audio capture
# ---------------------------------------------------------------------------

class AudioSettings(BaseSettings):
    ffmpeg_executable: str = "ffmpeg"
    # Windows dshow device name (bare name, without "audio=" prefix).
    # Leave empty to auto-detect the first available capture device.
    # Example: LECTURE_LLM__AUDIO__INPUT_DEVICE=Voicemeeter Out B1 (VB-Audio Voicemeeter VAIO)
    input_device: str = ""
    sample_rate: int = 16_000          # Hz — whisper.cpp expects 16 kHz
    channels: int = 1                   # mono
    format: str = "wav"
    chunk_seconds: int = 20            # duration of each audio segment
    # extra ffmpeg flags for advanced setups (JSON array of strings)
    extra_ffmpeg_flags: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Whisper
# ---------------------------------------------------------------------------

class WhisperSettings(BaseSettings):
    # faster-whisper model size. Options (small→fast, large→accurate):
    #   tiny | base | small | medium | large-v2 | large-v3
    # The model is auto-downloaded from HuggingFace on first use.
    # Override via env var: LECTURE_LLM__WHISPER__MODEL_SIZE=medium
    model_size: str = "large-v3"

    # "auto" = let Whisper detect the language automatically.
    # Set to a BCP-47 code to force a language: "ar", "en", "fr", etc.
    language: str = "auto"
    n_threads: int = 4
    beam_size: int = 5
    best_of: int = 5
    word_timestamps: bool = True       # enables chunk-level timing
    translate: bool = False            # translate to English
    timeout_seconds: int = 300         # per-chunk timeout (large-v3 needs more time on CPU)


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------

class OllamaSettings(BaseSettings):
    base_url: str = "http://localhost:11434"
    chat_model: str = "gpt-oss:20b"
    embedding_model: str = "nomic-embed-text"
    request_timeout: float = 120.0
    max_retries: int = 3
    # RAG
    rag_top_k: int = 5
    rag_max_context_tokens: int = 3_000
    rag_temperature: float = 0.3


# ---------------------------------------------------------------------------
# llama.cpp server (OpenAI-compatible)
# ---------------------------------------------------------------------------

class LlamaCppSettings(BaseSettings):
    # llama.cpp server default port is 8080; can also run on 11434 if configured.
    base_url: str = "http://localhost:8080"
    # Model name is sent in the request but llama-server ignores it (single loaded model).
    # Set to something meaningful for logging.
    chat_model: str = "llama.cpp"
    # For embeddings llama-server must be started with --embedding flag.
    embedding_model: str = "llama.cpp"
    request_timeout: float = 120.0
    max_retries: int = 3
    # RAG (shared budget)
    rag_top_k: int = 5
    rag_max_context_tokens: int = 3_000
    rag_temperature: float = 0.3


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

class AppSettings(BaseSettings):
    app_name: str = "Lecture LLM"
    version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"

    # Internal FastAPI server (localhost only)
    api_host: str = "127.0.0.1"
    api_port: int = 8765

    # Queue sizes
    transcription_queue_maxsize: int = 50
    embedding_queue_maxsize: int = 200

    # How many embedding workers run concurrently
    embedding_workers: int = 2


# ---------------------------------------------------------------------------
# Composite settings object
# ---------------------------------------------------------------------------

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM backend: "ollama" | "llamacpp"
    # Override via: LECTURE_LLM__BACKEND=llamacpp
    backend: str = "ollama"

    paths: PathSettings = Field(default_factory=PathSettings)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    whisper: WhisperSettings = Field(default_factory=WhisperSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    llamacpp: LlamaCppSettings = Field(default_factory=LlamaCppSettings)
    app: AppSettings = Field(default_factory=AppSettings)

    def bootstrap(self) -> None:
        """Create required directories and validate critical paths."""
        self.paths.create_dirs()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.bootstrap()
    return s
