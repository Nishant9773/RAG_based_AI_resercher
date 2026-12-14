"""Gemini embeddings over async HTTP.

The Vectorize index must be created with exactly ``EMBEDDING_DIM`` (768)
dimensions and cosine metric:

    npx wrangler vectorize create <index> --dimensions=768 --metric=cosine
"""

import asyncio
import logging
from typing import Any

from app.services.gemini import embed_contents

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
BATCH_SIZE = 50


def _api_key(env: Any) -> str:
    return getattr(env, "GEMINI_API_KEY", "") or ""


async def _embed_with_retry(
    api_key: str,
    contents: list[str],
    task_type: str,
    max_retries: int = 4,
) -> list[list[float]]:
    for attempt in range(max_retries):
        try:
            return await embed_contents(
                api_key,
                contents,
                task_type=task_type,
                dimensions=EMBEDDING_DIM,
                model=EMBEDDING_MODEL,
            )
        except Exception as exc:
            if attempt == max_retries - 1:
                raise
            delay = 2**attempt
            logger.warning(
                "Embedding attempt %d failed (%s); retrying in %ds",
                attempt + 1,
                exc,
                delay,
            )
            await asyncio.sleep(delay)
    return []


async def embed_documents(env: Any, texts: list[str]) -> list[list[float]]:
    """Embed chunk texts for storage (RETRIEVAL_DOCUMENT task type)."""
    if not texts:
        return []
    api_key = _api_key(env)
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        vectors.extend(await _embed_with_retry(api_key, batch, "RETRIEVAL_DOCUMENT"))
    return vectors


async def embed_query(env: Any, text: str) -> list[float]:
    """Embed a user question (RETRIEVAL_QUERY task type)."""
    vectors = await _embed_with_retry(_api_key(env), [text], "RETRIEVAL_QUERY")
    if not vectors:
        raise RuntimeError("Gemini returned no query embedding")
    return vectors[0]
