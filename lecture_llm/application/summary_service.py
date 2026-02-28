"""
SummaryService — generates structured lecture summaries via Ollama.
"""

from __future__ import annotations

import logging
from uuid import UUID

from lecture_llm.config import get_settings
from lecture_llm.core.domain import Summary, SummaryType
from lecture_llm.core.exceptions import (
    LectureNotFoundError,
    OllamaUnavailableError,
    SummaryGenerationError,
)
from lecture_llm.core.interfaces import (
    LectureRepository,
    LLMService,
    SummaryRepository,
    TranscriptRepository,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = (
    "You are an expert academic note-taker and study assistant. "
    "You receive raw lecture transcripts and produce high-quality structured notes. "
    "Be concise, accurate, and preserve all key concepts."
)

_TEMPLATES: dict[SummaryType, str] = {
    SummaryType.BRIEF: (
        "Summarize the following lecture transcript in 3-5 sentences. "
        "Capture only the most important ideas.\n\n"
        "TRANSCRIPT:\n{transcript}"
    ),
    SummaryType.DETAILED: (
        "Produce a detailed summary of the following lecture transcript. "
        "Include: main topics, key concepts, important definitions, examples, "
        "and any formulas or theorems mentioned. "
        "Use clear section headings.\n\n"
        "TRANSCRIPT:\n{transcript}"
    ),
    SummaryType.BULLET_POINTS: (
        "Convert the following lecture transcript into organized bullet-point notes. "
        "Group related points under descriptive headings. "
        "Use sub-bullets for supporting details.\n\n"
        "TRANSCRIPT:\n{transcript}"
    ),
    SummaryType.STUDY_GUIDE: (
        "Create a comprehensive study guide from the following lecture transcript. "
        "Include:\n"
        "1. Key Terms & Definitions\n"
        "2. Core Concepts (with explanations)\n"
        "3. Important Formulas or Theorems\n"
        "4. Likely Exam Topics\n"
        "5. Review Questions (with answers)\n\n"
        "TRANSCRIPT:\n{transcript}"
    ),
}


class SummaryService:
    def __init__(
        self,
        lecture_repo: LectureRepository,
        transcript_repo: TranscriptRepository,
        summary_repo: SummaryRepository,
        llm: LLMService,
    ) -> None:
        self._lectures = lecture_repo
        self._transcripts = transcript_repo
        self._summaries = summary_repo
        self._llm = llm

    async def generate_summary(
        self,
        lecture_id: UUID,
        summary_type: SummaryType = SummaryType.DETAILED,
    ) -> Summary:
        # Verify lecture exists
        lecture = await self._lectures.get_by_id(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        # Collect full transcript text
        transcript = await self._transcripts.get_full_transcript(lecture_id)
        if not transcript.strip():
            raise SummaryGenerationError(
                f"Lecture {lecture_id} has no transcript content to summarize"
            )

        settings = get_settings()
        backend = settings.backend.lower()
        cfg = settings.llamacpp if backend == "llamacpp" else settings.ollama

        # Truncate transcript if needed to stay within token budget
        max_chars = cfg.rag_max_context_tokens * 4  # rough char estimate
        if len(transcript) > max_chars:
            logger.warning(
                "Transcript too long (%d chars), truncating to %d", len(transcript), max_chars
            )
            transcript = transcript[:max_chars] + "\n... [truncated]"

        template = _TEMPLATES[summary_type]
        prompt = template.format(transcript=transcript)

        if not await self._llm.is_available():
            raise OllamaUnavailableError(
                "LLM backend is not running. "
                "For Ollama: ollama serve  |  For llama.cpp: llama-server --port 8080"
            )

        try:
            text, prompt_tokens, completion_tokens = await self._llm.chat(
                prompt=prompt,
                system=_SYSTEM_PROMPT,
                temperature=0.3,
            )
        except OllamaUnavailableError:
            raise
        except Exception as exc:
            raise SummaryGenerationError(f"LLM call failed: {exc}") from exc

        summary = Summary(
            lecture_id=lecture_id,
            summary_type=summary_type,
            content=text,
            model_used=cfg.chat_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        saved = await self._summaries.save(summary)
        logger.info(
            "Generated %s summary for lecture %s (%d chars)",
            summary_type.value, lecture_id, len(text)
        )
        return saved

    async def get_summaries(
        self,
        lecture_id: UUID,
        summary_type: SummaryType | None = None,
    ) -> list[Summary]:
        return await self._summaries.get_by_lecture(lecture_id, summary_type)
