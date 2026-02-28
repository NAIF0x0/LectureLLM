"""
RAG (Retrieval-Augmented Generation) Service.

Pipeline:
  1. Embed the user query.
  2. Top-k similarity search over stored embeddings.
  3. Build a grounded prompt with retrieved context.
  4. Call the Ollama chat model.
  5. Return the answer + provenance (which chunks were used).
"""

from __future__ import annotations

import logging
from uuid import UUID

from lecture_llm.config import get_settings
from lecture_llm.core.domain import RAGResponse, SearchQuery, SearchResult
from lecture_llm.core.exceptions import (
    OllamaUnavailableError,
    RAGError,
    SearchError,
)
from lecture_llm.core.interfaces import (
    EmbeddingRepository,
    EmbeddingService,
    LectureRepository,
    LLMService,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# RAG prompt template
# ---------------------------------------------------------------------------

_RAG_SYSTEM = (
    "You are a knowledgeable study assistant with access to lecture transcripts. "
    "Answer the student's question using ONLY the provided context excerpts. "
    "If the context does not contain enough information, say so clearly. "
    "Always cite the time range of the excerpt you used (e.g., '[12:30 - 14:50]')."
)

_RAG_PROMPT_TEMPLATE = """\
You have the following excerpts from lecture transcripts:

{context_block}

---

Student question: {question}

Answer the question thoroughly based on the excerpts above. \
If the answer is not found in the excerpts, say: \
"I couldn't find this in the lecture transcripts."
"""

_GENERAL_SYSTEM = (
    "You are a knowledgeable AI study assistant. "
    "Answer the student's question using your general knowledge. "
    "Be accurate, clear, and helpful."
)

_GENERAL_PROMPT_TEMPLATE = """\
The student asked the following question. \
No relevant content was found in their lecture transcripts, \
so answer from your general knowledge.

Student question: {question}
"""

_CONTEXT_ITEM_TEMPLATE = (
    "[Excerpt {rank} | Lecture: {lecture_title} | Time: {start:.0f}s–{end:.0f}s "
    "| Relevance: {score:.2%}]\n{text}"
)


class RAGService:
    def __init__(
        self,
        lecture_repo: LectureRepository,
        embedding_repo: EmbeddingRepository,
        embedding_svc: EmbeddingService,
        llm: LLMService,
    ) -> None:
        self._lectures = lecture_repo
        self._emb_repo = embedding_repo
        self._emb_svc = embedding_svc
        self._llm = llm

    async def query(
        self,
        query_text: str,
        lecture_id: UUID | None = None,
        top_k: int | None = None,
    ) -> RAGResponse:
        settings = get_settings()
        backend = settings.backend.lower()
        cfg = settings.llamacpp if backend == "llamacpp" else settings.ollama
        k = top_k or cfg.rag_top_k

        # 1. Embed the query
        try:
            vectors = await self._emb_svc.embed([query_text])
            query_vector = vectors[0]
        except Exception as exc:
            raise SearchError(f"Failed to embed query: {exc}") from exc

        # 2. Similarity search
        try:
            results = await self._emb_repo.similarity_search(
                query_vector=query_vector,
                lecture_id=lecture_id,
                top_k=k,
            )
        except Exception as exc:
            raise SearchError(f"Similarity search failed: {exc}") from exc

        # 3. Check LLM availability before doing any more work
        if not await self._llm.is_available():
            raise OllamaUnavailableError(
                "LLM backend is not running. "
                "For Ollama: ollama serve  |  For llama.cpp: llama-server --port 8080"
            )

        search_query = SearchQuery(
            query_text=query_text,
            lecture_id=lecture_id,
            top_k=k,
        )

        if not results:
            # No lecture content found — fall back to general AI knowledge
            logger.info("No lecture embeddings found for query; falling back to general knowledge")
            prompt = _GENERAL_PROMPT_TEMPLATE.format(question=query_text)
            try:
                answer, prompt_tokens, completion_tokens = await self._llm.chat(
                    prompt=prompt,
                    system=_GENERAL_SYSTEM,
                    temperature=cfg.rag_temperature,
                )
            except OllamaUnavailableError:
                raise
            except Exception as exc:
                raise RAGError(f"LLM call failed: {exc}") from exc

            return RAGResponse(
                query=search_query,
                retrieved_chunks=[],
                answer=answer,
                model_used=cfg.chat_model,
                grounded_in_lectures=False,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )

        # 4. Enrich results with lecture titles
        search_results: list[SearchResult] = []
        for rank, (chunk, score) in enumerate(results, start=1):
            lecture = await self._lectures.get_by_id(chunk.lecture_id)
            title = lecture.title if lecture else "Unknown"
            search_results.append(
                SearchResult(
                    chunk=chunk,
                    lecture_title=title,
                    similarity_score=score,
                    rank=rank,
                )
            )

        # 5. Build grounded prompt with context
        context_parts: list[str] = []
        for sr in search_results:
            context_parts.append(
                _CONTEXT_ITEM_TEMPLATE.format(
                    rank=sr.rank,
                    lecture_title=sr.lecture_title,
                    start=sr.chunk.start_time,
                    end=sr.chunk.end_time,
                    score=sr.similarity_score,
                    text=sr.chunk.text,
                )
            )
        context_block = "\n\n".join(context_parts)
        prompt = _RAG_PROMPT_TEMPLATE.format(
            context_block=context_block,
            question=query_text,
        )

        # 6. Call LLM with lecture context
        try:
            answer, prompt_tokens, completion_tokens = await self._llm.chat(
                prompt=prompt,
                system=_RAG_SYSTEM,
                temperature=cfg.rag_temperature,
            )
        except OllamaUnavailableError:
            raise
        except Exception as exc:
            raise RAGError(f"LLM call failed: {exc}") from exc

        logger.info(
            "RAG query answered from lectures: %d chunks, %d answer chars",
            len(search_results), len(answer),
        )

        return RAGResponse(
            query=search_query,
            retrieved_chunks=search_results,
            answer=answer,
            model_used=cfg.chat_model,
            grounded_in_lectures=True,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
