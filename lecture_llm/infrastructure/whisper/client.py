"""
Transcription adapter using faster-whisper (pure Python, no external binary).

faster-whisper is a Python wrapper around CTranslate2 that runs Whisper models
locally and efficiently. It is compatible with the same GGML models used by
whisper.cpp, but downloads its own CTranslate2-format models automatically
from Hugging Face on first use.

Model is loaded once and cached in memory for the lifetime of the process.
Transcribe() runs in a thread-pool executor to avoid blocking the event loop.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from lecture_llm.config import get_settings
from lecture_llm.core.exceptions import TranscriptionError

logger = logging.getLogger(__name__)

# Module-level model cache — loaded once, reused across chunks.
_model = None
_model_size: str = ""


def _get_model():
    """Load (or return cached) faster-whisper model."""
    global _model, _model_size

    cfg = get_settings()
    size = cfg.whisper.model_size

    if _model is None or size != _model_size:
        from faster_whisper import WhisperModel

        logger.info("Loading faster-whisper model: %s (compute_type=int8)", size)
        _model = WhisperModel(
            size,
            device="cpu",
            compute_type="int8",          # fast & memory-efficient on CPU
            cpu_threads=cfg.whisper.n_threads,
            download_root=str(cfg.paths.models_dir / "faster-whisper"),
        )
        _model_size = size
        logger.info("faster-whisper model loaded.")

    return _model



class WhisperCppClient:
    """
    Transcription service backed by faster-whisper.
    Named WhisperCppClient for interface compatibility (the protocol name hasn't changed).
    """

    async def transcribe(self, audio_file: str) -> tuple[str, float | None]:
        """
        Transcribe audio_file and return (text, avg_confidence_or_None).
        Raises TranscriptionError on failure.
        """
        cfg = get_settings().whisper
        loop = asyncio.get_event_loop()

        try:
            text, confidence = await asyncio.wait_for(
                loop.run_in_executor(None, self._run_transcription, audio_file, cfg),
                timeout=float(get_settings().whisper.timeout_seconds),
            )
        except asyncio.TimeoutError:
            raise TranscriptionError(
                f"Transcription timed out after {cfg.timeout_seconds}s on: {audio_file}"
            )
        except TranscriptionError:
            raise
        except Exception as exc:
            raise TranscriptionError(f"Transcription failed: {exc}") from exc

        logger.info("Transcribed %s → %d chars", Path(audio_file).name, len(text))
        return text, confidence

    @staticmethod
    def _run_transcription(audio_file: str, cfg) -> tuple[str, float | None]:
        """Blocking — runs in thread-pool executor."""
        import numpy as np
        from faster_whisper.audio import decode_audio

        model = _get_model()
        language = cfg.language if cfg.language and cfg.language.lower() != "auto" else None

        # decode_audio converts any WAV (any rate, any channels) to 16 kHz mono float32.
        audio = decode_audio(audio_file)   # np.ndarray, dtype=float32, shape=(N,)

        # Normalize to -3 dBFS so low-volume captures aren't ignored by Whisper.
        peak = np.abs(audio).max()
        if peak > 1e-6:
            audio = audio / peak * 0.7

        segments, info = model.transcribe(
            audio,
            language=language,
            beam_size=cfg.beam_size,
            best_of=cfg.best_of,
            word_timestamps=cfg.word_timestamps,
            task="translate" if cfg.translate else "transcribe",
            vad_filter=False,
        )

        # Only reject when the model has almost zero language confidence —
        # that means it heard nothing recognisable at all.
        if info.language_probability < 0.15:
            logger.debug(
                "Skipping chunk: near-zero language confidence (lang=%s prob=%.2f)",
                info.language, info.language_probability,
            )
            return "", None

        parts: list[str] = []
        total_prob = 0.0
        count = 0
        for seg in segments:
            # Skip segments the model is confident contain no speech
            if seg.no_speech_prob > 0.7:
                continue
            # Skip extreme hallucinations (model very uncertain)
            if seg.avg_logprob is not None and seg.avg_logprob < -1.5:
                continue
            if seg.text.strip():
                parts.append(seg.text.strip())
            if seg.avg_logprob:
                total_prob += seg.avg_logprob
                count += 1

        text = " ".join(parts)
        avg_confidence = (total_prob / count) if count else None
        return text, avg_confidence

    @property
    def model_name(self) -> str:
        return get_settings().whisper.model_size
