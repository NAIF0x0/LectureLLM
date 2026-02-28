"""
Ollama HTTP client.

Provides two interfaces:
  - OllamaLLMClient   → implements LLMService (chat completions)
  - OllamaEmbedClient → implements EmbeddingService (text embeddings)

Uses httpx async client with automatic retry and graceful degradation
when Ollama is offline.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from lecture_llm.config import get_settings
from lecture_llm.core.exceptions import (
    EmbeddingError,
    ModelNotFoundError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

_NETWORK_ERRORS = (
    httpx.ConnectError,
    httpx.TimeoutException,
    httpx.RemoteProtocolError,
)


def _make_client() -> httpx.AsyncClient:
    cfg = get_settings().ollama
    return httpx.AsyncClient(
        base_url=cfg.base_url,
        timeout=httpx.Timeout(cfg.request_timeout),
        headers={"Content-Type": "application/json"},
    )


# ---------------------------------------------------------------------------
# LLM Chat client
# ---------------------------------------------------------------------------

class OllamaLLMClient:
    """Implements LLMService — chat completions via Ollama /api/chat."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = _make_client()
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def is_available(self) -> bool:
        try:
            resp = await self._get_client().get("/api/tags", timeout=5.0)
            return resp.status_code == 200
        except Exception:
            return False

    @retry(
        retry=retry_if_exception_type(_NETWORK_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def chat(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
    ) -> tuple[str, int | None, int | None]:
        """
        Send a chat request to Ollama.
        Returns (response_text, prompt_tokens, completion_tokens).
        """
        cfg = get_settings().ollama
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": cfg.chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }

        try:
            resp = await self._get_client().post("/api/chat", json=payload)
        except _NETWORK_ERRORS as exc:
            raise OllamaUnavailableError(
                f"Cannot reach Ollama at {cfg.base_url}: {exc}"
            ) from exc

        if resp.status_code == 404:
            raise ModelNotFoundError(cfg.chat_model)
        if resp.status_code != 200:
            raise OllamaUnavailableError(
                f"Ollama /api/chat returned {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        text: str = data.get("message", {}).get("content", "")
        usage = data.get("eval_count"), data.get("prompt_eval_count")
        prompt_tokens: int | None = usage[1]
        completion_tokens: int | None = usage[0]

        logger.debug(
            "Chat response: %d chars (pt=%s, ct=%s)",
            len(text), prompt_tokens, completion_tokens,
        )
        return text, prompt_tokens, completion_tokens


# ---------------------------------------------------------------------------
# Embedding client
# ---------------------------------------------------------------------------

class OllamaEmbedClient:
    """Implements EmbeddingService — text embeddings via Ollama /api/embed."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._dim: int | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = _make_client()
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    @property
    def model_name(self) -> str:
        return get_settings().ollama.embedding_model

    @property
    def dimensions(self) -> int:
        # nomic-embed-text → 768; mxbai-embed-large → 1024
        # We probe on first embed call and cache the result.
        return self._dim or 0

    @retry(
        retry=retry_if_exception_type(_NETWORK_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """
        Embed a batch of texts.
        Ollama /api/embed accepts a list of inputs directly.
        """
        if not texts:
            return []

        cfg = get_settings().ollama

        payload = {
            "model": cfg.embedding_model,
            "input": texts,
        }

        try:
            resp = await self._get_client().post("/api/embed", json=payload)
        except _NETWORK_ERRORS as exc:
            raise OllamaUnavailableError(
                f"Cannot reach Ollama for embeddings: {exc}"
            ) from exc

        if resp.status_code == 404:
            raise ModelNotFoundError(cfg.embedding_model)
        if resp.status_code != 200:
            raise EmbeddingError(
                f"Ollama /api/embed returned {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        vectors: list[list[float]] = data.get("embeddings", [])

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"Expected {len(texts)} embeddings, got {len(vectors)}"
            )

        if vectors and self._dim is None:
            self._dim = len(vectors[0])
            logger.info(
                "Embedding model '%s' dimensions: %d", cfg.embedding_model, self._dim
            )

        return vectors
