"""
llama.cpp server HTTP client (OpenAI-compatible API).

llama-server exposes:
  POST /v1/chat/completions  — OpenAI chat format
  POST /v1/embeddings        — OpenAI embeddings format (requires --embedding flag)
  GET  /health               — {"status": "ok"}

Start the server with:
  llama-server -m /path/to/model.gguf --port 8080 --embedding
"""

from __future__ import annotations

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
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

_NETWORK_ERRORS = (
    httpx.ConnectError,
    httpx.TimeoutException,
    httpx.RemoteProtocolError,
)


def _make_client() -> httpx.AsyncClient:
    cfg = get_settings().llamacpp
    return httpx.AsyncClient(
        base_url=cfg.base_url,
        timeout=httpx.Timeout(cfg.request_timeout),
        headers={"Content-Type": "application/json"},
    )


# ---------------------------------------------------------------------------
# LLM Chat client
# ---------------------------------------------------------------------------

class LlamaCppLLMClient:
    """Implements LLMService — chat completions via llama-server /v1/chat/completions."""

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
            resp = await self._get_client().get("/health", timeout=5.0)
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
        Send a chat request to llama-server.
        Returns (response_text, prompt_tokens, completion_tokens).
        """
        cfg = get_settings().llamacpp
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": cfg.chat_model,
            "messages": messages,
            "stream": False,
            "temperature": temperature,
        }

        try:
            resp = await self._get_client().post("/v1/chat/completions", json=payload)
        except _NETWORK_ERRORS as exc:
            raise OllamaUnavailableError(
                f"Cannot reach llama-server at {cfg.base_url}: {exc}"
            ) from exc

        if resp.status_code != 200:
            raise OllamaUnavailableError(
                f"llama-server /v1/chat/completions returned {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        choice = data.get("choices", [{}])[0]
        text: str = choice.get("message", {}).get("content", "")
        usage = data.get("usage", {})
        prompt_tokens: int | None = usage.get("prompt_tokens")
        completion_tokens: int | None = usage.get("completion_tokens")

        logger.debug(
            "llama-server chat response: %d chars (pt=%s, ct=%s)",
            len(text), prompt_tokens, completion_tokens,
        )
        return text, prompt_tokens, completion_tokens


# ---------------------------------------------------------------------------
# Embedding client
# ---------------------------------------------------------------------------

class LlamaCppEmbedClient:
    """
    Implements EmbeddingService — embeddings via llama-server /v1/embeddings.
    Requires llama-server to be started with the --embedding flag.
    """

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
        return get_settings().llamacpp.embedding_model

    @property
    def dimensions(self) -> int:
        return self._dim or 0

    @retry(
        retry=retry_if_exception_type(_NETWORK_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """
        Embed a batch of texts via /v1/embeddings (OpenAI format).
        llama-server accepts a list or a single string as 'input'.
        """
        if not texts:
            return []

        cfg = get_settings().llamacpp

        payload = {
            "model": cfg.embedding_model,
            "input": texts,
        }

        try:
            resp = await self._get_client().post("/v1/embeddings", json=payload)
        except _NETWORK_ERRORS as exc:
            raise EmbeddingError(
                f"Cannot reach llama-server for embeddings: {exc}"
            ) from exc

        if resp.status_code != 200:
            raise EmbeddingError(
                f"llama-server /v1/embeddings returned {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        # OpenAI format: {"data": [{"embedding": [...], "index": 0}, ...]}
        items = sorted(data.get("data", []), key=lambda x: x.get("index", 0))
        vectors: list[list[float]] = [item["embedding"] for item in items]

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"Expected {len(texts)} embeddings, got {len(vectors)}"
            )

        if vectors and self._dim is None:
            self._dim = len(vectors[0])
            logger.info(
                "llama-server embedding dimensions: %d", self._dim
            )

        return vectors
