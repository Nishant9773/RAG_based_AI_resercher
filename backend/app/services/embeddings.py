import asyncio
import logging

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
BATCH_SIZE = 50


def _get_client() -> genai.Client:
    return genai.Client(api_key=settings.GEMINI_API_KEY)


async def _embed_with_retry(
    contents: list[str] | str,
    task_type: str,
    max_retries: int = 4,
) -> list[list[float]]:
    client = _get_client()
    for attempt in range(max_retries):
        try:
            response = await asyncio.to_thread(
                client.models.embed_content,
                model=EMBEDDING_MODEL,
                contents=contents,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIM,
                ),
            )
            return [list(emb.values) for emb in response.embeddings]
        except Exception as exc:
            if attempt == max_retries - 1:
                raise
            delay = 2**attempt
            logger.warning("Embedding attempt %d failed (%s); retrying in %ds", attempt + 1, exc, delay)
            await asyncio.sleep(delay)
    return []


async def embed_documents(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        vectors.extend(await _embed_with_retry(batch, task_type="RETRIEVAL_DOCUMENT"))
    return vectors


async def embed_query(text: str) -> list[float]:
    vectors = await _embed_with_retry(text, task_type="RETRIEVAL_QUERY")
    return vectors[0]
